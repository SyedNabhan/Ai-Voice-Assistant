"""A small, project-local llama.cpp runtime for KIRA's offline chat model."""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent


def _project_path(setting: str, default: str) -> Path:
    value = os.getenv(setting, default).strip()
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


class LocalLLM:
    """Runs the bundled llama.cpp server on localhost and talks to its chat API."""

    def __init__(self):
        self.model_path = _project_path(
            "KIRA_LLM_MODEL_PATH", ".models/llm/Qwen3.5-4B-Q4_K_M.gguf"
        )
        self.server_path = _project_path(
            "KIRA_LLAMA_SERVER", ".models/llama.cpp/llama-server.exe"
        )
        self.host = os.getenv("KIRA_LLM_HOST", "http://127.0.0.1:11435").rstrip("/")
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._logs = None

    @property
    def model_label(self) -> str:
        name = self.model_path.stem
        if name.casefold() == "qwen3.5-4b-q4_k_m":
            return "Qwen3.5 4B Q4_K_M (4-bit)"
        return name.replace("-", " ")

    def identity(self) -> str:
        return (
            f"I use {self.model_label}, running locally through llama.cpp. "
            "KIRA does not use Ollama or a cloud API."
        )

    def chat(self, messages: list[dict[str, str]], on_token=None) -> str:
        self._ensure_server()
        payload = {
            "model": "kira-local",
            "messages": messages,
            "stream": on_token is not None,
            "temperature": 0.2,
            "top_p": 0.85,
            "top_k": 20,
            "max_tokens": int(os.getenv("KIRA_MAX_RESPONSE_TOKENS", "384")),
            "chat_template_kwargs": {"enable_thinking": False},
        }
        request = Request(
            self.host + "/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer kira-local",
            },
            method="POST",
        )
        try:
            if on_token is not None:
                pieces: list[str] = []
                with urlopen(request, timeout=180) as response:
                    for raw_line in response:
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line.startswith("data:"):
                            continue
                        payload_line = line[5:].strip()
                        if payload_line == "[DONE]":
                            break
                        event = json.loads(payload_line)
                        choice = (event.get("choices") or [{}])[0]
                        piece = (choice.get("delta") or {}).get("content", "")
                        if piece:
                            pieces.append(piece)
                            on_token(piece)
                answer = "".join(pieces).strip()
            else:
                with urlopen(request, timeout=180) as response:
                    data = json.loads(response.read().decode("utf-8"))
                answer = data["choices"][0]["message"]["content"].strip()
            if not answer:
                raise RuntimeError("The local model returned an empty answer.")
            # The Tk chat view is plain text, so remove common Markdown wrappers.
            answer = re.sub(r"\*\*(.+?)\*\*", r"\1", answer, flags=re.DOTALL)
            answer = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", answer)
            answer = re.sub(r"`([^`\n]+)`", r"\1", answer)
            return answer
        except Exception as exc:
            raise RuntimeError(f"Local Qwen chat failed: {exc}") from exc

    def _healthy(self) -> bool:
        try:
            with urlopen(self.host + "/health", timeout=1) as response:
                return response.status == 200
        except Exception:
            return False

    def _ensure_server(self) -> None:
        if self._healthy():
            return
        with self._lock:
            if self._healthy():
                return
            if not self.model_path.is_file():
                raise RuntimeError(
                    f"Qwen3.5 4B model not found at {self.model_path}. Run scripts/setup-local.ps1 first."
                )
            if not self.server_path.is_file():
                raise RuntimeError(
                    f"llama.cpp server not found at {self.server_path}. Run scripts/setup-local.ps1 first."
                )
            self._start_server()

    def start(self) -> None:
        """Warm the local model before the first user request."""
        self._ensure_server()

    def _start_server(self) -> None:
        self.server_path.parent.mkdir(parents=True, exist_ok=True)
        log_path = ROOT / "data" / "llama-server.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        layers = os.getenv("KIRA_GPU_LAYERS", "99").strip() or "99"
        attempts = list(dict.fromkeys((layers, "16", "0")))
        errors: list[str] = []

        for layer_count in attempts:
            if self._process and self._process.poll() is None:
                self._process.terminate()
                try:
                    self._process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._process.kill()
            if self._logs:
                self._logs.close()
            self._logs = log_path.open("a", encoding="utf-8")
            command = [
                str(self.server_path),
                "--model", str(self.model_path),
                "--host", "127.0.0.1",
                "--port", self.host.rsplit(":", 1)[-1],
                "--api-key", "kira-local",
                "--ctx-size", os.getenv("KIRA_CONTEXT_TOKENS", "4096"),
                "--n-gpu-layers", layer_count,
                "--batch-size", "256",
                "--ubatch-size", "128",
                "--parallel", "1",
                "--reasoning", "off",
            ]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self._process = subprocess.Popen(
                command,
                cwd=self.server_path.parent,
                stdin=subprocess.DEVNULL,
                stdout=self._logs,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                if self._healthy():
                    return
                if self._process.poll() is not None:
                    errors.append(f"GPU layer setting {layer_count} exited")
                    break
                time.sleep(0.5)
            else:
                errors.append(f"GPU layer setting {layer_count} timed out while loading")

        self.close()
        try:
            detail = log_path.read_text(encoding="utf-8", errors="replace")[-1200:]
        except OSError:
            detail = ""
        raise RuntimeError(
            "llama.cpp could not start the local model (" + "; ".join(errors) + "). " + detail
        )

    def close(self) -> None:
        """Stop only the server process owned by this KIRA instance."""
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
        if self._logs:
            self._logs.close()
            self._logs = None
