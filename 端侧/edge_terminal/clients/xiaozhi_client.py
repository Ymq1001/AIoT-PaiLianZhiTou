import base64
import binascii
import errno
import json
import logging
import socket
import ssl
import threading
import time

import requests

try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover - optional on non-Pi environment
    mqtt = None

try:
    import pyaudio
except ImportError:  # pragma: no cover - optional on non-Pi environment
    pyaudio = None

try:
    import opuslib
except ImportError:  # pragma: no cover - optional on non-Pi environment
    opuslib = None

try:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
except ImportError:  # pragma: no cover - optional on non-Pi environment
    Cipher = None
    algorithms = None
    modes = None
    default_backend = None


class XiaoZhiClient:
    def __init__(self, config, on_text=None, on_status=None, on_error=None):
        self.config = config
        self.on_text = on_text
        self.on_status = on_status
        self.on_error = on_error
        self.play_remote_tts = not self.config.USE_BACKEND_ANSWER_AUDIO

        self.mqtt_info = {}
        self.audio_params = {
            "format": "opus",
            "sample_rate": self.config.AUDIO_INPUT_RATE,
            "channels": self.config.AUDIO_CHANNELS,
            "frame_duration": self.config.AUDIO_FRAME_DURATION_MS,
        }
        self.udp_info = {}
        self.session_id = None
        self.listen_state = "stop"
        self.tts_state = None
        self.running = False
        self.mqtt_client = None
        self.last_heartbeat = 0
        self.local_sequence = 0

        self.audio_engine = None
        self.udp_socket = None
        self.recv_audio_thread = None
        self.send_audio_thread = None
        self.audio_lock = threading.Lock()
        self.last_protocol_probe = None
        self.expected_disconnect = False
        self.connected_once = False
        self.hello_inflight = False
        self.connection_debug_notified = False
        self.mqtt_connected = False
        self.mqtt_subscribe_requested = False
        self.mqtt_subscribed = False
        self.session_established = False
        self.selected_mqtt_port = self.config.MQTT_PORT
        self.selected_mqtt_port_source = "config_default"
        self.selected_mqtt_protocol = "mqtt311"
        self.selected_mqtt_protocol_value = getattr(mqtt, "MQTTv311", 4) if mqtt else 4
        self.selected_mqtt_clean_session = True
        self.selected_mqtt_clean_session_source = "default"
        self.last_init_error = None
        self.last_init_error_user_message = None
        self.legacy_mqtt_warnings = []
        self.username_token_is_structured = False
        self.username_token_contains_ip = False

    def _connection_debug(self, message, *args):
        if self.config.DEBUG_CONNECTION:
            logging.info(message, *args)

    @staticmethod
    def _reason_code_to_text(reason_code):
        if reason_code is None:
            return "unknown"
        if hasattr(reason_code, "value"):
            try:
                return f"{int(reason_code.value)}({reason_code})"
            except (TypeError, ValueError):
                return str(reason_code)
        try:
            return str(int(reason_code))
        except (TypeError, ValueError):
            return str(reason_code)

    @staticmethod
    def _is_success_reason(reason_code):
        if hasattr(reason_code, "value"):
            reason_code = reason_code.value
        return reason_code == 0

    def _notify_connection_debug_enabled(self):
        if self.config.DEBUG_CONNECTION and not self.connection_debug_notified:
            self.emit_status("MQTT连接调试已启用，请查看 edge_terminal.log")
            self.connection_debug_notified = True

    def _set_init_error(self, detail, user_message=None):
        self.last_init_error = detail
        self.last_init_error_user_message = user_message or detail

    def _clear_init_error(self):
        self.last_init_error = None
        self.last_init_error_user_message = None

    def _warn_legacy_mqtt_envs(self):
        warnings = []
        if self.config.MQTT_HOST_LEGACY:
            warnings.append(
                f"检测到未生效变量 XIAOZHI_MQTT_HOST={self.config.MQTT_HOST_LEGACY}，当前远端模式仍使用 OTA 下发的 mqtt.endpoint"
            )
        if self.config.MQTT_TLS_LEGACY:
            warnings.append(
                f"检测到未生效变量 XIAOZHI_MQTT_TLS={self.config.MQTT_TLS_LEGACY}，当前请使用 XIAOZHI_TLS_INSECURE=1 控制证书校验"
            )
        self.legacy_mqtt_warnings = warnings
        for warning in warnings:
            self.emit_error(warning)
        if warnings:
            self._connection_debug("当前 MQTT host 来源: mqtt.endpoint (OTA)")

    @staticmethod
    def _normalize_topic(topic):
        if topic is None:
            return None
        topic_text = str(topic).strip()
        if not topic_text or topic_text.lower() == "null":
            return None
        return topic_text

    def _get_subscribe_topic(self):
        return self._normalize_topic(self.mqtt_info.get("subscribe_topic"))

    def _get_publish_topic(self):
        return self._normalize_topic(self.mqtt_info.get("publish_topic"))

    @staticmethod
    def _sanitize_mqtt_info(mqtt_info):
        sanitized = {}
        for key, value in (mqtt_info or {}).items():
            if key in ("password", "token", "secret"):
                sanitized[key] = "<present>" if value else "<empty>"
            else:
                sanitized[key] = value
        return sanitized

    @staticmethod
    def _mask_token_value(key, value):
        if value is None:
            return None
        if key in ("password", "token", "secret"):
            return "<present>"
        text = str(value)
        if key == "ip":
            parts = text.split(".")
            if len(parts) == 4:
                return ".".join(parts[:3] + ["*"])
        if len(text) <= 8:
            return text
        return f"{text[:4]}...{text[-2:]}"

    def _inspect_username_token(self, username):
        if not self.config.DEBUG_CONNECTION or not username:
            return

        try:
            padded = str(username).strip()
            decoded = base64.b64decode(padded + "=" * (-len(padded) % 4), validate=False)
        except (ValueError, TypeError, binascii.Error) as exc:
            self._connection_debug("MQTT username 无法按 base64 解析: %s", exc)
            return

        try:
            decoded_text = decoded.decode("utf-8")
        except UnicodeDecodeError:
            self._connection_debug("MQTT username 可 base64 解码，但不是 UTF-8 文本")
            return

        try:
            decoded_json = json.loads(decoded_text)
        except json.JSONDecodeError:
            self._connection_debug("MQTT username 可解码为文本，但不是 JSON 结构")
            return

        if not isinstance(decoded_json, dict):
            self._connection_debug("MQTT username 解析结果不是对象结构: %s", type(decoded_json).__name__)
            return

        self.username_token_is_structured = True
        self.username_token_contains_ip = "ip" in decoded_json

        masked_payload = {
            key: self._mask_token_value(key, value)
            for key, value in decoded_json.items()
        }
        self._connection_debug(
            "MQTT username 结构化令牌: keys=%s contains_ip=%s contains_exp=%s contains_device=%s",
            sorted(decoded_json.keys()),
            self.username_token_contains_ip,
            "exp" in decoded_json,
            any(key in decoded_json for key in ("device", "device_id", "mac", "client_id")),
        )
        self._connection_debug("MQTT username 脱敏内容: %s", json.dumps(masked_payload, ensure_ascii=False))

    def _should_hint_rebind_device(self):
        return (
            self.selected_mqtt_protocol == "mqtt311"
            and not self.mqtt_connected
            and self.username_token_is_structured
            and self.username_token_contains_ip
        )

    def _should_hint_ota_metadata_compat(self):
        return (
            self.selected_mqtt_protocol == "mqtt311"
            and not self.mqtt_connected
            and self.username_token_is_structured
            and self.username_token_contains_ip
        )

    def _parse_port_value(self, value):
        if value in (None, ""):
            return None
        try:
            port = int(str(value).strip())
        except (TypeError, ValueError):
            self._connection_debug("忽略无效 MQTT 端口值: %s", value)
            return None
        if port <= 0:
            self._connection_debug("忽略非正整数 MQTT 端口值: %s", value)
            return None
        return port

    def _resolve_mqtt_port(self):
        override_port = self._parse_port_value(self.config.MQTT_PORT_OVERRIDE)
        if override_port is not None:
            return override_port, "env_override"

        ota_port = self._parse_port_value(self.mqtt_info.get("port"))
        if ota_port is not None:
            return ota_port, "ota"

        return self.config.MQTT_PORT, "config_default"

    def _resolve_mqtt_protocol(self):
        protocol_value = self.config.MQTT_PROTOCOL or self.mqtt_info.get("protocol") or self.mqtt_info.get("version")
        if protocol_value is None or str(protocol_value).strip() == "":
            return getattr(mqtt, "MQTTv311", 4), "mqtt311", "default"

        normalized = str(protocol_value).strip().lower().replace(".", "").replace("-", "")
        protocol_map = {
            "3": (getattr(mqtt, "MQTTv31", 3), "mqtt31"),
            "mqtt3": (getattr(mqtt, "MQTTv31", 3), "mqtt31"),
            "mqtt31": (getattr(mqtt, "MQTTv31", 3), "mqtt31"),
            "31": (getattr(mqtt, "MQTTv31", 3), "mqtt31"),
            "4": (getattr(mqtt, "MQTTv311", 4), "mqtt311"),
            "mqtt311": (getattr(mqtt, "MQTTv311", 4), "mqtt311"),
            "mqtt31.1": (getattr(mqtt, "MQTTv311", 4), "mqtt311"),
            "311": (getattr(mqtt, "MQTTv311", 4), "mqtt311"),
            "5": (getattr(mqtt, "MQTTv5", 5), "mqtt5"),
            "mqtt5": (getattr(mqtt, "MQTTv5", 5), "mqtt5"),
            "50": (getattr(mqtt, "MQTTv5", 5), "mqtt5"),
        }
        mapped = protocol_map.get(normalized)
        if mapped:
            source = "env_override" if self.config.MQTT_PROTOCOL else "ota"
            return mapped[0], mapped[1], source

        self._connection_debug("未知 MQTT 协议值 %s，回退到 mqtt311", protocol_value)
        return getattr(mqtt, "MQTTv311", 4), "mqtt311", "fallback"

    def _parse_bool_value(self, value):
        if value in (None, ""):
            return None
        text = str(value).strip().lower()
        if text in ("1", "true", "yes", "y", "on"):
            return True
        if text in ("0", "false", "no", "n", "off"):
            return False
        self._connection_debug("忽略无法识别的布尔值: %s", value)
        return None

    def _resolve_mqtt_clean_session(self, protocol_name):
        default_value = True
        if protocol_name == "mqtt5":
            return default_value, "mqtt5_default"

        override_value = self._parse_bool_value(self.config.MQTT_CLEAN_SESSION)
        if override_value is not None:
            return override_value, "env_override"

        ota_clean_session = self._parse_bool_value(
            self.mqtt_info.get("clean_session", self.mqtt_info.get("clean_start"))
        )
        if ota_clean_session is not None:
            return ota_clean_session, "ota"

        return default_value, "default"

    def _resolve_mqtt_runtime_options(self):
        port, port_source = self._resolve_mqtt_port()
        protocol_value, protocol_name, protocol_source = self._resolve_mqtt_protocol()
        clean_session, clean_session_source = self._resolve_mqtt_clean_session(protocol_name)
        self.selected_mqtt_port = port
        self.selected_mqtt_port_source = port_source
        self.selected_mqtt_protocol = protocol_name
        self.selected_mqtt_protocol_value = protocol_value
        self.selected_mqtt_clean_session = clean_session
        self.selected_mqtt_clean_session_source = clean_session_source
        self._connection_debug(
            "MQTT运行参数: port=%s(port_source=%s) protocol=%s(protocol_source=%s) clean_session=%s(clean_session_source=%s)",
            port,
            port_source,
            protocol_name,
            protocol_source,
            clean_session,
            clean_session_source,
        )
        if protocol_source == "env_override":
            self._connection_debug("MQTT协议试验模式: 使用环境变量覆盖协议为 %s", protocol_name)
        if clean_session_source == "env_override":
            self._connection_debug("MQTT会话试验模式: 使用环境变量覆盖 clean_session=%s", clean_session)

    def _build_mqtt_client_kwargs(self):
        kwargs = {
            "client_id": self.mqtt_info.get("client_id"),
            "protocol": self.selected_mqtt_protocol_value,
        }
        if self.selected_mqtt_protocol != "mqtt5":
            kwargs["clean_session"] = self.selected_mqtt_clean_session
        return kwargs

    def _log_mqtt_connection_info(self):
        mqtt_info = self._sanitize_mqtt_info(self.mqtt_info)
        self._connection_debug(
            "MQTT配置: endpoint=%s port=%s client_id=%s subscribe_topic=%s publish_topic=%s username_present=%s tls_insecure=%s",
            mqtt_info.get("endpoint"),
            mqtt_info.get("port", self.config.MQTT_PORT),
            mqtt_info.get("client_id"),
            mqtt_info.get("subscribe_topic"),
            mqtt_info.get("publish_topic"),
            bool(mqtt_info.get("username")),
            self.config.MQTT_TLS_INSECURE,
        )
        self._connection_debug("MQTT OTA keys: %s", sorted(mqtt_info.keys()))
        self._connection_debug("MQTT OTA详情: %s", json.dumps(mqtt_info, ensure_ascii=False))
        self._inspect_username_token(self.mqtt_info.get("username"))

    def _get_disconnect_stage_text(self):
        if not self.mqtt_connected:
            return "初始化阶段断开"
        if not self.session_established:
            return "已连接未建会话断开"
        return "会话运行中断开"

    def _reset_mqtt_state(self):
        self.mqtt_connected = False
        self.mqtt_subscribe_requested = False
        self.mqtt_subscribed = False
        self.session_established = False
        self.connected_once = False
        self.legacy_mqtt_warnings = []
        self.username_token_is_structured = False
        self.username_token_contains_ip = False
        self.selected_mqtt_port = self.config.MQTT_PORT
        self.selected_mqtt_port_source = "config_default"
        self.selected_mqtt_protocol = "mqtt311"
        self.selected_mqtt_protocol_value = getattr(mqtt, "MQTTv311", 4) if mqtt else 4
        self.selected_mqtt_clean_session = True
        self.selected_mqtt_clean_session_source = "default"

    def _reset_session_state(self):
        self.session_id = None
        self.listen_state = "stop"
        self.tts_state = None
        self.hello_inflight = False
        self.udp_info = {}
        self._stop_audio_streams()

    def _on_mqtt_log(self, client, userdata, level, buf):
        if not self.config.DEBUG_CONNECTION:
            return
        message = f"paho-mqtt[{level}]: {buf}"
        if level >= getattr(mqtt, "MQTT_LOG_ERR", 8):
            logging.error(message)
        elif level >= getattr(mqtt, "MQTT_LOG_WARNING", 4):
            logging.warning(message)
        else:
            logging.info(message)

    def _on_connect_fail(self, client, userdata):
        self._connection_debug(
            "MQTT connect_fail: endpoint=%s port=%s client_id=%s username_present=%s",
            self.mqtt_info.get("endpoint"),
            self.config.MQTT_PORT,
            self.mqtt_info.get("client_id"),
            bool(self.mqtt_info.get("username")),
        )

    def _on_subscribe(self, client, userdata, mid, granted_qos, properties=None):
        self.mqtt_subscribed = True
        self._connection_debug("MQTT订阅确认: mid=%s qos=%s", mid, granted_qos)

    def emit_status(self, text):
        if self.on_status:
            self.on_status(text)

    def emit_error(self, text):
        if self.on_error:
            self.on_error(text)
        logging.error(text)

    def emit_text(self, message):
        if self.on_text:
            self.on_text(message, session_id=self.session_id)

    def _emit_assistant_reply(self, message):
        text = (message.get("text") or "").strip()
        if not text:
            return
        role = (message.get("role") or "").lower()
        message_type = message.get("type")
        if role in ("assistant", "system", "bot", "ai") or message_type == "tts":
            self.emit_status(f"小智原生回复：{text}")

    def _debug_mqtt_message(self, msg, message=None):
        if not self.config.DEBUG_MQTT:
            return

        raw_payload = msg.payload
        if isinstance(raw_payload, bytes):
            raw_payload_text = raw_payload.decode("utf-8", errors="replace")
        else:
            raw_payload_text = str(raw_payload)

        logging.info("MQTT原始主题: %s", msg.topic)
        logging.info("MQTT原始payload: %s", raw_payload_text)

        if message is None:
            self.emit_status("MQTT调试：收到原始消息，解析失败")
            return

        logging.info("MQTT解析后消息: %s", json.dumps(message, ensure_ascii=False))
        logging.info(
            "MQTT关键字段: type=%s role=%s state=%s text=%s",
            message.get("type"),
            message.get("role"),
            message.get("state"),
            message.get("text"),
        )
        self.emit_status(f"MQTT调试：收到 {message.get('type') or 'unknown'} 消息")

    def _debug_protocol_message(self, message):
        if not self.config.DEBUG_PROTOCOL:
            return

        payload = message.get("payload")
        protocol_view = {
            "type": message.get("type"),
            "role": message.get("role"),
            "state": message.get("state"),
            "session_id": message.get("session_id"),
            "has_text": bool(message.get("text")),
            "payload_keys": sorted(payload.keys()) if isinstance(payload, dict) else [],
            "keys": sorted(message.keys()),
        }
        logging.info("协议调试：消息概览 %s", json.dumps(protocol_view, ensure_ascii=False))
        if "mcp" in message or message.get("type") == "mcp":
            logging.info("协议调试：检测到 mcp 相关消息 %s", json.dumps(message, ensure_ascii=False))
        if isinstance(payload, dict):
            if payload.get("jsonrpc"):
                logging.info("协议调试：检测到 jsonrpc payload %s", json.dumps(payload, ensure_ascii=False))
            if payload.get("method") or payload.get("id") is not None or payload.get("result") is not None:
                logging.info(
                    "协议调试：payload method=%s id=%s has_result=%s",
                    payload.get("method"),
                    payload.get("id"),
                    payload.get("result") is not None,
                )
        if self.last_protocol_probe:
            logging.info(
                "协议调试：最近一次候选播报 payload %s",
                json.dumps(self.last_protocol_probe, ensure_ascii=False),
            )

    def get_ota_version(self):
        if not self.config.DEVICE_MAC_ADDR:
            self._set_init_error("未配置 XIAOZHI_MAC_ADDR，无法获取 OTA 配置")
            self.emit_error("未配置 XIAOZHI_MAC_ADDR，无法获取 OTA 配置")
            return False

        headers = {
            "Device-Id": self.config.DEVICE_MAC_ADDR,
            "Content-Type": "application/json",
        }
        payload = {
            "mac_address": self.config.DEVICE_MAC_ADDR,
            "application": {
                "name": self.config.OTA_APP_NAME,
                "version": self.config.OTA_APP_VERSION,
            },
            "board": {"type": self.config.OTA_BOARD_TYPE},
        }

        try:
            self._connection_debug(
                "OTA请求元数据: app_name=%s app_version=%s board_type=%s",
                self.config.OTA_APP_NAME,
                self.config.OTA_APP_VERSION,
                self.config.OTA_BOARD_TYPE,
            )
            response = requests.post(
                self.config.OTA_VERSION_URL,
                headers=headers,
                data=json.dumps(payload),
                timeout=10,
            )
            response.raise_for_status()
            body = response.json()
            self.mqtt_info = body.get("mqtt", {})
            self._notify_connection_debug_enabled()
            self._log_mqtt_connection_info()
            self.emit_status("配置更新成功")
            return True
        except Exception as exc:  # pragma: no cover - network dependent
            self._set_init_error(f"OTA 配置拉取失败: {exc}", "OTA 配置拉取失败，请检查外网和 DNS")
            self.emit_error(f"配置更新失败: {exc}")
            return False

    def start(self):
        self.running = True
        self._clear_init_error()
        self._reset_mqtt_state()
        self._reset_session_state()
        self._warn_legacy_mqtt_envs()
        self._check_audio_dependencies()
        if not self.get_ota_version():
            return False
        return self.setup_mqtt()

    def setup_mqtt(self):
        if mqtt is None:
            self.emit_error("当前环境未安装 paho-mqtt，无法连接小智 MQTT")
            return False

        try:
            self.expected_disconnect = False
            self._reset_mqtt_state()
            self._reset_session_state()
            self._resolve_mqtt_runtime_options()
            client_kwargs = self._build_mqtt_client_kwargs()
            self._connection_debug("MQTT客户端创建参数: %s", client_kwargs)
            self.mqtt_client = mqtt.Client(**client_kwargs)
            if hasattr(self.mqtt_client, "reconnect_delay_set"):
                min_delay = max(1, self.config.RECONNECT_INTERVAL)
                max_delay = max(min_delay * 3, min_delay + 2)
                self.mqtt_client.reconnect_delay_set(min_delay=min_delay, max_delay=max_delay)
                self._connection_debug("MQTT重连退避已启用: min_delay=%s max_delay=%s", min_delay, max_delay)
            if self.config.DEBUG_CONNECTION and hasattr(self.mqtt_client, "enable_logger"):
                self.mqtt_client.enable_logger(logging.getLogger())
                self._connection_debug("已启用 paho-mqtt 内部日志桥接")
            if self.mqtt_info.get("username"):
                self.mqtt_client.username_pw_set(
                    self.mqtt_info.get("username"),
                    self.mqtt_info.get("password"),
                )
            if self.config.MQTT_TLS_INSECURE:
                insecure_context = ssl.create_default_context()
                insecure_context.check_hostname = False
                insecure_context.verify_mode = ssl.CERT_NONE
                self.mqtt_client.tls_set_context(insecure_context)
                self.emit_status("已启用 MQTT TLS 测试模式，跳过证书校验")
            else:
                self.mqtt_client.tls_set()
                self._connection_debug("MQTT TLS 模式: strict")
            self.mqtt_client.on_connect = self._on_connect
            self.mqtt_client.on_disconnect = self._on_disconnect
            self.mqtt_client.on_message = self._on_message
            self.mqtt_client.on_log = self._on_mqtt_log
            if hasattr(self.mqtt_client, "on_connect_fail"):
                self.mqtt_client.on_connect_fail = self._on_connect_fail
            if hasattr(self.mqtt_client, "on_subscribe"):
                self.mqtt_client.on_subscribe = self._on_subscribe
            self._connection_debug(
                "准备连接 MQTT endpoint=%s port=%s keepalive=%s protocol=%s clean_session=%s host_source=%s tls_insecure=%s",
                self.mqtt_info.get("endpoint"),
                self.selected_mqtt_port,
                self.config.MQTT_KEEPALIVE,
                self.selected_mqtt_protocol,
                self.selected_mqtt_clean_session,
                "mqtt.endpoint(OTA)",
                self.config.MQTT_TLS_INSECURE,
            )
            self.mqtt_client.connect(
                self.mqtt_info.get("endpoint"),
                self.selected_mqtt_port,
                self.config.MQTT_KEEPALIVE,
            )
            self.mqtt_client.loop_start()
            self._connection_debug("MQTT网络循环已启动")
            threading.Thread(target=self._heartbeat_loop, daemon=True).start()
            self.emit_status("MQTT连接初始化完成")
            return True
        except (socket.timeout, TimeoutError) as exc:
            detail = (
                f"MQTT connect timeout: endpoint={self.mqtt_info.get('endpoint')} "
                f"port={self.selected_mqtt_port} protocol={self.selected_mqtt_protocol} "
                f"tls_insecure={self.config.MQTT_TLS_INSECURE} source={self.selected_mqtt_port_source}"
            )
            self._set_init_error(detail, "MQTT 远端连接超时，请检查 endpoint、端口和外网可达性")
            self._connection_debug("诊断提示：当前属于 socket 连接超时阶段")
            self.emit_error(f"MQTT 连接初始化失败: {exc}")
            return False
        except OSError as exc:
            if exc.errno in (errno.ETIMEDOUT, 110, 10060):
                detail = (
                    f"MQTT connect timeout: endpoint={self.mqtt_info.get('endpoint')} "
                    f"port={self.selected_mqtt_port} protocol={self.selected_mqtt_protocol} "
                    f"tls_insecure={self.config.MQTT_TLS_INSECURE} source={self.selected_mqtt_port_source}"
                )
                self._set_init_error(detail, "MQTT 远端连接超时，请检查 endpoint、端口和外网可达性")
                self._connection_debug("诊断提示：当前属于 socket 连接超时阶段")
            elif exc.errno in (errno.ECONNREFUSED, 111, 10061):
                detail = (
                    f"MQTT connect refused: endpoint={self.mqtt_info.get('endpoint')} "
                    f"port={self.selected_mqtt_port} protocol={self.selected_mqtt_protocol}"
                )
                self._set_init_error(detail, "MQTT 连接被拒绝，请检查远端端口和 broker 状态")
                self._connection_debug("诊断提示：当前属于远端端口拒绝连接阶段")
            else:
                self._set_init_error(f"MQTT 连接初始化失败: {exc}")
            self.emit_error(f"MQTT 连接初始化失败: {exc}")
            return False
        except Exception as exc:  # pragma: no cover - network dependent
            self._set_init_error(f"MQTT 连接初始化失败: {exc}")
            self.emit_error(f"MQTT 连接初始化失败: {exc}")
            return False

    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if self._is_success_reason(rc):
            self.connected_once = True
            self.expected_disconnect = False
            self.mqtt_connected = True
            self.last_heartbeat = 0
            topic = self._get_subscribe_topic()
            if topic:
                self.mqtt_subscribe_requested = True
                client.subscribe(topic)
                self._connection_debug("MQTT订阅成功: topic=%s", topic)
            else:
                self._connection_debug("MQTT未配置有效 subscribe_topic，跳过订阅")
            self.emit_status("MQTT连接成功")
            if self.config.AUTO_HELLO_ON_CONNECT and not self.session_id and not self.hello_inflight:
                self._connection_debug("MQTT已连接，自动发送 HELLO 建立会话")
                self.send_hello_message(source="auto")
        else:
            self.emit_error(f"MQTT连接失败，错误码: {self._reason_code_to_text(rc)}")

    def _on_disconnect(self, client, userdata, *args):
        if not args:
            rc = "unknown"
        elif len(args) == 1:
            rc = args[0]
        else:
            rc = args[1]
        stage_text = self._get_disconnect_stage_text()
        context_text = (
            f"endpoint={self.mqtt_info.get('endpoint')} port={self.selected_mqtt_port} port_source={self.selected_mqtt_port_source} "
            f"client_id={self.mqtt_info.get('client_id')} username_present={bool(self.mqtt_info.get('username'))} "
            f"protocol={self.selected_mqtt_protocol} clean_session={self.selected_mqtt_clean_session} "
            f"clean_session_source={self.selected_mqtt_clean_session_source} "
            f"subscribe_requested={self.mqtt_subscribe_requested} subscribed={self.mqtt_subscribed} "
            f"session_established={self.session_established}"
        )
        self._reset_session_state()
        if self.expected_disconnect or not self.running:
            self._connection_debug("MQTT连接已按预期关闭: rc=%s", self._reason_code_to_text(rc))
            return

        reason_text = self._reason_code_to_text(rc)
        self.emit_error(f"MQTT连接断开（{stage_text}，rc={reason_text}），尝试重连...")
        self._connection_debug("MQTT断开上下文: %s", context_text)
        if not self.mqtt_connected:
            self._connection_debug("诊断提示：当前已发送 CONNECT 但未收到成功 CONNACK，broker 可能在鉴权或协议校验后主动关闭连接")
            if self._should_hint_rebind_device():
                rebind_hint = (
                    "诊断提示：当前更像小智平台侧设备绑定或鉴权状态异常，"
                    "建议在设备管理页解绑后重新绑定该 MAC 再重试"
                )
                self._set_init_error(rebind_hint, "小智平台鉴权可能拒绝了当前设备，请在设备管理页解绑后重新绑定此 MAC")
                self.emit_error(rebind_hint)
            if self._should_hint_ota_metadata_compat():
                self._connection_debug(
                    "诊断提示：若设备已重绑仍失败，下一步优先试 mqtt31 或覆盖 OTA 请求元数据 "
                    "(XIAOZHI_OTA_APP_VERSION / XIAOZHI_OTA_BOARD_TYPE)"
                )
        self.mqtt_connected = False
        self.mqtt_subscribed = False
        self.session_established = False
        time.sleep(self.config.RECONNECT_INTERVAL)
        if not self.running:
            return
        try:
            result = client.reconnect()
            if result not in (None, getattr(mqtt, "MQTT_ERR_SUCCESS", 0)):
                self.emit_error(f"MQTT重连返回非成功状态: {result}")
            else:
                self._connection_debug("MQTT重连请求已发出")
        except Exception as exc:  # pragma: no cover - network dependent
            self.emit_error(f"MQTT重连失败: {exc}")

    def _on_message(self, client, userdata, msg):
        try:
            message = json.loads(msg.payload)
        except Exception as exc:
            self._debug_mqtt_message(msg, message=None)
            self.emit_error(f"消息解析失败: {exc}")
            return

        self._debug_mqtt_message(msg, message=message)
        self._debug_protocol_message(message)

        message_type = message.get("type")
        if message_type == "hello":
            self._handle_hello_message(message)
        elif message_type == "goodbye":
            self._handle_goodbye_message(message)
        elif message_type == "tts":
            self.tts_state = message.get("state")
            text = (message.get("text") or "").strip()
            if text:
                logging.info("原生TTS文本：%s", text)

        if message.get("text"):
            self._emit_assistant_reply(message)
            self.emit_text(message)

    def _handle_hello_message(self, message):
        self.hello_inflight = False
        self.session_established = True
        self.session_id = message.get("session_id", self.session_id)
        if message.get("audio_params"):
            self.audio_params = message.get("audio_params")
        if message.get("udp"):
            self.udp_info = message.get("udp")
        self.emit_status("会话已建立")

        if self.udp_info:
            if self._restart_audio_streams():
                self.emit_status("音频流已建立")
            else:
                self.emit_error("音频流建立失败，请检查麦克风、扬声器和依赖")

    def _handle_goodbye_message(self, _message):
        self._reset_session_state()
        self.emit_status("会话已结束")

    def _check_audio_dependencies(self):
        missing = []
        if pyaudio is None:
            missing.append("pyaudio")
        if opuslib is None:
            missing.append("opuslib")
        if Cipher is None:
            missing.append("cryptography")
        if missing:
            self.emit_error(f"音频链路依赖缺失：{', '.join(missing)}")
            return False
        return True

    def _ensure_audio_engine(self):
        if pyaudio is None:
            raise RuntimeError("未安装 pyaudio，无法采集麦克风音频")
        if self.audio_engine is None:
            self.audio_engine = pyaudio.PyAudio()
        return self.audio_engine

    @staticmethod
    def _aes_ctr_encrypt(key_bytes, nonce_bytes, plaintext):
        cipher = Cipher(algorithms.AES(key_bytes), modes.CTR(nonce_bytes), backend=default_backend())
        encryptor = cipher.encryptor()
        return encryptor.update(plaintext) + encryptor.finalize()

    @staticmethod
    def _aes_ctr_decrypt(key_bytes, nonce_bytes, ciphertext):
        cipher = Cipher(algorithms.AES(key_bytes), modes.CTR(nonce_bytes), backend=default_backend())
        decryptor = cipher.decryptor()
        return decryptor.update(ciphertext) + decryptor.finalize()

    def _restart_audio_streams(self):
        if not self._check_audio_dependencies():
            return False
        if not self.udp_info:
            self.emit_error("缺少 UDP 音频配置，无法建立音频流")
            return False

        self._stop_audio_streams()

        try:
            self._ensure_audio_engine()
            udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp_socket.settimeout(1)
            udp_socket.connect((self.udp_info["server"], self.udp_info["port"]))
        except Exception as exc:  # pragma: no cover - network dependent
            self.emit_error(f"UDP 连接失败: {exc}")
            return False

        with self.audio_lock:
            self.local_sequence = 0
            self.udp_socket = udp_socket
            self.recv_audio_thread = threading.Thread(
                target=self._recv_audio_loop,
                args=(udp_socket,),
                daemon=True,
            )
            self.send_audio_thread = threading.Thread(
                target=self._send_audio_loop,
                args=(udp_socket,),
                daemon=True,
            )
            self.recv_audio_thread.start()
            self.send_audio_thread.start()

        return True

    def _stop_audio_streams(self):
        with self.audio_lock:
            udp_socket = self.udp_socket
            recv_thread = self.recv_audio_thread
            send_thread = self.send_audio_thread
            self.udp_socket = None
            self.recv_audio_thread = None
            self.send_audio_thread = None

        if udp_socket:
            try:
                udp_socket.close()
            except OSError:
                pass

        for thread in (recv_thread, send_thread):
            if thread and thread.is_alive():
                thread.join(timeout=1)

    def _send_audio_loop(self, udp_socket):
        engine = self._ensure_audio_engine()
        frame_samples = int(
            self.config.AUDIO_INPUT_RATE * self.config.AUDIO_FRAME_DURATION_MS / 1000
        )
        input_device_index = (
            int(self.config.AUDIO_INPUT_DEVICE_INDEX)
            if self.config.AUDIO_INPUT_DEVICE_INDEX is not None
            else None
        )

        mic = engine.open(
            format=pyaudio.paInt16,
            channels=self.config.AUDIO_CHANNELS,
            rate=self.config.AUDIO_INPUT_RATE,
            input=True,
            frames_per_buffer=frame_samples,
            input_device_index=input_device_index,
        )
        encoder = opuslib.Encoder(
            self.config.AUDIO_INPUT_RATE,
            self.config.AUDIO_CHANNELS,
            opuslib.APPLICATION_AUDIO,
        )

        try:
            while self.running and self.session_id and self.udp_socket is udp_socket:
                if self.listen_state == "stop":
                    time.sleep(0.05)
                    continue

                try:
                    pcm_data = mic.read(frame_samples, exception_on_overflow=False)
                except TypeError:
                    pcm_data = mic.read(frame_samples)
                encoded_data = encoder.encode(pcm_data, frame_samples)

                self.local_sequence += 1
                nonce_hex = self.udp_info["nonce"]
                packet_nonce_hex = (
                    nonce_hex[0:4]
                    + format(len(encoded_data), "04x")
                    + nonce_hex[8:24]
                    + format(self.local_sequence, "08x")
                )
                encrypted_data = self._aes_ctr_encrypt(
                    bytes.fromhex(self.udp_info["key"]),
                    bytes.fromhex(packet_nonce_hex),
                    bytes(encoded_data),
                )
                packet = bytes.fromhex(packet_nonce_hex) + encrypted_data

                try:
                    udp_socket.send(packet)
                except socket.error as exc:
                    if getattr(exc, "errno", None) == errno.ENETUNREACH:
                        self.emit_error("音频发送失败：网络不可达")
                        break
                    raise
        except Exception as exc:  # pragma: no cover - hardware dependent
            self.emit_error(f"音频发送错误: {exc}")
        finally:
            mic.stop_stream()
            mic.close()

    def _recv_audio_loop(self, udp_socket):
        engine = self._ensure_audio_engine()
        sample_rate = int(self.audio_params.get("sample_rate", self.config.AUDIO_INPUT_RATE))
        channels = int(self.audio_params.get("channels", self.config.AUDIO_CHANNELS))
        frame_duration = int(
            self.audio_params.get("frame_duration", self.config.AUDIO_FRAME_DURATION_MS)
        )
        frame_samples = int(sample_rate * frame_duration / 1000)
        output_device_index = (
            int(self.config.AUDIO_OUTPUT_DEVICE_INDEX)
            if self.config.AUDIO_OUTPUT_DEVICE_INDEX is not None
            else None
        )

        spk = engine.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=sample_rate,
            output=True,
            frames_per_buffer=frame_samples,
            output_device_index=output_device_index,
        )
        decoder = opuslib.Decoder(sample_rate, channels)

        try:
            while self.running and self.session_id and self.udp_socket is udp_socket:
                try:
                    packet = udp_socket.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break

                nonce_bytes = packet[:16]
                encrypted_payload = packet[16:]
                try:
                    decoded_payload = self._aes_ctr_decrypt(
                        bytes.fromhex(self.udp_info["key"]),
                        nonce_bytes,
                        encrypted_payload,
                    )
                    pcm_data = decoder.decode(decoded_payload, frame_samples)
                    if self.play_remote_tts:
                        spk.write(pcm_data)
                except Exception as exc:  # pragma: no cover - hardware dependent
                    self.emit_error(f"音频接收错误: {exc}")
                    break
        finally:
            spk.stop_stream()
            spk.close()

    def send_hello_message(self, source="manual"):
        if not self.mqtt_client or not self.mqtt_client.is_connected():
            self._connection_debug("跳过 HELLO：MQTT 尚未连接")
            return False
        publish_topic = self._get_publish_topic()
        if not publish_topic:
            self.emit_error("HELLO 发送失败：缺少 publish_topic")
            return False
        payload = {
            "type": "hello",
            "version": 3,
            "transport": "udp",
            "audio_params": {
                "format": "opus",
                "sample_rate": self.config.AUDIO_INPUT_RATE,
                "channels": self.config.AUDIO_CHANNELS,
                "frame_duration": self.config.AUDIO_FRAME_DURATION_MS,
            },
        }
        publish_result = self.mqtt_client.publish(publish_topic, json.dumps(payload))
        result_code = getattr(publish_result, "rc", getattr(mqtt, "MQTT_ERR_SUCCESS", 0))
        if result_code != getattr(mqtt, "MQTT_ERR_SUCCESS", 0):
            self.emit_error(f"HELLO 发送失败，错误码: {result_code}")
            return False
        self.hello_inflight = True
        self._connection_debug("HELLO 已发送: source=%s", source)
        self.emit_status("HELLO 已发送")
        return True

    def send_listen_message(self, state):
        if not self.mqtt_client or not self.session_id:
            return
        payload = {
            "session_id": self.session_id,
            "type": "listen",
            "state": state,
            "mode": "manual",
        }
        self.listen_state = state
        self.mqtt_client.publish(self.mqtt_info.get("publish_topic"), json.dumps(payload))
        self.emit_status("倾听中" if state == "start" else "待命")

    def send_protocol_probe(self, payload):
        if not self.config.DEBUG_PROTOCOL:
            return False
        if not self.mqtt_client or not self.session_id:
            self.emit_error("协议探测失败：当前没有活跃会话")
            return False

        probe_payload = dict(payload or {})
        probe_payload.setdefault("session_id", self.session_id)
        self.last_protocol_probe = probe_payload
        logging.info("协议调试：发送候选上行 payload %s", json.dumps(probe_payload, ensure_ascii=False))
        self.mqtt_client.publish(self.mqtt_info.get("publish_topic"), json.dumps(probe_payload, ensure_ascii=False))
        self.emit_status("协议调试：已发送候选播报 payload")
        return True

    def try_speak_answer(self, answer, session_id=None):
        if not self.config.ENABLE_NATIVE_ANSWER_BRIDGE:
            return False

        content = (answer or "").strip()
        if not content:
            return False
        if not self.mqtt_client:
            logging.info("原生播报桥接跳过：MQTT 客户端未初始化")
            return False
        active_session_id = session_id or self.session_id
        if not active_session_id:
            logging.info("原生播报桥接跳过：当前没有可用 session_id")
            return False

        candidate_payloads = [
            {
                "type": "mcp",
                "session_id": active_session_id,
                "payload": {"action": "speak", "text": content},
            },
            {
                "type": "mcp",
                "session_id": active_session_id,
                "payload": {
                    "jsonrpc": "2.0",
                    "id": "edge-answer-1",
                    "method": "conversation.reply",
                    "params": {"text": content},
                },
            },
            {
                "type": "mcp",
                "session_id": active_session_id,
                "payload": {
                    "jsonrpc": "2.0",
                    "id": "edge-answer-2",
                    "method": "tool_result",
                    "result": {"text": content},
                },
            },
            {
                "type": "reply",
                "session_id": active_session_id,
                "text": content,
            },
            {
                "type": "tts",
                "session_id": active_session_id,
                "state": "start",
                "text": content,
            },
        ]

        if not self.config.DEBUG_PROTOCOL:
            logging.info("原生播报桥接已跳过：未开启 XIAOZHI_DEBUG_PROTOCOL，当前仅记录桥接意图")
            self.emit_status("原生播报未接管，当前声音仍来自小智云端")
            return False

        for payload in candidate_payloads:
            if self.send_protocol_probe(payload):
                logging.info("原生播报桥接：已尝试发送候选 payload type=%s", payload.get("type"))
                return True
        self.emit_status("原生播报未接管，当前声音仍来自小智云端")
        return False

    def start_listening(self):
        if not self.session_id:
            if not self.hello_inflight:
                self.send_hello_message()
            time.sleep(0.5)
        self.send_listen_message("start")

    def stop_listening(self):
        self.send_listen_message("stop")

    def _heartbeat_loop(self):
        while self.running:
            if self.mqtt_client and self.mqtt_client.is_connected():
                if time.time() - self.last_heartbeat > self.config.HEARTBEAT_INTERVAL:
                    try:
                        self.mqtt_client.publish(
                            self.mqtt_info.get("publish_topic"),
                            json.dumps({"type": "heartbeat"}),
                        )
                        self.last_heartbeat = time.time()
                    except Exception as exc:  # pragma: no cover - network dependent
                        self.emit_error(f"心跳发送失败: {exc}")
            time.sleep(1)

    def shutdown(self):
        self.running = False
        self.expected_disconnect = True
        self._reset_session_state()
        if self.mqtt_client:
            try:
                self.mqtt_client.loop_stop()
                self.mqtt_client.disconnect()
            except Exception:  # pragma: no cover - best effort cleanup
                pass
        if self.audio_engine:
            self.audio_engine.terminate()
            self.audio_engine = None
