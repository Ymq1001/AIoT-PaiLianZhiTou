from edge_terminal.contracts.events import RecognizedTextEvent


class MessageRouter:
    def __init__(self, executor, gui, current_etf_code=None):
        self.executor = executor
        self.gui = gui
        self.current_etf_code = current_etf_code

    def route_message(self, message, session_id=None):
        if not isinstance(message, dict):
            return None

        message_type = message.get("type")
        text = (message.get("text") or "").strip()
        state = message.get("state")
        role = (message.get("role") or "").lower()
        source = (message.get("source") or "voice_input").strip()

        if not self._is_recognized_text_message(message_type, role, state, text):
            return None

        return self.route_recognized_text(
            text=text,
            session_id=session_id,
            source=source,
            raw_message=message,
        )

    def route_recognized_text(self, text, session_id=None, source="voice_input", raw_message=None):
        normalized_text = (text or "").strip()
        if not normalized_text:
            return None

        event = RecognizedTextEvent(
            event_type="recognized_text",
            text=normalized_text,
            session_id=session_id,
            source=source,
            raw_message=raw_message,
        )
        self.gui.set_status("识别完成")
        try:
            return self.executor.execute(
                event.text,
                session_id=event.session_id,
                current_etf_code=self.current_etf_code,
            )
        except Exception as exc:
            self.gui.set_status("请求失败")
            self.gui.add_message(f"你：{event.text}", "user")
            self.gui.add_message(f"语音问答执行失败：{exc}", "error")
            return None

    @staticmethod
    def _is_recognized_text_message(message_type, role, state, text):
        if not text:
            return False

        if message_type in ("tts", "goodbye", "hello", "heartbeat"):
            return False

        if role in ("assistant", "system", "bot", "ai"):
            return False

        if state in ("speaking", "replying", "synthesizing"):
            return False

        if message_type in ("stt", "asr", "transcript", "listen"):
            return True

        if role == "user":
            return True

        if state in ("recognized", "stop"):
            return True

        return False
