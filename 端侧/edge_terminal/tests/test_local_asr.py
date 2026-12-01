import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from edge_terminal.clients.local_asr_client import LocalAsrClient


def make_config(model_path):
    return SimpleNamespace(ASR_MODEL_PATH=model_path)


class LocalAsrModelCheckTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.model_path = self._tmp.name
        self.errors = []

    def make_client(self):
        return LocalAsrClient(make_config(self.model_path), on_error=self.errors.append)

    def test_incomplete_model_dir_reports_missing_final_mdl(self):
        """残缺模型目录（缺 am/final.mdl）在构造 Model 之前就被拦下。"""
        with patch('edge_terminal.clients.local_asr_client.pyaudio', Mock()), patch(
            'edge_terminal.clients.local_asr_client.KaldiRecognizer', Mock()
        ), patch('edge_terminal.clients.local_asr_client.Model') as model_cls:
            started = self.make_client().start()

        self.assertFalse(started)
        model_cls.assert_not_called()
        self.assertIn('模型不完整（缺 am/final.mdl）', self.errors[0])
        self.assertIn(self.model_path, self.errors[0])

    def test_complete_model_loads(self):
        os.makedirs(os.path.join(self.model_path, 'am'))
        with open(os.path.join(self.model_path, 'am', 'final.mdl'), 'w', encoding='utf-8') as fh:
            fh.write('stub')

        with patch('edge_terminal.clients.local_asr_client.pyaudio', Mock()), patch(
            'edge_terminal.clients.local_asr_client.KaldiRecognizer', Mock()
        ), patch('edge_terminal.clients.local_asr_client.Model') as model_cls:
            started = self.make_client().start()

        self.assertTrue(started)
        model_cls.assert_called_once_with(self.model_path)
        self.assertEqual(self.errors, [])

    def test_model_exception_message_includes_model_path(self):
        os.makedirs(os.path.join(self.model_path, 'am'))
        with open(os.path.join(self.model_path, 'am', 'final.mdl'), 'w', encoding='utf-8') as fh:
            fh.write('stub')

        with patch('edge_terminal.clients.local_asr_client.pyaudio', Mock()), patch(
            'edge_terminal.clients.local_asr_client.KaldiRecognizer', Mock()
        ), patch(
            'edge_terminal.clients.local_asr_client.Model',
            side_effect=RuntimeError('Failed to create a model'),
        ):
            started = self.make_client().start()

        self.assertFalse(started)
        self.assertIn(self.model_path, self.errors[0])
        self.assertIn('Failed to create a model', self.errors[0])


if __name__ == '__main__':
    unittest.main()
