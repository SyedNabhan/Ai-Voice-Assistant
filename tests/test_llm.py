from __future__ import annotations

import json
import io
import unittest
from unittest.mock import Mock, patch

from kira.llm import LocalLLM


class LocalLLMTests(unittest.TestCase):
    @patch("kira.llm.urlopen")
    def test_uses_local_openai_compatible_chat_endpoint(self, open_url):
        response = Mock()
        response.read.return_value = json.dumps({
            "choices": [{"message": {"content": "**Paris** is the capital of France."}}]
        }).encode()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        open_url.return_value = response
        llm = LocalLLM()
        with patch.object(llm, "_ensure_server"):
            answer = llm.chat([{"role": "user", "content": "What is France's capital?"}])
        request = open_url.call_args.args[0]
        self.assertEqual(answer, "Paris is the capital of France.")
        self.assertEqual(request.full_url, "http://127.0.0.1:11435/v1/chat/completions")
        self.assertIn("What is France's capital?", json.loads(request.data)["messages"][0]["content"])
        self.assertEqual(request.get_header("Authorization"), "Bearer kira-local")

    def test_missing_model_reports_setup_script(self):
        llm = LocalLLM()
        with patch.object(llm, "model_path") as model_path, patch.object(llm, "_healthy", return_value=False):
            model_path.is_file.return_value = False
            with self.assertRaisesRegex(RuntimeError, "setup-local.ps1"):
                llm._ensure_server()

    @patch("kira.llm.urlopen")
    def test_streams_generated_tokens_to_the_ui(self, open_url):
        open_url.return_value = io.BytesIO(
            b'data: {"choices":[{"delta":{"content":"Fast "}}]}\n\n'
            b'data: {"choices":[{"delta":{"content":"reply."}}]}\n\n'
            b'data: [DONE]\n\n'
        )
        llm = LocalLLM()
        seen = []
        with patch.object(llm, "_ensure_server"):
            answer = llm.chat([{"role": "user", "content": "hello"}], on_token=seen.append)
        self.assertEqual(answer, "Fast reply.")
        self.assertEqual("".join(seen), answer)
        self.assertTrue(json.loads(open_url.call_args.args[0].data)["stream"])


if __name__ == "__main__":
    unittest.main()
