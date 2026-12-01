import io
import logging
import threading
import wave

try:
    import pyaudio
except ImportError:  # pragma: no cover - optional on non-Pi environment
    pyaudio = None


class AnswerAudioPlayer:
    def __init__(self, output_device_index=None):
        self.output_device_index = output_device_index
        self._audio_engine = None
        self._play_thread = None
        self._lock = threading.Lock()

    def play_wav_bytes(self, audio_bytes):
        if not audio_bytes:
            return False
        if pyaudio is None:
            raise RuntimeError("未安装 pyaudio，无法播放中文音频")

        with self._lock:
            current_thread = self._play_thread
            if current_thread and current_thread.is_alive():
                logging.info("中文音频播放：上一段音频仍在播放，跳过本次播报")
                return False
            self._play_thread = threading.Thread(
                target=self._play_worker,
                args=(audio_bytes,),
                daemon=True,
            )
            self._play_thread.start()
        return True

    def _ensure_engine(self):
        if self._audio_engine is None:
            self._audio_engine = pyaudio.PyAudio()
        return self._audio_engine

    def _play_worker(self, audio_bytes):
        stream = None
        try:
            engine = self._ensure_engine()
            with wave.open(io.BytesIO(audio_bytes), "rb") as wav_file:
                stream = engine.open(
                    format=engine.get_format_from_width(wav_file.getsampwidth()),
                    channels=wav_file.getnchannels(),
                    rate=wav_file.getframerate(),
                    output=True,
                    output_device_index=self.output_device_index,
                )
                chunk_size = 4096
                chunk = wav_file.readframes(chunk_size)
                while chunk:
                    stream.write(chunk)
                    chunk = wav_file.readframes(chunk_size)
        except Exception as exc:  # pragma: no cover - hardware dependent
            logging.exception("中文音频播放失败: %s", exc)
        finally:
            if stream is not None:
                stream.stop_stream()
                stream.close()

    def shutdown(self):
        with self._lock:
            current_thread = self._play_thread
            self._play_thread = None
        if current_thread and current_thread.is_alive():
            current_thread.join(timeout=1)
        if self._audio_engine is not None:
            self._audio_engine.terminate()
            self._audio_engine = None
