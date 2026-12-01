import os


class EdgeTerminalConfig:
    BACKEND_BASE_URL = os.environ.get("EDGE_BACKEND_BASE_URL", "http://127.0.0.1:5000/api")
    EDGE_QUERY_PATH = os.environ.get("EDGE_QUERY_PATH", "/edge/query")
    HTTP_TIMEOUT = int(os.environ.get("EDGE_HTTP_TIMEOUT", "15"))
    VOICE_INPUT_MODE = os.environ.get("EDGE_VOICE_INPUT_MODE", "local_asr").lower()

    DISPLAY = os.environ.get("DISPLAY", ":0")
    XAUTHORITY = os.environ.get("XAUTHORITY", "/home/pi/.Xauthority")

    GPIO_BUTTON_PIN = int(os.environ.get("EDGE_BUTTON_PIN", "13"))
    FULLSCREEN = os.environ.get("EDGE_FULLSCREEN", "1") == "1"

    OTA_VERSION_URL = os.environ.get("XIAOZHI_OTA_VERSION_URL", "https://api.tenclass.net/xiaozhi/ota/")
    DEVICE_MAC_ADDR = os.environ.get("XIAOZHI_MAC_ADDR", "")
    OTA_APP_NAME = os.environ.get("XIAOZHI_OTA_APP_NAME", "xiaozhi")
    OTA_APP_VERSION = os.environ.get("XIAOZHI_OTA_APP_VERSION", "0.9.9")
    OTA_BOARD_TYPE = os.environ.get("XIAOZHI_OTA_BOARD_TYPE", "bread-compact-wifi")

    MQTT_PORT = int(os.environ.get("XIAOZHI_MQTT_PORT", "8883"))
    MQTT_PORT_OVERRIDE = os.environ.get("XIAOZHI_MQTT_PORT_OVERRIDE")
    MQTT_KEEPALIVE = int(os.environ.get("XIAOZHI_MQTT_KEEPALIVE", "60"))
    HEARTBEAT_INTERVAL = int(os.environ.get("XIAOZHI_HEARTBEAT_INTERVAL", "30"))
    RECONNECT_INTERVAL = int(os.environ.get("XIAOZHI_RECONNECT_INTERVAL", "5"))
    MQTT_PROTOCOL = os.environ.get("XIAOZHI_MQTT_PROTOCOL", "")
    MQTT_CLEAN_SESSION = os.environ.get("XIAOZHI_MQTT_CLEAN_SESSION", "")
    MQTT_HOST_LEGACY = os.environ.get("XIAOZHI_MQTT_HOST", "")
    MQTT_TLS_LEGACY = os.environ.get("XIAOZHI_MQTT_TLS", "")
    MQTT_TLS_INSECURE = os.environ.get("XIAOZHI_TLS_INSECURE", "0") == "1"
    AUTO_HELLO_ON_CONNECT = os.environ.get("XIAOZHI_AUTO_HELLO_ON_CONNECT", "1") == "1"
    DEBUG_CONNECTION = os.environ.get("XIAOZHI_DEBUG_CONNECTION", "0") == "1"
    DEBUG_MQTT = os.environ.get("XIAOZHI_DEBUG_MQTT", "0") == "1"
    DEBUG_PROTOCOL = os.environ.get("XIAOZHI_DEBUG_PROTOCOL", "0") == "1"
    ENABLE_NATIVE_ANSWER_BRIDGE = os.environ.get("XIAOZHI_ENABLE_NATIVE_ANSWER_BRIDGE", "1") == "1"
    USE_BACKEND_ANSWER_AUDIO = os.environ.get("EDGE_USE_BACKEND_ANSWER_AUDIO", "1") == "1"
    ANSWER_AUDIO_VOICE_KEYWORD = os.environ.get("EDGE_ANSWER_AUDIO_VOICE_KEYWORD", "zh")
    ANSWER_AUDIO_VOICE_NAME = os.environ.get("EDGE_ANSWER_AUDIO_VOICE_NAME", "")
    ANSWER_AUDIO_VOICE_ID = os.environ.get("EDGE_ANSWER_AUDIO_VOICE_ID", "")
    QA_MODE = os.environ.get("EDGE_QA_MODE", "auto")
    OLLAMA_BASE_URL = os.environ.get("EDGE_OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    OLLAMA_MODEL = os.environ.get("EDGE_OLLAMA_MODEL", "qwen2.5:1.5b-instruct")
    OLLAMA_TIMEOUT = int(os.environ.get("EDGE_OLLAMA_TIMEOUT", "45"))
    LOCAL_CONTEXT_CACHE_FILE = os.environ.get("EDGE_LOCAL_CONTEXT_CACHE_FILE", "edge_local_context_cache.json")
    LOCAL_TTS_ENABLED = os.environ.get("EDGE_LOCAL_TTS_ENABLED", "1") == "1"
    LOCAL_TTS_FALLBACK = os.environ.get("EDGE_LOCAL_TTS_FALLBACK", "0") == "1"
    LOCAL_TTS_ENGINE = os.environ.get("EDGE_LOCAL_TTS_ENGINE", "auto")
    LOCAL_TTS_VOICE = os.environ.get("EDGE_LOCAL_TTS_VOICE", "zh")
    LOCAL_TTS_RATE = int(os.environ.get("EDGE_LOCAL_TTS_RATE", "165"))

    AUDIO_INPUT_RATE = int(os.environ.get("XIAOZHI_AUDIO_INPUT_RATE", "16000"))
    AUDIO_CHANNELS = int(os.environ.get("XIAOZHI_AUDIO_CHANNELS", "1"))
    AUDIO_FRAME_DURATION_MS = int(os.environ.get("XIAOZHI_AUDIO_FRAME_DURATION_MS", "60"))
    AUDIO_INPUT_DEVICE_INDEX = os.environ.get("XIAOZHI_AUDIO_INPUT_DEVICE_INDEX")
    AUDIO_OUTPUT_DEVICE_INDEX = os.environ.get("XIAOZHI_AUDIO_OUTPUT_DEVICE_INDEX")
    ASR_MODEL_PATH = os.environ.get("EDGE_ASR_MODEL_PATH", os.path.join("edge_terminal", "models", "vosk-cn"))
    ASR_SAMPLE_RATE = int(os.environ.get("EDGE_ASR_SAMPLE_RATE", str(AUDIO_INPUT_RATE)))
    ASR_CHANNELS = int(os.environ.get("EDGE_ASR_CHANNELS", str(AUDIO_CHANNELS)))
    ASR_FRAMES_PER_BUFFER = int(os.environ.get("EDGE_ASR_FRAMES_PER_BUFFER", "1024"))
    ASR_MIN_TEXT_LENGTH = int(os.environ.get("EDGE_ASR_MIN_TEXT_LENGTH", "2"))
    ASR_INPUT_DEVICE_INDEX = os.environ.get("EDGE_ASR_INPUT_DEVICE_INDEX", AUDIO_INPUT_DEVICE_INDEX)

    GESTURE_ENABLED = os.environ.get("EDGE_GESTURE_ENABLED", "0") == "1"
    GESTURE_MODEL_PATH = os.environ.get("EDGE_GESTURE_MODEL_PATH", os.path.join("edge_terminal", "models", "gesture_recognizer.task"))
    GESTURE_CAMERA_WIDTH = int(os.environ.get("EDGE_GESTURE_CAMERA_WIDTH", "640"))
    GESTURE_CAMERA_HEIGHT = int(os.environ.get("EDGE_GESTURE_CAMERA_HEIGHT", "480"))
    GESTURE_TRIGGER_COOLDOWN_MS = int(os.environ.get("EDGE_GESTURE_TRIGGER_COOLDOWN_MS", "1400"))
    GESTURE_STABLE_FRAMES = int(os.environ.get("EDGE_GESTURE_STABLE_FRAMES", "4"))
    GESTURE_HISTORY_FRAMES = int(
        os.environ.get("EDGE_GESTURE_HISTORY_FRAMES", str(max(2, GESTURE_STABLE_FRAMES + 1)))
    )
    GESTURE_CONFIRM_FRAMES = int(os.environ.get("EDGE_GESTURE_CONFIRM_FRAMES", "2"))
    GESTURE_FIST_CONFIRM_FRAMES = int(
        os.environ.get("EDGE_GESTURE_FIST_CONFIRM_FRAMES", "2")
    )
    GESTURE_FIST_SCORE_THRESHOLD = float(os.environ.get("EDGE_GESTURE_FIST_SCORE_THRESHOLD", "0.65"))
    GESTURE_FIST_MAX_PINCH_RATIO = float(os.environ.get("EDGE_GESTURE_FIST_MAX_PINCH_RATIO", "0.90"))
    GESTURE_FIST_MAX_SWIPE_CONFLICT = float(os.environ.get("EDGE_GESTURE_FIST_MAX_SWIPE_CONFLICT", "0.35"))
    GESTURE_FIST_MIN_PALM_WIDTH = float(os.environ.get("EDGE_GESTURE_FIST_MIN_PALM_WIDTH", "0.06"))
    GESTURE_FIST_MAX_OPEN_FINGERS = int(os.environ.get("EDGE_GESTURE_FIST_MAX_OPEN_FINGERS", "1"))
    GESTURE_FIST_MIN_FOLDED_FINGERS = int(os.environ.get("EDGE_GESTURE_FIST_MIN_FOLDED_FINGERS", "3"))
    GESTURE_SWIPE_THRESHOLD = float(os.environ.get("EDGE_GESTURE_SWIPE_THRESHOLD", "0.25"))
    GESTURE_SWIPE_DIRECTION_RATIO = float(os.environ.get("EDGE_GESTURE_SWIPE_DIRECTION_RATIO", "0.55"))
    GESTURE_PINCH_MAX_SWIPE_CONFLICT = float(os.environ.get("EDGE_GESTURE_PINCH_MAX_SWIPE_CONFLICT", "0.12"))
    GESTURE_PINCH_THRESHOLD = float(os.environ.get("EDGE_GESTURE_PINCH_THRESHOLD", "0.35"))
    GESTURE_MIN_PALM_WIDTH = float(os.environ.get("EDGE_GESTURE_MIN_PALM_WIDTH", "0.07"))
    GESTURE_PINCH_CLOSE_RATIO = float(os.environ.get("EDGE_GESTURE_PINCH_CLOSE_RATIO", "0.60"))
    GESTURE_PINCH_OPEN_RATIO = float(os.environ.get("EDGE_GESTURE_PINCH_OPEN_RATIO", "2.20"))
    GESTURE_FINGER_EXTENDED_RATIO = float(os.environ.get("EDGE_GESTURE_FINGER_EXTENDED_RATIO", "1.35"))
    GESTURE_FINGER_FOLDED_RATIO = float(os.environ.get("EDGE_GESTURE_FINGER_FOLDED_RATIO", "1.28"))
    GESTURE_OPEN_HAND_MIN_FINGERS = int(os.environ.get("EDGE_GESTURE_OPEN_HAND_MIN_FINGERS", "3"))
    GESTURE_PINCH_MIN_OPEN_FINGERS = int(os.environ.get("EDGE_GESTURE_PINCH_MIN_OPEN_FINGERS", "2"))
    GESTURE_DEBUG = os.environ.get("EDGE_GESTURE_DEBUG", "0") == "1"
    DEVICE_ID = os.environ.get("EDGE_DEVICE_ID", "raspberry_pi")
    EDGE_OPENID = os.environ.get("EDGE_OPENID", "local_user")
    EDGE_CURRENT_ETF_CODE = os.environ.get("EDGE_CURRENT_ETF_CODE", "")

    # OneNET MQTT 接入（与 XIAOZHI_* 小智语音链路完全独立）
    # 平台为 OneNET Studio（物模型 OneJSON 数据格式），设备接入走 studio-mqtts（TLS 8883）。
    EDGE_MQTT_ENABLED = os.environ.get("EDGE_MQTT_ENABLED", "0") == "1"
    EDGE_MQTT_HOST = os.environ.get("EDGE_MQTT_HOST", "studio-mqtts.heclouds.com")
    EDGE_MQTT_PORT = int(os.environ.get("EDGE_MQTT_PORT", "8883"))
    EDGE_MQTT_TLS = os.environ.get("EDGE_MQTT_TLS", "1") == "1"
    EDGE_MQTT_KEEPALIVE = int(os.environ.get("EDGE_MQTT_KEEPALIVE", "60"))
    EDGE_MQTT_PRODUCT_ID = os.environ.get("EDGE_MQTT_PRODUCT_ID", "")
    # 设备密钥（设备详情页的 base64 密钥），不是产品/用户 access_key
    EDGE_MQTT_ACCESS_KEY = os.environ.get("EDGE_MQTT_ACCESS_KEY", "")
    EDGE_MQTT_DEVICE_NAME = os.environ.get("EDGE_MQTT_DEVICE_NAME", DEVICE_ID)
    EDGE_MQTT_HEARTBEAT_INTERVAL = int(os.environ.get("EDGE_MQTT_HEARTBEAT_INTERVAL", "30"))
    EDGE_MQTT_RECONNECT_MIN_DELAY = int(os.environ.get("EDGE_MQTT_RECONNECT_MIN_DELAY", "2"))
    EDGE_MQTT_RECONNECT_MAX_DELAY = int(os.environ.get("EDGE_MQTT_RECONNECT_MAX_DELAY", "60"))
    EDGE_MQTT_TOKEN_VERSION = os.environ.get("EDGE_MQTT_TOKEN_VERSION", "2018-10-31")
    EDGE_MQTT_TOKEN_METHOD = os.environ.get("EDGE_MQTT_TOKEN_METHOD", "sha1")
    EDGE_MQTT_TOKEN_EXPIRES_SECONDS = int(os.environ.get("EDGE_MQTT_TOKEN_EXPIRES_SECONDS", str(7 * 86400)))
    EDGE_MQTT_TOKEN_RES_TEMPLATE = os.environ.get(
        "EDGE_MQTT_TOKEN_RES_TEMPLATE", "products/{product_id}/devices/{device_name}"
    )
    # 设备密钥为 base64；置 0 时按明文密钥处理（旧密钥兜底）
    EDGE_MQTT_TOKEN_KEY_BASE64 = os.environ.get("EDGE_MQTT_TOKEN_KEY_BASE64", "1")
    EDGE_MQTT_CLIENT_ID_TEMPLATE = os.environ.get("EDGE_MQTT_CLIENT_ID_TEMPLATE", "{device_name}")
    EDGE_MQTT_USERNAME_TEMPLATE = os.environ.get("EDGE_MQTT_USERNAME_TEMPLATE", "{product_id}")
    # 物模型属性标识符（需与控制台物模型一致）
    EDGE_MQTT_PROPERTY_STATUS = os.environ.get("EDGE_MQTT_PROPERTY_STATUS", "status")
    EDGE_MQTT_PROPERTY_CMD = os.environ.get("EDGE_MQTT_PROPERTY_CMD", "cmd")
    # Studio 物模型系统主题（设备侧）
    EDGE_MQTT_TOPIC_UP = os.environ.get(
        "EDGE_MQTT_TOPIC_UP", "$sys/{product_id}/{device_name}/thing/property/post"
    )
    EDGE_MQTT_TOPIC_DOWN = os.environ.get(
        "EDGE_MQTT_TOPIC_DOWN", "$sys/{product_id}/{device_name}/thing/property/set"
    )
    EDGE_MQTT_TOPIC_SET_REPLY = os.environ.get(
        "EDGE_MQTT_TOPIC_SET_REPLY", "$sys/{product_id}/{device_name}/thing/property/set_reply"
    )
    # 平台对属性上报的应答（非 200 时打印物模型缺属性等错误）
    EDGE_MQTT_TOPIC_POST_REPLY = os.environ.get(
        "EDGE_MQTT_TOPIC_POST_REPLY", "$sys/{product_id}/{device_name}/thing/property/post/reply"
    )

    # HTTP 主链路：后端 -> Pi 指令轮询 + Pi -> 后端心跳（不依赖 OneNET）
    COMMAND_POLL_ENABLED = os.environ.get("EDGE_COMMAND_POLL_ENABLED", "1") == "1"
    COMMAND_POLL_INTERVAL = float(os.environ.get("EDGE_COMMAND_POLL_INTERVAL", "2.5"))
    HTTP_HEARTBEAT_ENABLED = os.environ.get("EDGE_HTTP_HEARTBEAT_ENABLED", "1") == "1"
    HTTP_HEARTBEAT_INTERVAL = float(os.environ.get("EDGE_HTTP_HEARTBEAT_INTERVAL", "20"))

    LOG_FILE = os.environ.get("EDGE_LOG_FILE", "edge_terminal.log")
