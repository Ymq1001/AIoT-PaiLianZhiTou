import json
import os
import threading
from uuid import uuid4

from edge_terminal.contracts.voice_entry import VoiceEntry
from edge_terminal.services.voice_message_adapter import build_recognized_message

try:
    import pyaudio
except ImportError:  # pragma: no cover - dependency varies by platform
    pyaudio = None

try:
    from vosk import KaldiRecognizer, Model
except ImportError:  # pragma: no cover - dependency varies by platform
    KaldiRecognizer = None
    Model = None


class LocalAsrClient(VoiceEntry):
    def __init__(self, config, on_text=None, on_status=None, on_error=None):
        super().__init__()
        self.config = config
        self.on_text = on_text
        self.on_status = on_status
        self.on_error = on_error

        self.audio_engine = None
        self.model = None
        self.stream = None
        self.recording_thread = None
        self.stop_recording = threading.Event()
        self.recording_lock = threading.Lock()
        self.recorded_chunks = []
        self.listening = False
        self.current_session_id = None

    def start(self):
        if pyaudio is None:
            self._set_init_error("未安装 pyaudio，无法启用本地语音入口")
            self._emit_error("本地语音入口启动失败：未安装 pyaudio")
            return False
        if Model is None or KaldiRecognizer is None:
            self._set_init_error("未安装 vosk，无法启用本地语音识别")
            self._emit_error("本地语音入口启动失败：未安装 vosk")
            return False
        if not os.path.isdir(self.config.ASR_MODEL_PATH):
            self._set_init_error(
                f"未找到本地 ASR 模型目录：{self.config.ASR_MODEL_PATH}",
                "未找到本地语音模型，请检查 EDGE_ASR_MODEL_PATH",
            )
            self._emit_error(f"本地语音入口启动失败：模型目录不存在 {self.config.ASR_MODEL_PATH}")
            return False
        # 目录存在不代表模型完整：残缺的 vosk 模型会让 Model() 抛晦涩的
        # "Failed to create a model"，这里先按 Kaldi 模型的核心文件预检。
        if not os.path.isfile(os.path.join(self.config.ASR_MODEL_PATH, "am", "final.mdl")):
            self._set_init_error(
                f"本地 ASR 模型不完整（缺 am/final.mdl）：{self.config.ASR_MODEL_PATH}",
                "本地语音模型不完整，请重新下载完整 vosk 模型并检查 EDGE_ASR_MODEL_PATH",
            )
            self._emit_error(
                f"本地语音入口启动失败：模型不完整（缺 am/final.mdl） {self.config.ASR_MODEL_PATH}"
            )
            return False

        try:
            self.model = Model(self.config.ASR_MODEL_PATH)
            self.audio_engine = pyaudio.PyAudio()
            self.last_init_error_user_message = ""
            self._emit_status("本地语音入口已就绪")
            return True
        except Exception as exc:  # pragma: no cover - runtime dependency
            self._set_init_error(
                f"本地语音入口初始化失败（{self.config.ASR_MODEL_PATH}）：{exc}",
                "本地语音入口初始化失败，请检查模型和音频设备",
            )
            self._emit_error(f"本地语音入口初始化失败（{self.config.ASR_MODEL_PATH}）：{exc}")
            return False

    def shutdown(self):
        self.stop_listening()
        if self.audio_engine is not None:
            self.audio_engine.terminate()
            self.audio_engine = None

    def start_listening(self):
        with self.recording_lock:
            if self.listening:
                return False
            if self.audio_engine is None or self.model is None:
                self._emit_error("本地语音入口未初始化，无法开始录音")
                return False

            self.recorded_chunks = []
            self.stop_recording.clear()
            self.current_session_id = str(uuid4())

            try:
                self.stream = self.audio_engine.open(
                    format=pyaudio.paInt16,
                    channels=self.config.ASR_CHANNELS,
                    rate=self.config.ASR_SAMPLE_RATE,
                    input=True,
                    frames_per_buffer=self.config.ASR_FRAMES_PER_BUFFER,
                    input_device_index=self._resolve_input_device_index(),
                )
            except Exception as exc:  # pragma: no cover - audio device dependent
                self.stream = None
                self._emit_error(f"打开麦克风失败：{exc}")
                return False

            self.listening = True
            self.recording_thread = threading.Thread(target=self._record_worker, daemon=True)
            self.recording_thread.start()
            self._emit_status("开始录音")
            return True

    def stop_listening(self):
        with self.recording_lock:
            if not self.listening:
                return False
            self.listening = False
            self.stop_recording.set()

        if self.recording_thread:
            self.recording_thread.join(timeout=2)
            self.recording_thread = None

        self._close_stream()

        if not self.recorded_chunks:
            self._emit_error("未采集到有效音频，请检查麦克风或重新尝试")
            return False

        self._emit_status("识别中")
        return self._recognize_recording()

    def try_speak_answer(self, answer):
        return False

    def _record_worker(self):
        try:
            while not self.stop_recording.is_set() and self.stream is not None:
                chunk = self.stream.read(self.config.ASR_FRAMES_PER_BUFFER, exception_on_overflow=False)
                if chunk:
                    self.recorded_chunks.append(chunk)
        except Exception as exc:  # pragma: no cover - audio device dependent
            self._emit_error(f"录音过程中断：{exc}")
        finally:
            self._close_stream()

    def _recognize_recording(self):
        recognizer = KaldiRecognizer(self.model, self.config.ASR_SAMPLE_RATE)
        for chunk in self.recorded_chunks:
            recognizer.AcceptWaveform(chunk)

        try:
            result = json.loads(recognizer.FinalResult() or "{}")
        except Exception:  # pragma: no cover - defensive
            result = {}

        text = (result.get("text") or "").strip()
        if len(text) < self.config.ASR_MIN_TEXT_LENGTH:
            self._emit_error("本地语音未识别到有效文本，请再试一次")
            return False

        self._emit_status("识别完成")
        if self.on_text:
            self.on_text(
                build_recognized_message(text=text, source="local_asr"),
                session_id=self.current_session_id,
            )
        return True

    def _close_stream(self):
        if self.stream is not None:
            try:
                self.stream.stop_stream()
            except Exception:
                pass
            try:
                self.stream.close()
            except Exception:
                pass
            self.stream = None

    def _resolve_input_device_index(self):
        value = self.config.ASR_INPUT_DEVICE_INDEX
        if value in (None, ""):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _set_init_error(self, detail, user_message=None):
        self.last_init_error_user_message = user_message or detail

    def _emit_status(self, text):
        if self.on_status:
            self.on_status(text)

    def _emit_error(self, text):
        if self.on_error:
            self.on_error(text)
