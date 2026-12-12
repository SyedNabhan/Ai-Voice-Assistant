from __future__ import annotations

import os
import re
import json
import subprocess
import tempfile
import threading
import wave
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent

def load_local_env(path: Path) -> None:
    """Read simple KEY=VALUE settings without requiring python-dotenv."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)

load_local_env(ROOT / ".env")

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
    def __init__(self, memory_path: Path | None = None):
        self.memory = Memory(memory_path or ROOT / "data" / "history.md")
        self.stop_event = threading.Event()
        self._speech_lock = threading.Lock()
        self._piper_voice = None
        self._vosk_model = None
        self.voice = os.getenv("KIRA_VOICE", "")

    def respond(self, text: str) -> str:
        query = text.strip()
        if not query:
            return "I didn't catch that. Please try again."
        lowered = query.casefold()
        normalized = re.sub(r"[^a-z0-9\s]", "", lowered).strip()
        if normalized in {"clear memory", "forget conversation", "forget everything"}:
            self.memory.clear()
            return "Local conversation memory cleared."
        if normalized in {"help", "what can you do"}:
            answer = "I can tell the time, search the web, open websites, remember this conversation locally, and chat with an optional local Ollama model."
        elif normalized in {"time", "what time is it", "whats the time", "what is the time", "tell me the time", "current time"}:
            answer = "The time is " + datetime.now().astimezone().strftime("%I:%M %p")
        elif (search_match := re.match(r"^(?:search(?:\s+for)?|look\s+up|google)(?:\s+(.*))?$", query, re.IGNORECASE)):
            term = (search_match.group(1) or "").strip()
            if not term:
                answer = "What would you like me to search for?"
            else:
                try:
                    webbrowser.open("https://duckduckgo.com/?q=" + quote_plus(term))
                    answer = f"I opened a web search for {term}."
                except Exception as exc:
                    answer = f"I couldn't open the web browser ({exc})."
        elif lowered.startswith("open "):
            site = query[5:].strip().lower()
            known = {"youtube": "https://youtube.com", "google": "https://google.com", "github": "https://github.com", "wikipedia": "https://wikipedia.org"}
            url = known.get(site)
            if url:
                webbrowser.open(url)
                answer = f"Opening {site} now."
            else:
                answer = "I can open YouTube, Google, GitHub, or Wikipedia by name."
        else:
            answer = self._ollama(query)
        self.memory.add("You", query)
        self.memory.add("KIRA", answer)
        return answer

    def _ollama(self, query: str) -> str:
        model = os.getenv("KIRA_OLLAMA_MODEL", "qwen3:4b-instruct").strip()
        if not model:
            return "I can handle basic commands offline. For open-ended local AI chat, install Ollama, download a model, and set KIRA_OLLAMA_MODEL in .env."
        try:
            payload = {
                "model": model, "stream": False, "think": False,
                "options": {"temperature": 0.65, "num_ctx": 8192, "num_predict": 512},
                "messages": [{"role":"system", "content":"You are KIRA, a capable, warm, practical desktop assistant. Answer the user's actual question directly and completely. Do not respond with a list of capabilities unless asked what you can do. If asked to perform a task, perform it or explain the specific limitation. Use local conversation history as context; never claim it trained you. Keep spoken answers concise but useful."},
                             {"role":"user", "content":"Relevant local history:\n" + self.memory.context() + "\n\nCurrent message: " + query}]
            }
            request = Request(
                os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/api/chat",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))["message"]["content"].strip()
        except Exception as exc:
            return f"I couldn't reach the local Ollama model ({exc}). Check that Ollama is running and your model name is correct."

    def listen_once(self) -> str:
        """Offline speech recognition with Vosk; downloads no model automatically."""
        model_dir = os.getenv("KIRA_VOSK_MODEL", "")
        if not model_dir:
            raise RuntimeError("Set KIRA_VOSK_MODEL to a downloaded Vosk model folder in .env. See README.")
        model_path = Path(model_dir)
        if not model_path.is_absolute():
            model_path = ROOT / model_path
        try:
            import json
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model
        except ImportError as exc:
            raise RuntimeError("Voice input requires the optional voice dependencies. Install requirements-voice.txt.") from exc
        if self._vosk_model is None:
            try:
                self._vosk_model = Model(str(model_path))
            except Exception as exc:
                raise RuntimeError(f"Couldn't load the Vosk model at '{model_path}': {exc}") from exc
        rec = KaldiRecognizer(self._vosk_model, 16000)
        pieces = []
        def callback(indata, frames, timing, status):
            if self.stop_event.is_set(): raise sd.CallbackStop
            if rec.AcceptWaveform(bytes(indata)):
                result = json.loads(rec.Result()).get("text", "")
                if result: pieces.append(result)
        try:
            with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype="int16", channels=1, callback=callback):
                self.stop_event.wait()
            final = json.loads(rec.FinalResult()).get("text", "")
            if final: pieces.append(final)
            return " ".join(pieces).strip()
        except Exception as exc:
            raise RuntimeError(f"Microphone listening failed. Check microphone access and device settings: {exc}") from exc
        finally:
            self.stop_event.clear()

    def speak(self, text: str) -> None:
        """Prefer Piper's natural offline voice; use platform speech only as fallback."""
        piper_model = os.getenv("KIRA_PIPER_MODEL", "").strip()
        if piper_model:
            model_path = Path(piper_model)
            if not model_path.is_absolute():
                model_path = ROOT / model_path
            self._speak_with_piper(text, model_path)
            return
        try:
            import pyttsx3
        except ImportError:
            self._speak_with_windows_sapi(text)
            return
        try:
            engine = pyttsx3.init()
            if self.voice:
                for voice in engine.getProperty("voices"):
                    if self.voice.casefold() in (voice.id + voice.name).casefold():
                        engine.setProperty("voice", voice.id); break
            engine.say(text)
            engine.runAndWait()
        except Exception as exc:
            raise RuntimeError(f"Speech output failed: {exc}") from exc

    def _speak_with_piper(self, text: str, model_path: Path) -> None:
        try:
            import winsound
            from piper_tts import PiperVoice
        except ImportError as exc:
            raise RuntimeError("Piper speech needs piper-tts. Install requirements-voice.txt.") from exc
        if not model_path.is_file():
            raise RuntimeError(f"Piper voice model not found: {model_path}")
        with self._speech_lock:
            try:
                if self._piper_voice is None:
                    self._piper_voice = PiperVoice.load(str(model_path))
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
                    wav_path = Path(temp_file.name)
                try:
                    with wave.open(str(wav_path), "wb") as wav_file:
                        self._piper_voice.synthesize_wav(text, wav_file)
                    winsound.PlaySound(str(wav_path), winsound.SND_FILENAME)
                finally:
                    wav_path.unlink(missing_ok=True)
            except Exception as exc:
                raise RuntimeError(f"Piper speech output failed: {exc}") from exc

    @staticmethod
    def _speak_with_windows_sapi(text: str) -> None:
        if os.name != "nt":
            raise RuntimeError("Install pyttsx3 to enable speech output on this system.")
        env = os.environ.copy()
        env["KIRA_TTS_TEXT"] = text
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$voice.Speak($env:KIRA_TTS_TEXT); $voice.Dispose()"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=120, env=env, check=False,
        )
        if result.returncode:
            detail = result.stderr.strip() or "Windows speech synthesis returned an error."
            raise RuntimeError(detail)


