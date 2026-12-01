import unittest
from unittest.mock import Mock

from edge_terminal.services.edge_query_executor import EdgeQueryExecutor
from edge_terminal.services.local_qa_service import LocalQAService


class DummyGUI:
    def __init__(self):
        self.messages = []
        self.statuses = []

    def add_message(self, text, tag="system"):
        self.messages.append((text, tag))

    def set_status(self, status):
        self.statuses.append(status)

    def show_question_answer(self, question, answer, risk_level):
        del question, answer, risk_level


class LocalAlignmentTest(unittest.TestCase):
    def test_local_qa_answers_management_fee_from_cache(self):
        ollama_client = Mock()
        service = LocalQAService(ollama_client=ollama_client)
        cached_payload = {
            "updated_at": "2026-08-22T12:00:00Z",
            "context_snapshot": {
                "etf": {"etf_code": "510300", "etf_name": "沪深300ETF华泰柏瑞"},
                "detail_snapshot": {
                    "etf_code": "510300",
                    "etf_name": "沪深300ETF华泰柏瑞",
                    "management_fee": "0.5",
                },
                "realtime_quote": {},
            },
        }

        answer = service.answer("这支ETF的管理费是多少", cached_payload)

        self.assertIn("管理费为0.5%", answer)
        ollama_client.generate.assert_not_called()

    def test_local_mode_prefers_backend_audio(self):
        gui = DummyGUI()
        backend_audio_client = Mock()
        backend_audio_client.fetch_answer_audio.return_value = b"wav-bytes"
        audio_player = Mock()
        audio_player.play_wav_bytes.return_value = True
        local_tts_service = Mock()
        executor = EdgeQueryExecutor(
            backend_client=Mock(),
            gui=gui,
            qa_mode="local",
            answer_audio_client=backend_audio_client,
            answer_audio_player=audio_player,
            local_tts_service=local_tts_service,
        )

        executor._maybe_play_answer_audio("管理费为0.5%。", mode="local")

        backend_audio_client.fetch_answer_audio.assert_called_once()
        audio_player.play_wav_bytes.assert_called_once()
        local_tts_service.speak.assert_not_called()

    def test_notify_weak_cache_shows_warning(self):
        gui = DummyGUI()
        context_cache_service = Mock()
        context_cache_service.describe_payload.return_value = {
            "is_weak": True,
            "weak_reasons": ["缺少详情页字段", "缺少页面同步来源"],
        }
        executor = EdgeQueryExecutor(
            backend_client=Mock(),
            gui=gui,
            qa_mode="local",
            context_cache_service=context_cache_service,
        )

        executor._notify_weak_cache({"context_snapshot": {}})

        self.assertTrue(any("上下文偏弱" in text for text, _ in gui.messages))


if __name__ == "__main__":
    unittest.main()
