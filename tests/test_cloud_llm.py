from __future__ import annotations

import io
import json
import os
import unittest
from unittest.mock import Mock, patch

from kira.cloud_llm import OpenAIResponses


class OpenAIResponsesTests(unittest.TestCase):
    def test_missing_key_fails_before_network_call(self):
        with patch.dict(os.environ, {"KIRA_OPENAI_API_KEY": ""}):
            client = OpenAIResponses()
        with patch("kira.cloud_llm.urlopen") as open_url:
            with self.assertRaisesRegex(RuntimeError, "API_KEY is empty"):
                client.chat([{"role": "user", "content": "Hi"}])
        open_url.assert_not_called()

    @patch("kira.cloud_llm.urlopen")
    def test_responses_request_uses_configured_key_model_and_no_storage(self, open_url):
        response = Mock()
        response.read.return_value = json.dumps({"output_text": "Hello."}).encode()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        open_url.return_value = response
        with patch.dict(os.environ, {
            "KIRA_OPENAI_API_KEY": "test-secret", "KIRA_OPENAI_MODEL": "gpt-test",
        }):
            client = OpenAIResponses()
        answer = client.chat([
            {"role": "system", "content": "Be helpful."},
            {"role": "user", "content": "Hi"},
        ])
        request = open_url.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(answer, "Hello.")
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        self.assertEqual(payload["model"], "gpt-test")
        self.assertEqual(payload["instructions"], "Be helpful.")
        self.assertFalse(payload["store"])

    @patch("kira.cloud_llm.urlopen")
    def test_responses_stream_is_forwarded_to_ui(self, open_url):
        open_url.return_value = io.BytesIO(
            b'data: {"type":"response.output_text.delta","delta":"A useful "}\n\n'
            b'data: {"type":"response.output_text.delta","delta":"answer."}\n\n'
            b'data: [DONE]\n\n'
        )
        with patch.dict(os.environ, {"KIRA_OPENAI_API_KEY": "test-secret"}):
            client = OpenAIResponses()
        tokens = []
        answer = client.chat([{"role": "user", "content": "Hi"}], on_token=tokens.append)
        self.assertEqual(answer, "A useful answer.")
        self.assertEqual("".join(tokens), answer)


if __name__ == "__main__":
    unittest.main()
