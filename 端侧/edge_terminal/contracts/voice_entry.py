class VoiceEntry:
    """Minimal interface for interchangeable voice input backends."""

    def __init__(self):
        self.last_init_error_user_message = ""

    def start(self):
        raise NotImplementedError()

    def shutdown(self):
        raise NotImplementedError()

    def start_listening(self):
        raise NotImplementedError()

    def stop_listening(self):
        raise NotImplementedError()

    def try_speak_answer(self, answer):
        return False
