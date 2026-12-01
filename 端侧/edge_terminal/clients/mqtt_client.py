"""树莓派边缘终端的 OneNET Studio MQTT 客户端（物模型 OneJSON）。

提供两个能力：
1. 上行：心跳/状态、手势事件镜像与 HTTP 失败兜底，统一经
   `$sys/{pid}/{device}/thing/property/post` 上报 `status` 字符串属性；
2. 下行：订阅 `$sys/{pid}/{device}/thing/property/set`，解析 `params.cmd`
   字符串指令并执行，按平台要求回 `set_reply`（回显下发的 id）。

设备侧接入参数（OneNET Studio）：studio-mqtts.heclouds.com:8883（TLS），
clientId=设备名、username=产品ID、password=设备 token（version=2018-10-31，
res=products/{pid}/devices/{device}，key 为 base64 解码后的设备密钥）。

MQTT 是增强通道：未安装 paho/未配置/断网时返回 False，HTTP 链路不受影响。
"""
import base64
import hashlib
import hmac
import itertools
import json
import logging
import re
import threading
import time
from datetime import datetime
from urllib.parse import quote

try:  # pragma: no cover - 非 Pi 环境可能未安装
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover
    mqtt = None


PROTOCOL_VERSION = 1
ACTION_LABELS = {
    "prev_period": "已切换到上一个K线周期",
    "next_period": "已切换到下一个K线周期",
    "zoom_in": "已放大K线",
    "zoom_out": "已缩小K线",
    "toggle_favorite": "已切换收藏状态",
}

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_\-]")
_MSG_SEQ = itertools.count(1)


def sanitize_name(value, fallback="device"):
    cleaned = _SAFE_NAME_RE.sub("_", str(value or "").strip()).strip("_")
    return cleaned[:64] or fallback


def connack_hint(rc):
    """把 MQTT CONNACK 返回码翻译成可操作的排障提示（rc=0 返回空串）。"""
    hints = {
        0: "",
        1: "协议版本不被接受：请确认使用 MQTT 3.1.1",
        2: "clientId 被拒绝：检查 EDGE_MQTT_DEVICE_NAME / 客户端 ID 模板",
        3: "服务端暂不可用：检查 EDGE_MQTT_HOST/PORT 与网络连通性",
        4: (
            "用户名或密码校验失败：核对 EDGE_MQTT_ACCESS_KEY 是否为设备详情页"
            "最新的 base64 设备密钥、EDGE_MQTT_PRODUCT_ID/EDGE_MQTT_DEVICE_NAME "
            "是否与控制台一致（设备重建后旧密钥立即失效）；密钥无误则检查 Pi 上"
            "的 edge_terminal 代码是否旧版"
        ),
        5: "未授权：检查产品/设备是否启用及账号权限",
    }
    return hints.get(rc, "未知鉴权失败：检查 MQTT 凭据与网络")


def _decode_key(access_key, key_is_base64=True):
    """OneNET 密钥是 base64 字符串；非 base64 的旧密钥原样兜底。"""
    raw = str(access_key or "")
    if not key_is_base64:
        return raw.encode("utf-8")
    try:
        return base64.b64decode(raw, validate=True)
    except Exception:
        return raw.encode("utf-8")


def generate_onenet_token(
    access_key,
    res,
    expires_seconds=7 * 86400,
    method="sha1",
    version="2018-10-31",
    key_is_base64=True,
):
    """按 OneNET Studio 官方规则签发设备 token。

    key  = base64decode(设备密钥)
    sign = base64(hmac(key, f"{et}\\n{method}\\n{res}\\n{version}"))
    token = version=..&res=..&et=..&method=..&sign=..（res/sign 做 URL 编码）
    """
    method = (method or "sha1").lower()
    digestmod = {"sha1": hashlib.sha1, "sha256": hashlib.sha256, "md5": hashlib.md5}.get(
        method, hashlib.sha1
    )
    key = _decode_key(access_key, key_is_base64)
    et = str(int(time.time()) + int(expires_seconds))
    sign_source = f"{et}\n{method}\n{res}\n{version}"
    sign = base64.b64encode(
        hmac.new(key, sign_source.encode("utf-8"), digestmod).digest()
    ).decode("utf-8")
    return "version={}&res={}&et={}&method={}&sign={}".format(
        version, quote(res or "", safe=""), et, method, quote(sign, safe="")
    )


def next_msg_id():
    """OneJSON 消息 id：≤13 位数字串（秒级时间戳 + 3 位序号）。"""
    return f"{int(time.time())}{next(_MSG_SEQ) % 1000:03d}"


def build_property_post(message, identifier="status", msg_id=None):
    """构造设备属性上报信封（物模型字符串属性）。"""
    return {
        "id": msg_id or next_msg_id(),
        "version": "1.0",
        "params": {
            identifier: {
                "value": json.dumps(message, ensure_ascii=False),
                "time": int(time.time() * 1000),
            }
        },
    }


def parse_property_set(payload):
    """解析平台下发的属性设置消息 → (msg_id, cmd 指令 dict)。

    平台格式：{"id": "123", "version": "1.0", "params": {"cmd": "<JSON 字符串>"}}
    兼容 params.cmd 被解析为 {value, time} 包装的版本；cmd 非法时返回 (id, None)。
    """
    if not isinstance(payload, dict):
        return None, None
    msg_id = payload.get("id")
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
    entry = params.get("cmd")
    if isinstance(entry, dict) and "value" in entry:
        entry = entry.get("value")
    if isinstance(entry, str):
        try:
            entry = json.loads(entry)
        except (TypeError, ValueError):
            return msg_id, None
    return msg_id, entry if isinstance(entry, dict) else None


def _create_paho_client(client_id):
    try:
        return mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
            client_id=client_id,
            protocol=mqtt.MQTTv311,
            clean_session=True,
        )
    except (AttributeError, TypeError):
        return mqtt.Client(client_id=client_id, protocol=mqtt.MQTTv311, clean_session=True)


def _iso_now():
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


class EdgeMqttClient:
    def __init__(self, config, on_status=None, on_error=None, on_command=None):
        self.config = config
        self.on_status = on_status
        self.on_error = on_error
        self.on_command = on_command

        self._client = None
        self._connected = False
        self._running = False
        # 进程启动时间：MQTT 未启用时 HTTP 心跳也能上报真实 uptime
        self._created_at = time.time()
        self._started_at = None
        self._heartbeat_thread = None
        self._stop_event = threading.Event()

        self._product_id = (getattr(config, "EDGE_MQTT_PRODUCT_ID", "") or "").strip()
        self._device_name = sanitize_name(
            getattr(config, "EDGE_MQTT_DEVICE_NAME", "") or getattr(config, "DEVICE_ID", "raspberry_pi")
        )
        self._status_property = getattr(config, "EDGE_MQTT_PROPERTY_STATUS", "") or "status"
        self._cmd_property = getattr(config, "EDGE_MQTT_PROPERTY_CMD", "") or "cmd"
        self._topic_up = self._render_topic(
            "EDGE_MQTT_TOPIC_UP", "$sys/{product_id}/{device_name}/thing/property/post"
        )
        self._topic_down = self._render_topic(
            "EDGE_MQTT_TOPIC_DOWN", "$sys/{product_id}/{device_name}/thing/property/set"
        )
        self._topic_set_reply = self._render_topic(
            "EDGE_MQTT_TOPIC_SET_REPLY", "$sys/{product_id}/{device_name}/thing/property/set_reply"
        )
        self._topic_post_reply = self._render_topic(
            "EDGE_MQTT_TOPIC_POST_REPLY", "$sys/{product_id}/{device_name}/thing/property/post/reply"
        )

    def _render_topic(self, attr, default):
        template = getattr(self.config, attr, "") or default
        return template.format(product_id=self._product_id, device_name=self._device_name)

    # ------------------------------------------------------------------ 生命周期
    def start(self):
        if not getattr(self.config, "EDGE_MQTT_ENABLED", False):
            logging.info("MQTT 云接入未启用（EDGE_MQTT_ENABLED!=1），继续使用 HTTP 链路")
            return False
        if mqtt is None:
            self._emit_error("MQTT 云接入未启用：未安装 paho-mqtt")
            return False

        access_key = (getattr(self.config, "EDGE_MQTT_ACCESS_KEY", "") or "").strip()
        host = (getattr(self.config, "EDGE_MQTT_HOST", "") or "").strip()
        if not self._product_id or not access_key or not host:
            self._emit_error("MQTT 云接入未启用：缺少 EDGE_MQTT_PRODUCT_ID/ACCESS_KEY/HOST")
            return False

        token = self._make_token()
        client_id = (getattr(self.config, "EDGE_MQTT_CLIENT_ID_TEMPLATE", "{device_name}") or "{device_name}").format(
            device_name=self._device_name, product_id=self._product_id
        )
        username = (getattr(self.config, "EDGE_MQTT_USERNAME_TEMPLATE", "{product_id}") or "{product_id}").format(
            device_name=self._device_name, product_id=self._product_id
        )

        try:
            client = _create_paho_client(sanitize_name(client_id, self._device_name))
            client.username_pw_set(username, token)
            if getattr(self.config, "EDGE_MQTT_TLS", True):
                client.tls_set()
            client.reconnect_delay_set(
                getattr(self.config, "EDGE_MQTT_RECONNECT_MIN_DELAY", 2),
                getattr(self.config, "EDGE_MQTT_RECONNECT_MAX_DELAY", 60),
            )
            client.on_connect = self._on_connect
            client.on_disconnect = self._on_disconnect
            client.on_message = self._on_message

            client.connect_async(
                host,
                int(getattr(self.config, "EDGE_MQTT_PORT", 8883)),
                keepalive=int(getattr(self.config, "EDGE_MQTT_KEEPALIVE", 60)),
            )
            client.loop_start()
        except Exception as exc:
            self._emit_error(f"MQTT 云接入启动失败：{exc}")
            return False

        self._client = client
        self._running = True
        self._started_at = time.time()
        self._stop_event.clear()
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop, name="edge-mqtt-heartbeat", daemon=True
        )
        self._heartbeat_thread.start()
        logging.info(
            "MQTT 客户端启动：%s:%s（TLS=%s，device=%s）",
            host,
            getattr(self.config, "EDGE_MQTT_PORT", 8883),
            getattr(self.config, "EDGE_MQTT_TLS", True),
            self._device_name,
        )
        return True

    def stop(self):
        self._running = False
        self._stop_event.set()
        client = self._client
        self._client = None
        self._connected = False
        if client is not None:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:  # pragma: no cover
                pass

    @property
    def connected(self):
        return self._connected

    def _make_token(self):
        res = (
            getattr(
                self.config,
                "EDGE_MQTT_TOKEN_RES_TEMPLATE",
                "products/{product_id}/devices/{device_name}",
            )
            or "products/{product_id}/devices/{device_name}"
        ).format(product_id=self._product_id, device_name=self._device_name)
        return generate_onenet_token(
            getattr(self.config, "EDGE_MQTT_ACCESS_KEY", ""),
            res,
            expires_seconds=getattr(self.config, "EDGE_MQTT_TOKEN_EXPIRES_SECONDS", 7 * 86400),
            method=getattr(self.config, "EDGE_MQTT_TOKEN_METHOD", "sha1"),
            version=getattr(self.config, "EDGE_MQTT_TOKEN_VERSION", "2018-10-31"),
            key_is_base64=getattr(self.config, "EDGE_MQTT_TOKEN_KEY_BASE64", "1") == "1"
            if isinstance(getattr(self.config, "EDGE_MQTT_TOKEN_KEY_BASE64", "1"), str)
            else bool(getattr(self.config, "EDGE_MQTT_TOKEN_KEY_BASE64", True)),
        )

    # ------------------------------------------------------------------ paho 回调
    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._connected = True
            try:
                client.subscribe(self._topic_down, qos=1)
                client.subscribe(self._topic_post_reply, qos=1)
            except Exception as exc:  # pragma: no cover
                logging.warning("MQTT 订阅下行/上报应答主题失败: %s", exc)
            self._emit_status("MQTT 云连接成功")
            self.publish_heartbeat()
        else:
            self._connected = False
            hint = connack_hint(rc)
            self._emit_error(f"MQTT 连接被拒绝：rc={rc}，{hint}")

    def _on_disconnect(self, client, userdata, rc):
        self._connected = False
        if rc != 0:
            logging.warning("MQTT 连接断开（rc=%s），刷新 token 后由 paho 自动重连", rc)
            try:
                client.username_pw_set(
                    (getattr(self.config, "EDGE_MQTT_USERNAME_TEMPLATE", "{product_id}") or "{product_id}").format(
                        device_name=self._device_name, product_id=self._product_id
                    ),
                    self._make_token(),
                )
            except Exception as exc:  # pragma: no cover
                logging.warning("MQTT 刷新 token 失败: %s", exc)

    def _on_message(self, client, userdata, msg):
        if msg.topic == self._topic_post_reply:
            self._handle_post_reply(msg)
            return
        if msg.topic != self._topic_down:
            return
        try:
            payload = json.loads((msg.payload or b"{}").decode("utf-8", errors="replace"))
            if not isinstance(payload, dict):
                return
        except Exception as exc:
            logging.warning("MQTT 下行消息解析失败: %s", exc)
            return

        msg_id, command = parse_property_set(payload)
        if command is None:
            logging.warning("MQTT 下行指令缺少可解析的 %s 属性", self._cmd_property)
            return

        command_name = command.get("command") or command.get("type")
        command_id = command.get("command_id") or ""
        if not command_name or command_name in ("command_ack", "heartbeat"):
            return

        status = "done"
        reply_code = 200
        result_text = ""
        try:
            if self.on_command:
                result_text = self.on_command(command) or "已执行"
            else:
                result_text = "终端未注册指令处理器"
                status = "ignored"
        except Exception as exc:
            status = "error"
            reply_code = 500
            result_text = f"执行失败：{exc}"
            logging.exception("MQTT 指令执行失败")

        logging.info("收到云端指令：%s -> %s", command_name, result_text)
        self._publish_set_reply(msg_id, reply_code, result_text)
        self.publish_event(
            "command_ack",
            {
                "command_id": command_id,
                "command": command_name,
                "status": status,
                "result": result_text,
            },
        )

    def _handle_post_reply(self, msg):
        """平台对属性上报的应答：非 200 表示物模型缺属性等配置问题，必须显式暴露。"""
        try:
            reply = json.loads((msg.payload or b"{}").decode("utf-8", errors="replace"))
        except Exception as exc:
            logging.warning("MQTT 上报应答解析失败: %s", exc)
            return
        if not isinstance(reply, dict):
            return
        code = reply.get("code")
        if code == 200:
            return
        text = reply.get("msg") or reply.get("message") or ""
        logging.warning("MQTT 属性上报被平台拒绝：code=%s msg=%s", code, text)
        self._emit_error(f"MQTT 属性上报被平台拒绝：code={code} {text}")

    def _publish_set_reply(self, msg_id, code, msg):
        """按物模型约定回 set_reply（必须回显平台下发的 id，否则平台判定失败）。"""
        if self._client is None:
            return False
        reply = {"id": msg_id or "", "code": int(code), "msg": str(msg or "")[:128]}
        try:
            info = self._client.publish(self._topic_set_reply, json.dumps(reply, ensure_ascii=False), qos=0)
            return getattr(info, "rc", 0) == 0
        except Exception as exc:  # pragma: no cover
            logging.warning("MQTT set_reply 发布失败: %s", exc)
            return False

    # ------------------------------------------------------------------ 上行
    def _message_base(self, event_type):
        return {
            "v": PROTOCOL_VERSION,
            "ts": _iso_now(),
            "type": event_type,
            # 载荷携带逻辑设备号（EDGE_DEVICE_ID），与 HTTP 上报的 device_id 保持一致；
            # OneNET 设备名（EDGE_MQTT_DEVICE_NAME）只用于 MQTT 主题与鉴权。
            "device_id": getattr(self.config, "DEVICE_ID", "") or self._device_name,
            "openid": getattr(self.config, "EDGE_OPENID", "local_user"),
        }

    def _heartbeat_fields(self):
        return {
            "voice_mode": getattr(self.config, "VOICE_INPUT_MODE", "local_asr"),
            "gesture_enabled": bool(getattr(self.config, "GESTURE_ENABLED", False)),
            "current_etf_code": getattr(self.config, "EDGE_CURRENT_ETF_CODE", "") or None,
            "uptime_s": int(time.time() - (self._started_at or self._created_at)),
        }

    def build_heartbeat_message(self):
        """完整心跳消息（MQTT 与 HTTP /api/edge/heartbeat 共用同一结构）。"""
        message = self._message_base("heartbeat")
        message.update(self._heartbeat_fields())
        return message

    def publish_event(self, event_type, payload=None):
        if self._client is None or not self._connected:
            return False
        message = self._message_base(event_type)
        message.update(payload or {})
        body = build_property_post(message, identifier=self._status_property)
        try:
            info = self._client.publish(
                self._topic_up, json.dumps(body, ensure_ascii=False), qos=1
            )
            return getattr(info, "rc", 0) == 0
        except Exception as exc:  # pragma: no cover
            logging.warning("MQTT 上行发布失败: %s", exc)
            return False

    def publish_heartbeat(self):
        return self.publish_event("heartbeat", self._heartbeat_fields())

    def publish_gesture(self, action, payload=None, http_ok=True):
        """手势事件镜像：HTTP 成功时仅作状态同步，失败时由后端补日志+入队。"""
        return self.publish_event(
            "gesture_event",
            {
                "action": action,
                "action_label": ACTION_LABELS.get(action, action),
                "etf_code": getattr(self.config, "EDGE_CURRENT_ETF_CODE", "") or None,
                "page": "etf_detail",
                "payload": payload or {},
                "http_ok": bool(http_ok),
                "fallback": not http_ok,
                "detail": "HTTP 上报失败，经 MQTT 兜底上报" if not http_ok else None,
            },
        )

    # ------------------------------------------------------------------ 内部
    def _heartbeat_loop(self):
        interval = max(5, int(getattr(self.config, "EDGE_MQTT_HEARTBEAT_INTERVAL", 30)))
        while self._running and not self._stop_event.is_set():
            if self._connected:
                self.publish_heartbeat()
            self._stop_event.wait(interval)

    def _emit_status(self, text):
        if self.on_status:
            self.on_status(text)
        logging.info(text)

    def _emit_error(self, text):
        if self.on_error:
            self.on_error(text)
        logging.warning(text)
