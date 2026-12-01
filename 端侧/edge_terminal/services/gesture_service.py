import logging
import math
import os
import threading
import time
from collections import deque
import json
import urllib.request
import urllib.error

try:
    import cv2
except ImportError:  # pragma: no cover - optional on non-Pi environment
    cv2 = None

try:
    import mediapipe as mp
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision
except ImportError:  # pragma: no cover - optional on non-Pi environment
    mp = None
    python = None
    vision = None

try:
    import libcamera
except ImportError:  # pragma: no cover - optional on non-Pi environment
    libcamera = None

try:
    from picamera2 import Picamera2
except ImportError:  # pragma: no cover - optional on non-Pi environment
    Picamera2 = None


ACTION_LABELS = {
    "prev_period": "已切换到上一个K线周期",
    "next_period": "已切换到下一个K线周期",
    "zoom_in": "已放大K线",
    "zoom_out": "已缩小K线",
    "toggle_favorite": "已切换收藏状态",
}


class GestureService:
    def __init__(self, backend_client, config, on_status=None, on_error=None, on_action=None, on_mqtt_mirror=None):
        self.backend_client = backend_client
        self.config = config
        self.on_status = on_status
        self.on_error = on_error
        self.on_action = on_action
        self.on_mqtt_mirror = on_mqtt_mirror

        self._thread = None
        self._stop_event = threading.Event()
        self._camera = None
        self._recognizer = None
        self._last_action = None
        self._last_action_time_ms = 0
        self._last_metric_log_time_ms = 0
        self._action_counter = {}
        self._wrist_history = deque(maxlen=max(2, self.config.GESTURE_HISTORY_FRAMES))
        self._pinch_history = deque(maxlen=max(2, self.config.GESTURE_HISTORY_FRAMES))
        self._debug_server_url = os.environ.get("DEBUG_SERVER_URL", "").strip()
        self._debug_session_id = os.environ.get("DEBUG_SESSION_ID", "gesture-nonfist-miss").strip()
        self._debug_run_id = os.environ.get("DEBUG_RUN_ID", "pre").strip()

    def emit_status(self, text):
        if self.on_status:
            self.on_status(text)
        logging.info(text)

    def emit_error(self, text):
        if self.on_error:
            self.on_error(text)
        logging.error(text)

    #region debug-point reporter
    def _debug_emit(self, point_id, data):
        if not self._debug_server_url:
            return
        payload = {
            "sessionId": self._debug_session_id,
            "runId": self._debug_run_id,
            "pointId": point_id,
            "ts": int(time.time() * 1000),
            "data": data or {},
        }
        try:
            request = urllib.request.Request(
                self._debug_server_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=1.5):
                pass
        except Exception:
            return
    #endregion debug-point reporter

    def start(self):
        if not self.config.GESTURE_ENABLED:
            self.emit_status("手势服务未启用")
            return False

        if self._thread and self._thread.is_alive():
            return True

        error = self._validate_environment()
        if error:
            self.emit_error(error)
            return False

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="gesture-service", daemon=True)
        self._thread.start()
        self.emit_status("手势服务启动中")
        return True

    def stop(self):
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._cleanup_resources()

    def _validate_environment(self):
        if cv2 is None or mp is None or python is None or vision is None:
            return "手势服务依赖缺失：请安装 opencv-python、mediapipe"
        if Picamera2 is None or libcamera is None:
            return "手势服务依赖缺失：请安装 picamera2 与 libcamera"
        if not os.path.exists(self.config.GESTURE_MODEL_PATH):
            return f"手势模型文件不存在：{self.config.GESTURE_MODEL_PATH}"
        self._debug_emit(
            "env",
            {
                "gesture_enabled": self.config.GESTURE_ENABLED,
                "model_path": self.config.GESTURE_MODEL_PATH,
                "camera": [self.config.GESTURE_CAMERA_WIDTH, self.config.GESTURE_CAMERA_HEIGHT],
                "stable_frames": self.config.GESTURE_STABLE_FRAMES,
                "history_frames": self.config.GESTURE_HISTORY_FRAMES,
                "confirm_frames": self.config.GESTURE_CONFIRM_FRAMES,
                "fist_confirm_frames": self.config.GESTURE_FIST_CONFIRM_FRAMES,
                "fist_score_threshold": self.config.GESTURE_FIST_SCORE_THRESHOLD,
                "fist_max_pinch_ratio": self.config.GESTURE_FIST_MAX_PINCH_RATIO,
                "fist_max_swipe_conflict": self.config.GESTURE_FIST_MAX_SWIPE_CONFLICT,
                "fist_min_palm_width": self.config.GESTURE_FIST_MIN_PALM_WIDTH,
                "fist_max_open_fingers": self.config.GESTURE_FIST_MAX_OPEN_FINGERS,
                "fist_min_folded_fingers": self.config.GESTURE_FIST_MIN_FOLDED_FINGERS,
                "cooldown_ms": self.config.GESTURE_TRIGGER_COOLDOWN_MS,
                "swipe_threshold": self.config.GESTURE_SWIPE_THRESHOLD,
                "swipe_direction_ratio": self.config.GESTURE_SWIPE_DIRECTION_RATIO,
                "pinch_max_swipe_conflict": self.config.GESTURE_PINCH_MAX_SWIPE_CONFLICT,
                "pinch_threshold": self.config.GESTURE_PINCH_THRESHOLD,
                "min_palm_width": self.config.GESTURE_MIN_PALM_WIDTH,
                "pinch_close_ratio": self.config.GESTURE_PINCH_CLOSE_RATIO,
                "pinch_open_ratio": self.config.GESTURE_PINCH_OPEN_RATIO,
                "finger_extended_ratio": self.config.GESTURE_FINGER_EXTENDED_RATIO,
                "finger_folded_ratio": self.config.GESTURE_FINGER_FOLDED_RATIO,
                "open_hand_min_fingers": self.config.GESTURE_OPEN_HAND_MIN_FINGERS,
                "pinch_min_open_fingers": self.config.GESTURE_PINCH_MIN_OPEN_FINGERS,
            },
        )
        return None

    def _cleanup_resources(self):
        if self._recognizer:
            try:
                self._recognizer.close()
            except Exception:  # pragma: no cover - hardware dependent cleanup
                pass
            self._recognizer = None

        if self._camera:
            try:
                self._camera.stop()
            except Exception:  # pragma: no cover - hardware dependent cleanup
                pass
            self._camera = None

    def _run_loop(self):  # pragma: no cover - hardware dependent
        try:
            self._setup_camera()
            self._setup_recognizer()
            self.emit_status("手势服务启动成功")

            while not self._stop_event.is_set():
                frame = self._camera.capture_array()
                if frame is None:
                    time.sleep(0.1)
                    continue

                frame = cv2.flip(frame, 1)
                frame = frame.astype("uint8")
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
                timestamp_ms = int(time.time() * 1000)
                result = self._recognizer.recognize_for_video(mp_image, timestamp_ms)
                action, payload = self._detect_action(result)
                if action:
                    self._record_action(action, payload)
        except Exception as exc:
            self.emit_error(f"手势服务运行失败: {exc}")
        finally:
            self._cleanup_resources()

    def _setup_camera(self):  # pragma: no cover - hardware dependent
        self._camera = Picamera2()
        config = self._camera.create_preview_configuration(
            main={"format": "XRGB8888", "size": (self.config.GESTURE_CAMERA_WIDTH, self.config.GESTURE_CAMERA_HEIGHT)}
        )
        config["transform"] = libcamera.Transform(hflip=0, vflip=1)
        self._camera.configure(config)
        self._camera.start()

    def _setup_recognizer(self):  # pragma: no cover - hardware dependent
        base_options = python.BaseOptions(model_asset_path=self.config.GESTURE_MODEL_PATH)
        options = vision.GestureRecognizerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._recognizer = vision.GestureRecognizer.create_from_options(options)

    def _detect_action(self, result):  # pragma: no cover - hardware dependent
        if not result or not result.hand_landmarks:
            self._debug_emit(
                "no_hand",
                {
                    "has_result": bool(result),
                    "has_landmarks": bool(result.hand_landmarks) if result else False,
                },
            )
            self._reset_continuous_state()
            return None, {}

        hand_landmarks = result.hand_landmarks[0]
        gestures = result.gestures[0] if result.gestures else []
        top_gesture = gestures[0] if gestures else None

        features = self._extract_features(hand_landmarks, top_gesture)
        self._wrist_history.append(features["palm_center_x"])
        self._pinch_history.append(features["pinch_ratio"])

        features["current_swipe"] = self._current_swipe_value(features["palm_width"])
        features["current_pinch"] = self._current_pinch_delta()
        features["direction_ratio"] = self._current_swipe_direction_ratio(features["current_swipe"])

        self._log_metrics(top_gesture, features)
        self._debug_emit(
            "metrics",
            {
                "gesture": top_gesture.category_name if top_gesture else None,
                "gesture_score": float(top_gesture.score) if top_gesture else None,
                "swipe": float(features["current_swipe"]),
                "pinch": float(features["current_pinch"]),
                "pinch_ratio": float(features["pinch_ratio"]),
                "palm_width": float(features["palm_width"]),
                "open_fingers": int(features["open_finger_count"]),
                "folded_fingers": int(features["folded_finger_count"]),
                "open_hand_like": bool(features["open_hand_like"]),
                "fist_like": bool(features["fist_like"]),
                "index_extended": bool(features["index_extended"]),
                "middle_extended": bool(features["middle_extended"]),
                "wrist_history_len": len(self._wrist_history),
                "wrist_history_maxlen": self._wrist_history.maxlen,
                "pinch_history_len": len(self._pinch_history),
                "pinch_history_maxlen": self._pinch_history.maxlen,
            },
        )

        gesture_name = top_gesture.category_name if top_gesture else None

        if gesture_name == "Closed_Fist":
            fist_action = self._detect_fist_action(top_gesture, features)
            if fist_action:
                self._reset_continuous_state()
                return fist_action, {}
            self._decrease_counters()
            return None, {}

        if features["open_hand_like"]:
            swipe_action = self._detect_swipe_action(top_gesture, features)
            if swipe_action:
                return swipe_action, {}

            pinch_action = self._detect_pinch_action(top_gesture, features)
            if pinch_action:
                return pinch_action, {}

        self._decrease_counters()
        return None, {}

    def _detect_swipe_action(self, top_gesture, features):  # pragma: no cover - hardware dependent
        if len(self._wrist_history) < self._wrist_history.maxlen:
            self._debug_emit(
                "swipe_block",
                {"reason": "history_not_full", "len": len(self._wrist_history), "need": self._wrist_history.maxlen},
            )
            return None
        if not features["open_hand_like"]:
            self._debug_emit(
                "swipe_block",
                {
                    "reason": "not_open_hand",
                    "gesture": top_gesture.category_name if top_gesture else None,
                    "open_fingers": int(features["open_finger_count"]),
                },
            )
            return None

        normalized_movement = features["current_swipe"]
        direction_ratio = features["direction_ratio"]
        self._debug_emit(
            "swipe_eval",
            {
                "swipe": float(normalized_movement),
                "threshold": float(self.config.GESTURE_SWIPE_THRESHOLD),
                "direction_ratio": float(direction_ratio),
                "required_direction_ratio": float(self.config.GESTURE_SWIPE_DIRECTION_RATIO),
                "palm_width": float(features["palm_width"]),
            },
        )
        if direction_ratio < self.config.GESTURE_SWIPE_DIRECTION_RATIO:
            self._debug_emit(
                "swipe_block",
                {"reason": "direction_not_stable", "direction_ratio": float(direction_ratio)},
            )
            return None

        if normalized_movement <= -self.config.GESTURE_SWIPE_THRESHOLD:
            action = self._confirm_action("prev_period")
            if action:
                self._reset_continuous_state()
            return action
        if normalized_movement >= self.config.GESTURE_SWIPE_THRESHOLD:
            action = self._confirm_action("next_period")
            if action:
                self._reset_continuous_state()
            return action
        self._debug_emit("swipe_block", {"reason": "below_threshold", "swipe": float(normalized_movement)})
        return None

    def _detect_pinch_action(self, top_gesture, features):  # pragma: no cover - hardware dependent
        if len(self._pinch_history) < self._pinch_history.maxlen:
            self._debug_emit(
                "pinch_block",
                {"reason": "history_not_full", "len": len(self._pinch_history), "need": self._pinch_history.maxlen},
            )
            return None
        if features["palm_width"] < self.config.GESTURE_MIN_PALM_WIDTH:
            self._debug_emit(
                "pinch_block",
                {
                    "reason": "palm_too_small",
                    "palm_width": float(features["palm_width"]),
                    "min_palm_width": float(self.config.GESTURE_MIN_PALM_WIDTH),
                },
            )
            return None
        if abs(features["current_swipe"]) >= self.config.GESTURE_PINCH_MAX_SWIPE_CONFLICT:
            self._debug_emit(
                "pinch_block",
                {
                    "reason": "swipe_conflict",
                    "swipe": float(features["current_swipe"]),
                    "swipe_threshold": float(self.config.GESTURE_PINCH_MAX_SWIPE_CONFLICT),
                },
            )
            return None
        delta = features["current_pinch"]
        effective_threshold = self.config.GESTURE_PINCH_THRESHOLD
        effective_close_ratio = self.config.GESTURE_PINCH_CLOSE_RATIO
        effective_open_ratio = self.config.GESTURE_PINCH_OPEN_RATIO
        direct_close_ratio = max(0.05, effective_close_ratio * 0.75)

        self._debug_emit(
            "pinch_eval",
            {
                "pinch_delta": float(delta),
                "pinch_threshold": float(effective_threshold),
                "pinch_ratio": float(features["pinch_ratio"]),
                "close_ratio": float(effective_close_ratio),
                "direct_close_ratio": float(direct_close_ratio),
                "open_ratio": float(effective_open_ratio),
                "gesture": top_gesture.category_name if top_gesture else None,
            },
        )
        if features["pinch_ratio"] <= effective_close_ratio and (
            delta <= -effective_threshold or features["pinch_ratio"] <= direct_close_ratio
        ):
            action = self._confirm_action("zoom_out")
            if action:
                self._reset_continuous_state()
            return action
        if not features["open_hand_like"]:
            self._debug_emit(
                "pinch_block",
                {
                    "reason": "not_open_hand",
                    "open_fingers": int(features["open_finger_count"]),
                    "required_open_fingers": int(self.config.GESTURE_OPEN_HAND_MIN_FINGERS),
                },
            )
            return None
        if not features["index_extended"]:
            self._debug_emit(
                "pinch_block",
                {
                    "reason": "index_not_extended",
                    "index_ratio": float(features["finger_ratios"]["index"]),
                    "required_ratio": float(self.config.GESTURE_FINGER_EXTENDED_RATIO),
                },
            )
            return None
        if features["open_finger_count"] < self.config.GESTURE_PINCH_MIN_OPEN_FINGERS:
            self._debug_emit(
                "pinch_block",
                {
                    "reason": "not_enough_open_fingers",
                    "open_fingers": int(features["open_finger_count"]),
                    "required_open_fingers": int(self.config.GESTURE_PINCH_MIN_OPEN_FINGERS),
                },
            )
            return None
        if delta >= effective_threshold and features["pinch_ratio"] >= effective_open_ratio:
            action = self._confirm_action("zoom_in")
            if action:
                self._reset_continuous_state()
            return action
        self._debug_emit("pinch_block", {"reason": "below_threshold_or_ratio"})
        return None

    def _detect_fist_action(self, top_gesture, features):  # pragma: no cover - hardware dependent
        if features["palm_width"] < self.config.GESTURE_FIST_MIN_PALM_WIDTH:
            self._debug_emit(
                "fist_block",
                {
                    "reason": "palm_too_small",
                    "palm_width": float(features["palm_width"]),
                    "min_palm_width": float(self.config.GESTURE_FIST_MIN_PALM_WIDTH),
                },
            )
            return None
        if abs(features["current_swipe"]) >= self.config.GESTURE_FIST_MAX_SWIPE_CONFLICT:
            self._debug_emit(
                "fist_block",
                {
                    "reason": "swipe_conflict",
                    "current_swipe": float(features["current_swipe"]),
                    "max_swipe_conflict": float(self.config.GESTURE_FIST_MAX_SWIPE_CONFLICT),
                },
            )
            return None
        if features["pinch_ratio"] > self.config.GESTURE_FIST_MAX_PINCH_RATIO:
            self._debug_emit(
                "fist_block",
                {
                    "reason": "pinch_ratio_too_large",
                    "pinch_ratio": float(features["pinch_ratio"]),
                    "max_pinch_ratio": float(self.config.GESTURE_FIST_MAX_PINCH_RATIO),
                },
            )
            return None
        classifier_ok = top_gesture is not None and top_gesture.score >= self.config.GESTURE_FIST_SCORE_THRESHOLD
        geometry_ok = (
            features["open_finger_count"] <= self.config.GESTURE_FIST_MAX_OPEN_FINGERS
            and features["folded_finger_count"] >= self.config.GESTURE_FIST_MIN_FOLDED_FINGERS
        )
        if not classifier_ok or not geometry_ok:
            self._debug_emit(
                "fist_block",
                {
                    "reason": "not_fist_like",
                    "gesture": top_gesture.category_name if top_gesture else None,
                    "score": float(top_gesture.score) if top_gesture else None,
                    "open_fingers": int(features["open_finger_count"]),
                    "max_open_fingers": int(self.config.GESTURE_FIST_MAX_OPEN_FINGERS),
                    "folded_fingers": int(features["folded_finger_count"]),
                    "min_folded_fingers": int(self.config.GESTURE_FIST_MIN_FOLDED_FINGERS),
                },
            )
            return None
        return self._confirm_action("toggle_favorite", required_frames=self.config.GESTURE_FIST_CONFIRM_FRAMES)

    def _confirm_action(self, action, required_frames=None):  # pragma: no cover - hardware dependent
        now_ms = int(time.time() * 1000)
        if now_ms - self._last_action_time_ms < self.config.GESTURE_TRIGGER_COOLDOWN_MS:
            self._debug_emit(
                "confirm_block",
                {
                    "action": action,
                    "reason": "cooldown",
                    "since_last_ms": int(now_ms - self._last_action_time_ms),
                    "cooldown_ms": int(self.config.GESTURE_TRIGGER_COOLDOWN_MS),
                },
            )
            return None

        confirm_frames = max(1, required_frames or self.config.GESTURE_CONFIRM_FRAMES)
        self._action_counter[action] = self._action_counter.get(action, 0) + 1
        self._debug_emit(
            "confirm_progress",
            {
                "action": action,
                "count": int(self._action_counter[action]),
                "confirm_frames": int(confirm_frames),
            },
        )
        if self._action_counter[action] < confirm_frames:
            return None

        self._action_counter = {}
        self._last_action = action
        self._last_action_time_ms = now_ms
        self._debug_emit("confirm_ok", {"action": action})
        return action

    def _decrease_counters(self):  # pragma: no cover - hardware dependent
        next_counter = {}
        for action, count in self._action_counter.items():
            if count > 1:
                next_counter[action] = count - 1
        self._action_counter = next_counter

    def _reset_continuous_state(self):  # pragma: no cover - hardware dependent
        self._action_counter = {}
        self._wrist_history.clear()
        self._pinch_history.clear()

    def _log_metrics(self, top_gesture, features):  # pragma: no cover - hardware dependent
        if not self.config.GESTURE_DEBUG:
            return
        now_ms = int(time.time() * 1000)
        if now_ms - self._last_metric_log_time_ms < 1500:
            return
        if len(self._wrist_history) < 2 or len(self._pinch_history) < 2:
            return

        gesture_name = top_gesture.category_name if top_gesture else "unknown"
        logging.info(
            "手势调试: gesture=%s swipe=%.3f pinch=%.3f ratio=%.3f palm_width=%.3f open=%d fold=%d",
            gesture_name,
            features["current_swipe"],
            features["current_pinch"],
            features["pinch_ratio"],
            features["palm_width"],
            features["open_finger_count"],
            features["folded_finger_count"],
        )
        self._last_metric_log_time_ms = now_ms

    def _record_action(self, action, payload):  # pragma: no cover - hardware dependent
        if not action:
            return

        try:
            detail = ACTION_LABELS.get(action, action)
            self.backend_client.post_gesture_action(
                action=action,
                openid=self.config.EDGE_OPENID,
                etf_code=self.config.EDGE_CURRENT_ETF_CODE or None,
                page="etf_detail",
                source="gesture",
                detail=detail,
                device_id=self.config.DEVICE_ID,
                enqueue_control=True,
                payload=payload or {},
            )
            self.emit_status(f"手势触发成功: {detail}")
            if self.on_action:
                try:
                    self.on_action(action)
                except Exception as exc:
                    logging.warning("手势动作附加反馈失败: %s", exc)
            self._mirror_gesture(action, payload, http_ok=True)
        except Exception as exc:
            self.emit_error(f"手势动作上报失败: {exc}")
            # HTTP 主链路失败时经 MQTT 兜底上报，后端可补日志并向小程序推送指令
            self._mirror_gesture(action, payload, http_ok=False)

    def _mirror_gesture(self, action, payload, http_ok):
        if not self.on_mqtt_mirror:
            return
        try:
            self.on_mqtt_mirror(action, payload, http_ok)
        except Exception as exc:
            logging.warning("手势事件 MQTT 镜像失败: %s", exc)

    @staticmethod
    def _distance(point_a, point_b):  # pragma: no cover - hardware dependent
        return math.sqrt((point_a.x - point_b.x) ** 2 + (point_a.y - point_b.y) ** 2)

    @staticmethod
    def _average_head(values):  # pragma: no cover - hardware dependent
        sample_size = max(1, len(values) // 2)
        head_values = list(values)[:sample_size]
        return sum(head_values) / len(head_values)

    @staticmethod
    def _average_tail(values):  # pragma: no cover - hardware dependent
        sample_size = max(1, len(values) // 2)
        tail_values = list(values)[-sample_size:]
        return sum(tail_values) / len(tail_values)

    @staticmethod
    def _average_x(*points):  # pragma: no cover - hardware dependent
        return sum(point.x for point in points) / max(len(points), 1)

    def _current_swipe_value(self, palm_width):  # pragma: no cover - hardware dependent
        movement = self._average_tail(self._wrist_history) - self._average_head(self._wrist_history)
        return movement / max(palm_width, 0.04)

    def _current_swipe_direction_ratio(self, current_swipe):  # pragma: no cover - hardware dependent
        if len(self._wrist_history) < 2:
            return 0.0
        deltas = []
        history = list(self._wrist_history)
        for index in range(1, len(history)):
            delta = history[index] - history[index - 1]
            if abs(delta) >= 0.002:
                deltas.append(delta)
        if not deltas:
            return 0.0
        positive_direction = current_swipe >= 0
        same_direction_count = sum(1 for delta in deltas if (delta >= 0) == positive_direction)
        return same_direction_count / len(deltas)

    def _current_pinch_delta(self):  # pragma: no cover - hardware dependent
        return self._average_tail(self._pinch_history) - self._average_head(self._pinch_history)

    def _extract_features(self, hand_landmarks, top_gesture):  # pragma: no cover - hardware dependent
        wrist = hand_landmarks[0]
        thumb_tip = hand_landmarks[4]
        index_tip = hand_landmarks[8]
        index_mcp = hand_landmarks[5]
        pinky_mcp = hand_landmarks[17]
        palm_center_x = self._average_x(
            hand_landmarks[0], hand_landmarks[5], hand_landmarks[9], hand_landmarks[13], hand_landmarks[17]
        )
        palm_width = max(0.04, self._distance(index_mcp, pinky_mcp))
        pinch_ratio = self._distance(thumb_tip, index_tip) / palm_width

        finger_ratios = {
            "index": self._finger_reach_ratio(wrist, hand_landmarks[5], hand_landmarks[6], hand_landmarks[8]),
            "middle": self._finger_reach_ratio(wrist, hand_landmarks[9], hand_landmarks[10], hand_landmarks[12]),
            "ring": self._finger_reach_ratio(wrist, hand_landmarks[13], hand_landmarks[14], hand_landmarks[16]),
            "pinky": self._finger_reach_ratio(wrist, hand_landmarks[17], hand_landmarks[18], hand_landmarks[20]),
        }
        open_finger_count = sum(
            1 for value in finger_ratios.values() if value >= self.config.GESTURE_FINGER_EXTENDED_RATIO
        )
        folded_finger_count = sum(
            1 for value in finger_ratios.values() if value <= self.config.GESTURE_FINGER_FOLDED_RATIO
        )
        open_hand_label = top_gesture and top_gesture.category_name in ("Open_Palm", "Pointing_Up", "Victory")
        open_hand_like = open_finger_count >= self.config.GESTURE_OPEN_HAND_MIN_FINGERS or bool(open_hand_label)

        return {
            "palm_center_x": palm_center_x,
            "palm_width": palm_width,
            "pinch_ratio": pinch_ratio,
            "finger_ratios": finger_ratios,
            "open_finger_count": open_finger_count,
            "folded_finger_count": folded_finger_count,
            "index_extended": finger_ratios["index"] >= self.config.GESTURE_FINGER_EXTENDED_RATIO,
            "middle_extended": finger_ratios["middle"] >= self.config.GESTURE_FINGER_EXTENDED_RATIO,
            "open_hand_like": open_hand_like,
            "fist_like": open_finger_count <= self.config.GESTURE_FIST_MAX_OPEN_FINGERS
            and pinch_ratio <= self.config.GESTURE_FIST_MAX_PINCH_RATIO,
        }

    @staticmethod
    def _finger_reach_ratio(wrist, mcp, pip, tip):  # pragma: no cover - hardware dependent
        pip_distance = max(GestureService._distance(wrist, pip), 0.01)
        tip_distance = GestureService._distance(wrist, tip)
        mcp_distance = max(GestureService._distance(wrist, mcp), 0.01)
        return tip_distance / max((pip_distance + mcp_distance) / 2.0, 0.01)
