import logging
import os
import sys
import threading

from edge_terminal.adapters.button_adapter import ButtonAdapter
from edge_terminal.clients.answer_audio_client import AnswerAudioClient
from edge_terminal.clients.backend_client import BackendClient
from edge_terminal.clients.local_asr_client import LocalAsrClient
from edge_terminal.clients.mqtt_client import EdgeMqttClient
from edge_terminal.clients.ollama_client import OllamaClient
from edge_terminal.clients.xiaozhi_client import XiaoZhiClient
from edge_terminal.config import EdgeTerminalConfig
from edge_terminal.gui.tk_chat_window import TkChatWindow
from edge_terminal.services.answer_audio_player import AnswerAudioPlayer
from edge_terminal.services.context_cache_service import ContextCacheService
from edge_terminal.services.edge_http_bridge import EdgeHttpBridgeService
from edge_terminal.services.edge_query_executor import EdgeQueryExecutor
from edge_terminal.services.gesture_service import GestureService
from edge_terminal.services.local_qa_service import LocalQAService
from edge_terminal.services.local_tts_service import LocalTTSService
from edge_terminal.services.message_router import MessageRouter


def http_poll_device_name(config=EdgeTerminalConfig):
    """HTTP 指令轮询/心跳键：始终用逻辑设备号（EDGE_DEVICE_ID）。

    不能沿用 EDGE_MQTT_DEVICE_NAME（OneNET 设备名，如 raspberrypi_5），否则启用
    设备侧 MQTT 后指令队列键会与后端 EDGE_DEFAULT_DEVICE_ID 错位。
    """
    return getattr(config, "DEVICE_ID", "") or "raspberry_pi"


def _safe_invoke(callback, gui, error_prefix):
    try:
        return callback()
    except Exception as exc:
        gui.set_status("请求失败")
        gui.add_message(f"{error_prefix}：{exc}", "error")
        return None


def setup_logging():
    log_file_path = os.path.abspath(EdgeTerminalConfig.LOG_FILE)
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
        handler.close()

    file_handler = logging.FileHandler(log_file_path, mode="w", encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(logging.INFO)
    stream_handler.setFormatter(formatter)

    root_logger.addHandler(file_handler)
    root_logger.addHandler(stream_handler)
    root_logger.propagate = False

    logging.info("日志初始化完成，输出文件: %s", log_file_path)
    return log_file_path


def build_app():
    os.environ["DISPLAY"] = EdgeTerminalConfig.DISPLAY
    os.environ["XAUTHORITY"] = EdgeTerminalConfig.XAUTHORITY

    setup_logging()

    gui = TkChatWindow(fullscreen=EdgeTerminalConfig.FULLSCREEN)
    backend_client = BackendClient(
        base_url=EdgeTerminalConfig.BACKEND_BASE_URL,
        edge_query_path=EdgeTerminalConfig.EDGE_QUERY_PATH,
        timeout=EdgeTerminalConfig.HTTP_TIMEOUT,
    )
    answer_audio_client = None
    answer_audio_player = None
    ollama_client = None
    local_qa_service = None
    local_tts_service = None
    context_cache_service = ContextCacheService(EdgeTerminalConfig.LOCAL_CONTEXT_CACHE_FILE)
    if EdgeTerminalConfig.USE_BACKEND_ANSWER_AUDIO:
        answer_audio_client = AnswerAudioClient(
            backend_client=backend_client,
            voice_keyword=EdgeTerminalConfig.ANSWER_AUDIO_VOICE_KEYWORD,
            voice_name=EdgeTerminalConfig.ANSWER_AUDIO_VOICE_NAME,
            voice_id=EdgeTerminalConfig.ANSWER_AUDIO_VOICE_ID,
        )
        output_device_index = (
            int(EdgeTerminalConfig.AUDIO_OUTPUT_DEVICE_INDEX)
            if EdgeTerminalConfig.AUDIO_OUTPUT_DEVICE_INDEX is not None
            else None
        )
        answer_audio_player = AnswerAudioPlayer(output_device_index=output_device_index)
    if EdgeTerminalConfig.QA_MODE in ("local", "auto"):
        ollama_client = OllamaClient(
            base_url=EdgeTerminalConfig.OLLAMA_BASE_URL,
            model=EdgeTerminalConfig.OLLAMA_MODEL,
            timeout=EdgeTerminalConfig.OLLAMA_TIMEOUT,
        )
        local_qa_service = LocalQAService(ollama_client=ollama_client)
    if EdgeTerminalConfig.LOCAL_TTS_ENABLED and EdgeTerminalConfig.LOCAL_TTS_FALLBACK:
        local_tts_service = LocalTTSService(
            engine=EdgeTerminalConfig.LOCAL_TTS_ENGINE,
            voice=EdgeTerminalConfig.LOCAL_TTS_VOICE,
            rate=EdgeTerminalConfig.LOCAL_TTS_RATE,
        )
    executor = EdgeQueryExecutor(
        backend_client=backend_client,
        gui=gui,
        openid=EdgeTerminalConfig.EDGE_OPENID,
        answer_audio_client=answer_audio_client,
        answer_audio_player=answer_audio_player,
        qa_mode=EdgeTerminalConfig.QA_MODE,
        local_qa_service=local_qa_service,
        local_tts_service=local_tts_service,
        context_cache_service=context_cache_service,
    )
    router = MessageRouter(
        executor=executor,
        gui=gui,
        current_etf_code=EdgeTerminalConfig.EDGE_CURRENT_ETF_CODE or None,
    )

    voice_entry, voice_mode = build_voice_entry(gui=gui, router=router)
    executor.voice_bridge = voice_entry

    button_adapter = ButtonAdapter(
        pin=EdgeTerminalConfig.GPIO_BUTTON_PIN,
        on_press=lambda: _safe_invoke(voice_entry.start_listening, gui, "开始录音失败"),
        on_release=lambda: _safe_invoke(voice_entry.stop_listening, gui, "本地问答执行失败"),
    )

    def handle_mqtt_command(payload):
        """云端下行指令分发（v1 最小命令集）。返回值写入 command_ack。"""
        command_name = payload.get("command") or payload.get("type")
        command_payload = payload.get("payload") or {}
        if command_name == "show_message":
            text = command_payload.get("text") or "收到云端指令"
            gui.add_message(f"云端指令：{text}", "system")
            return "消息已显示"
        if command_name == "device_status_request":
            edge_mqtt.publish_heartbeat()
            edge_http_bridge.send_heartbeat_once()
            return "状态已上报"
        if command_name == "refresh_quote":
            def _run_refresh():
                executor.execute(
                    "查询当前ETF行情",
                    current_etf_code=EdgeTerminalConfig.EDGE_CURRENT_ETF_CODE or None,
                )

            threading.Thread(target=_run_refresh, name="mqtt-refresh-quote", daemon=True).start()
            return "已触发行情查询"
        return f"未知指令：{command_name}"

    edge_mqtt = EdgeMqttClient(
        config=EdgeTerminalConfig,
        on_status=lambda text: gui.add_message(text, "system"),
        on_error=lambda text: gui.add_message(text, "error"),
        on_command=handle_mqtt_command,
    )

    # HTTP 主链路：后端指令轮询 + 心跳（MQTT 未启用/断开时仍可用）
    edge_http_bridge = EdgeHttpBridgeService(
        backend_client=backend_client,
        config=EdgeTerminalConfig,
        device_name=http_poll_device_name(),
        build_heartbeat_message=edge_mqtt.build_heartbeat_message,
        on_command=handle_mqtt_command,
    )

    gesture_service = GestureService(
        backend_client=backend_client,
        config=EdgeTerminalConfig,
        on_status=lambda text: gui.add_message(text, "system"),
        on_error=lambda text: gui.add_message(text, "error"),
        on_mqtt_mirror=lambda action, payload, http_ok: edge_mqtt.publish_gesture(
            action, payload, http_ok=http_ok
        ),
    )

    def on_space_press(_event):
        _safe_invoke(voice_entry.start_listening, gui, "开始录音失败")

    def on_space_release(_event):
        _safe_invoke(voice_entry.stop_listening, gui, "本地问答执行失败")

    gui.root.bind("<KeyPress-space>", on_space_press)
    gui.root.bind("<KeyRelease-space>", on_space_release)

    return (
        gui,
        voice_entry,
        voice_mode,
        button_adapter,
        gesture_service,
        edge_mqtt,
        edge_http_bridge,
        answer_audio_player,
        ollama_client,
        context_cache_service,
    )


def build_voice_entry(gui, router):
    common_kwargs = {
        "config": EdgeTerminalConfig,
        "on_text": router.route_message,
        "on_status": lambda text: gui.add_message(text, "system"),
        "on_error": lambda text: gui.add_message(text, "error"),
    }

    if EdgeTerminalConfig.VOICE_INPUT_MODE == "xiaozhi":
        return XiaoZhiClient(**common_kwargs), "xiaozhi"

    return LocalAsrClient(**common_kwargs), "local_asr"


def run():
    (
        gui,
        voice_entry,
        voice_mode,
        button_adapter,
        gesture_service,
        edge_mqtt,
        edge_http_bridge,
        answer_audio_player,
        ollama_client,
        context_cache_service,
    ) = build_app()

    gui.add_message("ETF 智能终端启动中", "system")
    gui.add_message(f"本地上下文缓存文件：{context_cache_service.cache_file}", "system")
    if ollama_client:
        try:
            ollama_client.preflight_check(timeout=min(10, EdgeTerminalConfig.OLLAMA_TIMEOUT))
            gui.add_message(
                f"本地 Ollama 连接成功，模型已就绪：{EdgeTerminalConfig.OLLAMA_MODEL}",
                "system",
            )
        except Exception as exc:
            gui.add_message(f"本地 Ollama 预检失败：{exc}", "error")
    if EdgeTerminalConfig.LOCAL_TTS_ENABLED and not EdgeTerminalConfig.LOCAL_TTS_FALLBACK:
        gui.add_message("论文对齐模式已启用：本地保底默认优先走后端中文音频，不再默认使用本地TTS", "system")
    if EdgeTerminalConfig.ANSWER_AUDIO_VOICE_NAME or EdgeTerminalConfig.ANSWER_AUDIO_VOICE_ID:
        gui.add_message(
            f"后端中文音频已指定 voice：name={EdgeTerminalConfig.ANSWER_AUDIO_VOICE_NAME or '-'}，id={EdgeTerminalConfig.ANSWER_AUDIO_VOICE_ID or '-'}",
            "system",
        )

    button_started = button_adapter.start()
    if button_started:
        gui.add_message("GPIO 按钮监听已启用", "system")
    else:
        gui.add_message("GPIO 按钮未启用，可使用空格键模拟按住说话", "error")

    if voice_entry.start():
        gui.set_status("待命")
        if voice_mode == "xiaozhi":
            gui.add_message("小智语音链路初始化成功", "system")
        else:
            gui.add_message("本地语音入口初始化成功", "system")
    else:
        gui.set_status("请求失败")
        last_user_message = getattr(voice_entry, "last_init_error_user_message", "")
        if last_user_message:
            gui.add_message(last_user_message, "error")
        else:
            if voice_mode == "xiaozhi":
                gui.add_message("小智语音链路初始化失败，请检查网络、依赖和配置", "error")
            else:
                gui.add_message("本地语音入口初始化失败，请检查模型、依赖和音频设备", "error")

    gesture_started = gesture_service.start()
    if gesture_started:
        gui.add_message("手势服务已启用", "system")
    elif EdgeTerminalConfig.GESTURE_ENABLED:
        gui.add_message("手势服务启动失败，请检查模型、依赖和摄像头", "error")
    else:
        gui.add_message("手势服务未启用，如需联调请设置 EDGE_GESTURE_ENABLED=1", "system")

    # 启动结果同时写 GUI 与日志文件：add_message 只进 UI 队列，不落日志
    if edge_mqtt.start():
        gui.add_message("MQTT 云接入已启动（连接建立后开始心跳/接收指令）", "system")
        logging.info("MQTT 云接入已启动（连接建立后开始心跳/接收指令）")
    elif EdgeTerminalConfig.EDGE_MQTT_ENABLED:
        gui.add_message("MQTT 云接入启动失败，HTTP 链路不受影响", "error")
        logging.warning("MQTT 云接入启动失败，HTTP 链路不受影响")
    else:
        gui.add_message("MQTT 云接入未启用，HTTP 链路不受影响", "system")
        logging.info("MQTT 云接入未启用，HTTP 链路不受影响")

    if edge_http_bridge.start():
        gui.add_message("HTTP 云端链路已启动（指令轮询 + 心跳）", "system")
        logging.info("HTTP 云端链路已启动（指令轮询 + 心跳）")
    else:
        gui.add_message("HTTP 指令轮询/心跳未启用", "system")
        logging.info("HTTP 指令轮询/心跳未启用")

    try:
        gui.run()
    finally:
        gesture_service.stop()
        edge_http_bridge.stop()
        edge_mqtt.stop()
        voice_entry.shutdown()
        if answer_audio_player:
            answer_audio_player.shutdown()


if __name__ == "__main__":
    run()
