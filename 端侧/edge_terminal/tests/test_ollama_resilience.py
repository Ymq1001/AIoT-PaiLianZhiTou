import unittest
from unittest.mock import Mock, patch

from edge_terminal.clients.ollama_client import OllamaClient, OllamaClientError
from edge_terminal.services.edge_query_executor import EdgeQueryExecutor


class DummyGUI:
    def __init__(self):
        self.statuses = []
        self.messages = []
        self.qa_events = []

    def set_status(self, status):
        self.statuses.append(status)

    def add_message(self, text, tag="system"):
        self.messages.append((text, tag))

    def show_question_answer(self, question, answer, risk_level):
        self.qa_events.append((question, answer, risk_level))


class DummyBackendClient:
    def __init__(self, error=None):
        self.error = error

    def post_edge_query(self, **_kwargs):
        if self.error:
            raise self.error
        return {"answer": "云端回答", "risk_level": "--", "mode": "cloud", "context_snapshot": {}}


class DummyLocalQAService:
    def __init__(self, error=None, answer_text="本地回答"):
        self.error = error
        self.answer_text = answer_text

    def answer(self, question, cached_payload):
        del question, cached_payload
        if self.error:
            raise self.error
        return self.answer_text


class OllamaResilienceTest(unittest.TestCase):
    @patch("edge_terminal.clients.ollama_client.requests.get")
    def test_preflight_check_reports_404(self, mock_get):
        response = Mock()
        response.status_code = 404
        mock_get.return_value = response
        client = OllamaClient(base_url="http://127.0.0.1:11434", model="qwen2.5:1.5b-instruct")

        with self.assertRaises(OllamaClientError) as context:
            client.preflight_check()

        self.assertIn("/api/tags", str(context.exception))
        self.assertIn("404", str(context.exception))

    def test_execute_local_reports_ollama_error_to_gui(self):
        gui = DummyGUI()
        executor = EdgeQueryExecutor(
            backend_client=DummyBackendClient(),
            gui=gui,
            qa_mode="local",
            local_qa_service=DummyLocalQAService(
                error=OllamaClientError("本地 Ollama 接口异常：`/api/generate` 返回 404。")
            ),
            context_cache_service=None,
        )

        result = executor.execute("这支 ETF 的管理费是多少")

        self.assertEqual(result["answer"], "")
        self.assertIn("请求失败", gui.statuses)
        self.assertTrue(any("你：这支 ETF 的管理费是多少" in text for text, _ in gui.messages))
        self.assertTrue(any("/api/generate" in text for text, _ in gui.messages))
        self.assertEqual(gui.qa_events, [])

    def test_execute_auto_reports_double_failure(self):
        gui = DummyGUI()
        executor = EdgeQueryExecutor(
            backend_client=DummyBackendClient(error=RuntimeError("后端服务不可用")),
            gui=gui,
            qa_mode="auto",
            local_qa_service=DummyLocalQAService(error=OllamaClientError("本地模型未准备：qwen2.5:1.5b-instruct")),
            context_cache_service=None,
        )

        result = executor.execute("这支 ETF 的管理费是多少")

        self.assertEqual(result["answer"], "")
        self.assertIn("请求失败", gui.statuses)
        self.assertTrue(any("云端问答失败" in text for text, _ in gui.messages))
        self.assertTrue(any("本地Ollama也不可用" in text for text, _ in gui.messages))


if __name__ == "__main__":
    unittest.main()
