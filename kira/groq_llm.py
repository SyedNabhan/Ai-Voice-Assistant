"""Optional Groq-hosted chat model using Groq's OpenAI-compatible API."""
from __future__ import annotations

import json
import os
import re
from urllib.request import Request, urlopen


class GroqChat:
    def __init__(self):
        self.api_key = os.getenv("KIRA_GROQ_API_KEY", os.getenv("GROQ_API_KEY", "")).strip()
        self.model = os.getenv("KIRA_GROQ_MODEL", "openai/gpt-oss-120b").strip()
        self.base_url = os.getenv(
            "KIRA_GROQ_BASE_URL", "https://api.groq.com/openai/v1"
        ).rstrip("/")

    def identity(self) -> str:
        return f"I use {self.model}, hosted through Groq. The free plan has usage limits."

    def chat(self, messages: list[dict[str, str]], on_token=None) -> str:
        if not self.api_key:
            raise RuntimeError(
                "Groq online mode is selected, but KIRA_GROQ_API_KEY is empty. "
                "Add a key from console.groq.com to .env, or switch KIRA_LLM_PROVIDER=local."
            )
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": on_token is not None,
            "temperature": 0.2,
            "max_completion_tokens": int(os.getenv("KIRA_GROQ_MAX_COMPLETION_TOKENS", "1024")),
        }
        request = Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            if on_token is None:
                with urlopen(request, timeout=120) as response:
                    data = json.loads(response.read().decode("utf-8"))
                answer = data["choices"][0]["message"]["content"]
            else:
                pieces = []
                with urlopen(request, timeout=120) as response:
                    for raw_line in response:
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line.startswith("data:"):
                            continue
                        event_text = line[5:].strip()
                        if event_text == "[DONE]":
                            break
                        event = json.loads(event_text)
                        choice = (event.get("choices") or [{}])[0]
                        piece = (choice.get("delta") or {}).get("content", "")
                        if piece:
                            pieces.append(piece)
                            on_token(piece)
                answer = "".join(pieces)
            answer = answer.strip()
            if not answer:
                raise RuntimeError("The Groq model returned an empty answer.")
            answer = re.sub(r"\*\*(.+?)\*\*", r"\1", answer, flags=re.DOTALL)
            answer = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", answer)
            answer = re.sub(r"`([^`\n]+)`", r"\1", answer)
            return answer
        except Exception as exc:
            if isinstance(exc, RuntimeError):
                raise
            raise RuntimeError(f"Groq chat request failed: {exc}") from exc
