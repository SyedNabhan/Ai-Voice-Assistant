"""Optional OpenAI Responses API adapter; disabled unless explicitly selected."""
from __future__ import annotations

import json
import os
from urllib.request import Request, urlopen


class OpenAIResponses:
    def __init__(self):
        self.api_key = os.getenv("KIRA_OPENAI_API_KEY", "").strip()
        self.model = os.getenv("KIRA_OPENAI_MODEL", "gpt-6.2-sol").strip()
        self.base_url = os.getenv("KIRA_OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

    def identity(self) -> str:
        return f"I use {self.model} through the OpenAI cloud API. Requests are sent online and may incur API charges."

    def chat(self, messages: list[dict[str, str]], on_token=None) -> str:
        if not self.api_key:
            raise RuntimeError("Online mode is selected, but KIRA_OPENAI_API_KEY is empty. Add your key to .env or switch KIRA_LLM_PROVIDER=local.")
        system = next((m["content"] for m in messages if m.get("role") == "system"), "")
        dialogue = [m for m in messages if m.get("role") != "system"]
        payload = {
            "model": self.model,
            "instructions": system,
            "input": dialogue,
            "stream": on_token is not None,
            "store": False,
            "max_output_tokens": int(os.getenv("KIRA_MAX_RESPONSE_TOKENS", "512")),
        }
        request = Request(
            self.base_url + "/responses", data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=120) as response:
                if on_token is None:
                    data = json.loads(response.read().decode("utf-8"))
                    answer = data.get("output_text") or self._extract_output(data)
                else:
                    parts = []
                    for raw_line in response:
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line.startswith("data:"):
                            continue
                        raw_event = line[5:].strip()
                        if raw_event == "[DONE]":
                            break
                        event = json.loads(raw_event)
                        if event.get("type") == "response.output_text.delta":
                            piece = event.get("delta", "")
                            if piece:
                                parts.append(piece)
                                on_token(piece)
                        elif event.get("type") == "response.failed":
                            raise RuntimeError(event.get("response", {}).get("error", {}).get("message", "The online model request failed."))
                    answer = "".join(parts)
            answer = answer.strip()
            if not answer:
                raise RuntimeError("The online model returned an empty answer.")
            return answer
        except Exception as exc:
            if isinstance(exc, RuntimeError):
                raise
            raise RuntimeError(f"Online model request failed: {exc}") from exc

    @staticmethod
    def _extract_output(data: dict) -> str:
        chunks = []
        for item in data.get("output", []):
            for content in item.get("content", []):
                if content.get("type") == "output_text":
                    chunks.append(content.get("text", ""))
        return "".join(chunks)
