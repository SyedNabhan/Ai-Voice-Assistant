from __future__ import annotations

import io
import json
import os
import unittest
from unittest.mock import Mock, patch

from kira.groq_llm import GroqChat


class GroqChatTests(unittest.TestCase):
    def test_missing_key_fails_before_network_call(self):
        with patch.dict(os.environ, {"KIRA_GROQ_API_KEY": "", "GROQ_API_KEY": ""}):
            client = GroqChat()
        with patch("kira.groq_llm.urlopen") as open_url:
            with self.assertRaisesRegex(RuntimeError, "KIRA_GROQ_API_KEY is empty"):
                client.chat([{"role": "user", "content": "Hi"}])
        open_url.assert_not_called()

    @patch("kira.groq_llm.urlopen")
    def test_chat_request_uses_groq_key_and_model(self, open_url):
        response = Mock()
        response.read.return_value = json.dumps({
            "choices": [{"message": {"content": "**Hello** from Groq."}}]
        }).encode()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        open_url.return_value = response
        with patch.dict(os.environ, {
            "KIRA_GROQ_API_KEY": "test-secret", "KIRA_GROQ_MODEL": "openai/gpt-oss-120b",
        }):
            client = GroqChat()
        answer = client.chat([
            {"role": "system", "content": "Be helpful."},
            {"role": "user", "content": "Hi"},
        ])
        request = open_url.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(answer, "Hello from Groq.")
        self.assertEqual(request.full_url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        self.assertEqual(payload["model"], "openai/gpt-oss-120b")
        self.assertEqual(payload["messages"][0]["content"], "Be helpful.")

    @patch("kira.groq_llm.urlopen")
    def test_streamed_chat_completions_are_forwarded_to_ui(self, open_url):
        open_url.return_value = io.BytesIO(
            b'data: {"choices":[{"delta":{"content":"A useful "}}]}\n\n'
            b'data: {"choices":[{"delta":{"content":"answer."}}]}\n\n'
            b'data: [DONE]\n\n'
        )
        with patch.dict(os.environ, {"KIRA_GROQ_API_KEY": "test-secret"}):
            client = GroqChat()
        tokens = []
        answer = client.chat([{"role": "user", "content": "Hi"}], on_token=tokens.append)
        self.assertEqual(answer, "A useful answer.")
        self.assertEqual("".join(tokens), answer)


if __name__ == "__main__":
    unittest.main()
