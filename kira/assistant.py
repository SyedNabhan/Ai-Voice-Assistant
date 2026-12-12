from __future__ import annotations

import os
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

class Memory:
    """Append-only Markdown conversation log, with bounded context retrieval."""
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("# KIRA Conversation Memory\n\nPrivate local conversation history.\n", encoding="utf-8")
        self.lock = threading.Lock()

    def add(self, role: str, text: str) -> None:
        stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
        with self.lock, self.path.open("a", encoding="utf-8") as f:
            f.write(f"\n### {stamp} — {role}\n{text.strip()}\n")

    def context(self, limit: int = 5000) -> str:
        try:
            content = self.path.read_text(encoding="utf-8")
            return content[-limit:]
        except OSError:
            return ""

    def clear(self) -> None:
        with self.lock:
            self.path.write_text("# KIRA Conversation Memory\n\n", encoding="utf-8")

class Assistant:
    def __init__(self):
        self.memory = Memory(ROOT / "data" / "history.md")
        self.stop_event = threading.Event()
        self.voice = os.getenv("KIRA_VOICE", "")

    def respond(self, text: str) -> str:
        query = text.strip()
        if not query:
            return "I didn't catch that. Please try again."
        lowered = query.casefold()
        if lowered in {"help", "what can you do", "what can you do?"}:
            return "I can tell the time, search the web, open websites, remember this conversation locally, and chat with an optional local Ollama model."
        if "time" in lowered and any(w in lowered for w in ("what", "current", "tell", "time")):
            answer = "The time is " + datetime.now().astimezone().strftime("%I:%M %p")
        elif lowered.startswith(("search ", "search for ", "look up ", "google ")):
            term = query.split(" ", 1)[-1].strip()
            webbrowser.open("https://duckduckgo.com/?q=" + quote_plus(term))
            answer = f"I opened a web search for {term}."
        elif lowered.startswith("open "):
            site = query[5:].strip().lower()
            known = {"youtube": "https://youtube.com", "google": "https://google.com", "github": "https://github.com", "wikipedia": "https://wikipedia.org"}
            url = known.get(site)
            if url:
                webbrowser.open(url)
                answer = f"Opening {site} now."
            else:
                answer = "I can open YouTube, Google, GitHub, or Wikipedia by name."
        elif lowered in {"clear memory", "forget conversation", "forget everything"}:
            self.memory.clear()
            return "Local conversation memory cleared."
        else:
            answer = self._ollama(query)
        self.memory.add("You", query)
        self.memory.add("KIRA", answer)
        return answer

    def _ollama(self, query: str) -> str:
        model = os.getenv("KIRA_OLLAMA_MODEL", "")
        if not model:
            return "I can handle basic commands offline. For open-ended local AI chat, install Ollama, download a model, and set KIRA_OLLAMA_MODEL in .env."
        try:
            import requests
            resp = requests.post(os.getenv("OLLAMA_HOST", "http://localhost:11434") + "/api/chat", json={
                "model": model, "stream": False,
                "messages": [{"role":"system", "content":"You are KIRA, a helpful concise desktop voice assistant. Use the conversation memory only as context; never claim it trained you."},
                             {"role":"user", "content":"Relevant local history:\n" + self.memory.context() + "\n\nCurrent message: " + query}]
            }, timeout=120)
            resp.raise_for_status()
            return resp.json()["message"]["content"].strip()
        except Exception as exc:
            return f"I couldn't reach the local Ollama model ({exc}). Check that Ollama is running and your model name is correct."

    def listen_once(self) -> str:
        """Offline speech recognition with Vosk; downloads no model automatically."""
        model_dir = os.getenv("KIRA_VOSK_MODEL", "")
        if not model_dir:
            raise RuntimeError("Set KIRA_VOSK_MODEL to a downloaded Vosk model folder in .env. See README.")
        try:
            import json
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model
        except ImportError as exc:
            raise RuntimeError("Voice input requires the optional voice dependencies. Install requirements-voice.txt.") from exc
        rec = KaldiRecognizer(Model(model_dir), 16000)
        pieces = []
        def callback(indata, frames, timing, status):
            if self.stop_event.is_set(): raise sd.CallbackStop
            if rec.AcceptWaveform(bytes(indata)):
                result = json.loads(rec.Result()).get("text", "")
                if result: pieces.append(result)
        with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype="int16", channels=1, callback=callback):
            self.stop_event.wait()
        final = json.loads(rec.FinalResult()).get("text", "")
        if final: pieces.append(final)
        self.stop_event.clear()
        return " ".join(pieces).strip()

    def speak(self, text: str) -> None:
        """Use free Windows system speech (SAPI) when pyttsx3 is installed."""
        try:
            import pyttsx3
            engine = pyttsx3.init()
            if self.voice:
                for voice in engine.getProperty("voices"):
                    if self.voice.casefold() in (voice.id + voice.name).casefold():
                        engine.setProperty("voice", voice.id); break
            engine.say(text)
            engine.runAndWait()
        except Exception:
            return

