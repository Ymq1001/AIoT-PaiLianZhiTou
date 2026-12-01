class AnswerAudioClient:
    def __init__(self, backend_client, voice_keyword=None, voice_name=None, voice_id=None):
        self.backend_client = backend_client
        self.voice_keyword = voice_keyword
        self.voice_name = voice_name
        self.voice_id = voice_id

    def fetch_answer_audio(self, answer):
        return self.backend_client.post_answer_audio(
            answer=answer,
            voice_keyword=self.voice_keyword,
            voice_name=self.voice_name,
            voice_id=self.voice_id,
        )
