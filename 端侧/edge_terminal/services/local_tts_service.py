import os
import shutil
import subprocess
import tempfile


class LocalTTSService:
    def __init__(self, engine="auto", voice="zh", rate=165):
        self.engine = (engine or "auto").lower()
        self.voice = voice or "zh"
        self.rate = int(rate)

    def speak(self, text, audio_player=None):
        normalized_text = self._normalize_text(text)
        if not normalized_text:
            return False

        engine = self._resolve_engine()
        if engine == "espeak-ng":
            return self._speak_with_espeak_ng(normalized_text, audio_player)
        if engine == "espeak":
            return self._speak_with_espeak(normalized_text, audio_player)
        if engine == "say":
            return self._speak_with_say(normalized_text)
        raise RuntimeError("未找到可用本地TTS引擎，请安装 espeak-ng 或配置 EDGE_LOCAL_TTS_ENGINE")

    def _resolve_engine(self):
        if self.engine != "auto":
            return self.engine
        for candidate in ("espeak-ng", "espeak", "say"):
            if shutil.which(candidate):
                return candidate
        return None

    def _speak_with_espeak_ng(self, text, audio_player):
        command = [
            "espeak-ng",
            "--stdout",
            "-v",
            self.voice,
            "-s",
            str(self.rate),
            text,
        ]
        result = subprocess.run(command, capture_output=True, check=True)
        audio_bytes = result.stdout
        if not audio_bytes:
            raise RuntimeError("espeak-ng 未生成音频数据")
        if audio_player:
            played = audio_player.play_wav_bytes(audio_bytes)
            return bool(played)
        return self._play_with_aplay(audio_bytes)

    def _speak_with_espeak(self, text, audio_player):
        command = [
            "espeak",
            "--stdout",
            "-v",
            self.voice,
            "-s",
            str(self.rate),
            text,
        ]
        result = subprocess.run(command, capture_output=True, check=True)
        audio_bytes = result.stdout
        if not audio_bytes:
            raise RuntimeError("espeak 未生成音频数据")
        if audio_player:
            played = audio_player.play_wav_bytes(audio_bytes)
            return bool(played)
        return self._play_with_aplay(audio_bytes)

    def _speak_with_say(self, text):
        subprocess.run(["say", text], check=True)
        return True

    @staticmethod
    def _play_with_aplay(audio_bytes):
        if not shutil.which("aplay"):
            raise RuntimeError("未找到 aplay，且未提供可用音频播放器")
        with tempfile.NamedTemporaryFile(prefix="edge_local_tts_", suffix=".wav", delete=False) as temp_file:
            temp_file.write(audio_bytes)
            temp_path = temp_file.name
        try:
            subprocess.run(["aplay", temp_path], check=True)
            return True
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    @staticmethod
    def _normalize_text(text):
        content = (text or "").strip()
        if not content:
            return ""
        content = content.replace("ETF", "ETF").replace("AI", "AI")
        return " ".join(content.split())
