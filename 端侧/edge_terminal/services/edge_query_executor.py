from edge_terminal.clients.ollama_client import OllamaClientError
from edge_terminal.contracts.events import EdgeQueryResultEvent


class EdgeQueryExecutor:
    def __init__(
        self,
        backend_client,
        gui,
        openid="local_user",
        voice_bridge=None,
        answer_audio_client=None,
        answer_audio_player=None,
        qa_mode="auto",
        local_qa_service=None,
        local_tts_service=None,
        context_cache_service=None,
    ):
        self.backend_client = backend_client
        self.gui = gui
        self.openid = openid
        self.voice_bridge = voice_bridge
        self.answer_audio_client = answer_audio_client
        self.answer_audio_player = answer_audio_player
        self.qa_mode = qa_mode
        self.local_qa_service = local_qa_service
        self.local_tts_service = local_tts_service
        self.context_cache_service = context_cache_service

    def execute(self, question, session_id=None, current_etf_code=None, mode=None):
        resolved_mode = (mode or self.qa_mode or "auto").lower()
        try:
            if resolved_mode == "local":
                result = self._execute_local(question, session_id=session_id, current_etf_code=current_etf_code)
            elif resolved_mode == "auto":
                result = self._execute_auto(question, session_id=session_id, current_etf_code=current_etf_code)
            else:
                result = self._execute_cloud(
                    question,
                    session_id=session_id,
                    current_etf_code=current_etf_code,
                    mode="cloud",
                )
        except Exception as exc:
            result = self._report_failure(
                question,
                exc,
                requested_mode=resolved_mode,
                session_id=session_id,
            )
            return result

        event = self._build_event(question, result, session_id, resolved_mode)
        self.gui.set_status("回答完成")
        self.gui.show_question_answer(event.question, event.answer, event.risk_level)
        self._maybe_play_answer_audio(event.answer, event.mode)
        return result

    def _execute_cloud(self, question, session_id=None, current_etf_code=None, mode="cloud"):
        self.gui.set_status("请求云端中")
        result = self.backend_client.post_edge_query(
            query=question,
            session_id=session_id,
            openid=self.openid,
            current_etf_code=current_etf_code,
            mode=mode,
        )
        self._cache_context(question, result, current_etf_code)
        return result

    def _execute_auto(self, question, session_id=None, current_etf_code=None):
        try:
            result = self._execute_cloud(
                question,
                session_id=session_id,
                current_etf_code=current_etf_code,
                mode="cloud",
            )
        except Exception as exc:
            self.gui.add_message(f"云端问答失败，已切换本地Ollama保底回答：{exc}", "error")
            try:
                return self._execute_local(question, session_id=session_id, current_etf_code=current_etf_code)
            except Exception as local_exc:
                raise RuntimeError(
                    f"云端问答失败后，本地Ollama也不可用：{self._build_error_message(local_exc, requested_mode='local')}"
                ) from local_exc

        if result.get("mode") == "fallback" and self.local_qa_service:
            self.gui.add_message("DeepSeek 不可用，已切换本地Ollama保底回答", "system")
            cached_payload = self._cache_context(question, result, current_etf_code)
            try:
                return self._build_local_result(question, cached_payload, fallback_result=result)
            except Exception as exc:
                raise RuntimeError(
                    f"DeepSeek 已回退到本地Ollama，但本地回答失败：{self._build_error_message(exc, requested_mode='local')}"
                ) from exc
        return result

    def _execute_local(self, question, session_id=None, current_etf_code=None):
        self.gui.set_status("本地保底问答中")
        cached_payload = self._load_cached_context()
        if not self.local_qa_service:
            raise RuntimeError("本地Ollama问答未启用")
        self._notify_weak_cache(cached_payload)
        return self._build_local_result(question, cached_payload, session_id=session_id, current_etf_code=current_etf_code)

    def _build_local_result(self, question, cached_payload, session_id=None, current_etf_code=None, fallback_result=None):
        answer = self.local_qa_service.answer(question, cached_payload)
        snapshot = (cached_payload or {}).get("context_snapshot") or {}
        etf = snapshot.get("etf") or {}
        risk_level = snapshot.get("risk_level") or (fallback_result or {}).get("risk_level") or "中风险"
        risk_color = snapshot.get("risk_color") or (fallback_result or {}).get("risk_color") or "yellow"
        return {
            "intent": (fallback_result or {}).get("intent", "etf_query"),
            "answer": answer,
            "risk_level": risk_level,
            "risk_color": risk_color,
            "etf": etf,
            "evidence": (fallback_result or {}).get("evidence", []),
            "education_articles": snapshot.get("education_articles") or (fallback_result or {}).get("education_articles", []),
            "mode": "local",
            "context_snapshot": snapshot,
            "display_payload": {
                "title": "ETF智能终端",
                "session_id": session_id,
                "source": "raspberry_pi_local",
                "openid": self.openid,
                "question": question,
                "answer": answer,
                "risk_level": risk_level,
                "current_etf_code": current_etf_code or etf.get("etf_code"),
            },
        }

    def _report_failure(self, question, exc, requested_mode, session_id=None):
        error_message = self._build_error_message(exc, requested_mode=requested_mode)
        self.gui.set_status("请求失败")
        self.gui.add_message(f"你：{question}", "user")
        self.gui.add_message(error_message, "error")
        return {
            "intent": "etf_query_error",
            "answer": "",
            "risk_level": "--",
            "risk_color": "red",
            "etf": {},
            "evidence": [],
            "education_articles": [],
            "mode": requested_mode,
            "context_snapshot": {},
            "display_payload": {
                "title": "ETF智能终端",
                "session_id": session_id,
                "source": "raspberry_pi_local",
                "openid": self.openid,
                "question": question,
                "answer": "",
                "risk_level": "--",
            },
        }

    @staticmethod
    def _build_error_message(exc, requested_mode="local"):
        if isinstance(exc, OllamaClientError):
            return str(exc)
        message = str(exc).strip()
        if requested_mode == "cloud":
            return f"云端问答失败：{message}" if message else "云端问答失败，请检查后端服务和网络连接。"
        if "404" in message and "/api/generate" in message:
            return (
                "本地 Ollama 接口异常：`/api/generate` 返回 404。"
                "请优先检查树莓派上的 Ollama 安装是否正常，而不是只改模型名。"
            )
        if "云端问答失败后，本地Ollama也不可用" in message or "DeepSeek 已回退到本地Ollama" in message:
            return message
        if message:
            return f"本地 Ollama 问答失败：{message}"
        return "本地 Ollama 问答失败，请检查树莓派上的 Ollama 服务、模型和缓存。"

    def _build_event(self, question, result, session_id, requested_mode):
        event = EdgeQueryResultEvent(
            event_type="edge_query_result",
            question=question,
            answer=result.get("answer", ""),
            risk_level=result.get("risk_level", "--"),
            risk_color=result.get("risk_color", "yellow"),
            mode=result.get("mode", requested_mode),
            session_id=session_id,
        )
        return event

    def _maybe_play_answer_audio(self, answer, mode):
        if mode == "local":
            played = False
            if self.answer_audio_client and self.answer_audio_player:
                played = self._play_backend_answer_audio(
                    answer,
                    fallback_message="后端中文音频当前不可用，本次本地保底回答先仅显示文字。",
                )
            if not played:
                played = self._play_local_answer_audio(answer)
            if not played:
                self.gui.add_message("当前为本地保底问答，已仅显示文字回答", "system")
            return

        if self.answer_audio_client and self.answer_audio_player:
            self._play_backend_answer_audio(answer)
            return

        if mode != "local" and self.voice_bridge:
            self.voice_bridge.try_speak_answer(answer)

    def _play_local_answer_audio(self, answer):
        if not self.local_tts_service:
            self.gui.add_message("未启用本地TTS回退，当前本地回答仅显示文字", "system")
            return False
        try:
            return bool(self.local_tts_service.speak(answer, audio_player=self.answer_audio_player))
        except Exception as exc:
            self.gui.add_message(f"本地离线播报失败：{exc}", "error")
            return False

    def _play_backend_answer_audio(self, answer, fallback_message=None):
        try:
            audio_bytes = self.answer_audio_client.fetch_answer_audio(answer)
            played = self.answer_audio_player.play_wav_bytes(audio_bytes)
            if not played:
                self.gui.add_message("中文音频播放繁忙，已跳过本次播报", "system")
            return played
        except Exception as exc:
            message = str(exc)
            if fallback_message:
                self.gui.add_message(fallback_message, "system")
                return False
            if "中文语音包" in message:
                self.gui.add_message(f"后端中文音频生成失败：{message}", "error")
            elif "PowerShell" in message:
                self.gui.add_message(f"后端中文音频脚本失败：{message}", "error")
            else:
                self.gui.add_message(f"中文音频播报失败：{message}", "error")
            return False

    def _cache_context(self, question, result, current_etf_code):
        if not self.context_cache_service or not result.get("context_snapshot"):
            return None
        cached_payload = self.context_cache_service.save(question, result, current_etf_code=current_etf_code)
        cache_meta = self.context_cache_service.describe_payload(cached_payload)
        self.gui.add_message(f"已更新本地ETF上下文缓存：{cache_meta['cache_file']}", "system")
        if cache_meta["is_weak"]:
            self.gui.add_message(
                "当前缓存已写入，但未绑定完整详情页上下文。请先打开小程序ETF详情页，并确保 EDGE_OPENID 与小程序 openid 一致。",
                "error",
            )
        return cached_payload

    def _load_cached_context(self):
        if not self.context_cache_service:
            return None
        cached_payload = self.context_cache_service.load()
        if cached_payload:
            return cached_payload
        return {
            "updated_at": None,
            "cache_status": "missing",
            "risk_level": "中风险",
            "risk_color": "yellow",
            "context_snapshot": {
                "etf": {"etf_code": None, "etf_name": "当前ETF"},
                "detail_snapshot": {},
                "realtime_quote": {},
                "education_summary": "",
                "risk_level": "中风险",
                "risk_color": "yellow",
            },
        }

    def _notify_weak_cache(self, cached_payload):
        if not self.context_cache_service:
            return
        cache_meta = self.context_cache_service.describe_payload(cached_payload)
        if cache_meta["is_weak"]:
            reasons = "、".join(cache_meta["weak_reasons"])
            self.gui.add_message(
                f"已找到本地缓存，但上下文偏弱（{reasons}）。请先在小程序打开ETF详情页，并确认 EDGE_OPENID 一致。",
                "error",
            )
