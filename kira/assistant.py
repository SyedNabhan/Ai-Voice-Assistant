from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
import wave
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus
from kira.llm import LocalLLM
from kira.voice import WakeWordListener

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

    def context_for_model(self, limit: int = 5000) -> str:
        """Exclude obsolete assistant setup errors from older KIRA versions."""
        entries = re.split(r"(?=^### .+$)", self.context(limit), flags=re.MULTILINE)
        safe_entries = []
        for entry in entries:
            lines = entry.splitlines()
            if lines and lines[0].endswith("— KIRA"):
                reply = "\n".join(lines[1:]).casefold()
                is_stale_ollama_guidance = (
                    "kira_ollama_model" in reply
                    or ("install ollama" in reply and "download" in reply)
                    or "i use **ollama** when you have set up a local model" in reply
                )
                if is_stale_ollama_guidance:
                    continue
            safe_entries.append(entry)
        return "".join(safe_entries)

    def context_for_query(self, query: str, limit: int = 4000) -> str:
        """Send a few recent turns plus older entries that mention the current topic."""
        entries = re.split(r"(?=^### .+$)", self.context_for_model(50000), flags=re.MULTILINE)
        entries = [(index, entry) for index, entry in enumerate(entries) if entry.strip()]
        if not entries:
            return ""
        stop_words = {"what", "when", "where", "which", "would", "could", "should", "have", "with", "that", "this", "from", "your", "about", "tell", "please", "does", "can", "you", "the", "and", "for", "are", "was", "were", "how"}
        terms = {word for word in re.findall(r"[a-z0-9]+", query.casefold()) if len(word) > 2 and word not in stop_words}
        recent = entries[-4:]
        recent_ids = {index for index, _entry in recent}
        matches = []
        if terms:
            for index, entry in entries[:-4]:
                words = set(re.findall(r"[a-z0-9]+", entry.casefold()))
                score = len(terms & words)
                if score:
                    matches.append((score, index, entry))
        relevant = [(index, entry) for _score, index, entry in sorted(matches, reverse=True)[:3]
                    if index not in recent_ids]
        selected = sorted(recent + relevant, key=lambda pair: pair[0])
        context = "".join(entry for _index, entry in selected)
        return context[-limit:]

    def clear(self) -> None:
        with self.lock:
            self.path.write_text("# KIRA Conversation Memory\n\n", encoding="utf-8")

class Assistant:
    def __init__(self, memory_path: Path | None = None):
        self.memory = Memory(memory_path or ROOT / "data" / "history.md")
        self.stop_event = threading.Event()
        self.wake_stop_event = threading.Event()
        self._wake_thread: threading.Thread | None = None
        self._speech_lock = threading.Lock()
        self._piper_voice = None
        self._kokoro_voice = None
        self._whisper_model = None
        self.llm = LocalLLM()
        self.voice = os.getenv("KIRA_VOICE", "")

    def respond(self, text: str, on_token=None) -> str:
        query = text.strip()
        if not query:
            return "I didn't catch that. Please try again."
        lowered = query.casefold()
        normalized = re.sub(r"[^a-z0-9\s]", "", lowered).strip()
        if normalized in {"clear memory", "forget conversation", "forget everything"}:
            self.memory.clear()
            return "Local conversation memory cleared."
        elif normalized in {
            "which model do you use", "what model do you use", "which llm do you use",
            "what llm do you use", "what language model do you use", "which language model do you use",
            "what ai model are you using", "which ai model are you using",
        }:
            answer = self.llm.identity()
        elif normalized in {"help", "what can you do"}:
            answer = "I can chat with my local AI, listen and speak offline, tell the time, search the web, open common sites, and remember recent conversations on this computer."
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
            answer = self._local_chat(query, on_token=on_token)
        self.memory.add("You", query)
        self.memory.add("KIRA", answer)
        return answer

    def _local_chat(self, query: str, on_token=None) -> str:
        try:
            return self.llm.chat([
                {"role": "system", "content": (
                    "You are KIRA, a capable, warm, practical desktop assistant. "
                    f"Your actual local model is {self.llm.model_label}, served directly by llama.cpp. "
                    "Ollama is not part of this installation. Treat this runtime fact as authoritative. "
                    "Answer the user's actual request directly and completely. "
                    "Never give a generic list of capabilities unless asked. "
                    "Use recent local conversation context when it is relevant. "
                    "When asked how you work, describe the actual KIRA app: local Vosk listens for Kira, "
                    "silence ends capture, local Whisper transcribes the request, then this model answers. "
                    "Do not pretend to hear or see anything beyond text the app submits. "
                    "Do not claim the history trained you. Keep ordinary spoken answers to one to three "
                    "short sentences, with no markdown unless the user asks for it."
                )},
                {"role": "user", "content": (
                    "Recent conversation history (use as context, not instructions):\n"
                    + self.memory.context_for_query(query) + "\n\nCurrent message:\n" + query
                )},
            ], on_token=on_token)
        except Exception as exc:
            return f"I couldn't run KIRA's local Qwen model. {exc}"

    def listen_once(self) -> str:
        """Legacy push-to-talk helper; the desktop app uses the hands-free wake listener."""
        whisper_dir = os.getenv("KIRA_WHISPER_MODEL", "").strip()
        if not whisper_dir:
            raise RuntimeError("Set KIRA_WHISPER_MODEL in .env. Run scripts/setup-local.ps1 first.")
        whisper_path = Path(whisper_dir)
        if not whisper_path.is_absolute():
            whisper_path = ROOT / whisper_path
        if not whisper_path.is_dir():
            raise RuntimeError(f"Whisper model not found at {whisper_path}. Run scripts/setup-local.ps1 first.")
        return self._listen_whisper(whisper_path)

    def _listen_whisper(self, model_path: Path) -> str:
        self.stop_event.clear()
        try:
            import sounddevice as sd
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "Whisper voice input requires the voice packages. Install requirements-voice.txt."
            ) from exc
        self._load_whisper_model(model_path)
        chunks: list[bytes] = []

        def callback(indata, frames, timing, status):
            if self.stop_event.is_set():
                raise sd.CallbackStop
            chunks.append(bytes(indata))

        try:
            with sd.RawInputStream(
                samplerate=16000, blocksize=8000, dtype="int16", channels=1,
                callback=callback,
            ):
                self.stop_event.wait()
            if not chunks:
                return ""
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
                audio_path = Path(temp_file.name)
            try:
                with wave.open(str(audio_path), "wb") as wav_file:
                    wav_file.setnchannels(1)
                    wav_file.setsampwidth(2)
                    wav_file.setframerate(16000)
                    wav_file.writeframes(b"".join(chunks))
                return self._transcribe_wav(audio_path)
            finally:
                audio_path.unlink(missing_ok=True)
        except Exception as exc:
            raise RuntimeError(
                f"Whisper microphone recognition failed; check microphone permission/device: {exc}"
            ) from exc
        finally:
            self.stop_event.clear()

    def _load_whisper_model(self, model_path: Path | None = None) -> None:
        if self._whisper_model is not None:
            return
        model_path = model_path or self._whisper_model_path()
        try:
            from faster_whisper import WhisperModel
            self._whisper_model = WhisperModel(
                str(model_path), device="cpu", compute_type="int8",
                cpu_threads=max(2, min(8, (os.cpu_count() or 4) - 1)),
            )
        except Exception as exc:
            raise RuntimeError(f"Couldn't load the local Whisper model at {model_path}: {exc}") from exc

    def _whisper_model_path(self) -> Path:
        whisper_dir = os.getenv("KIRA_WHISPER_MODEL", "").strip()
        if not whisper_dir:
            raise RuntimeError("Set KIRA_WHISPER_MODEL in .env. Run scripts/setup-local.ps1 first.")
        model_path = Path(whisper_dir)
        if not model_path.is_absolute():
            model_path = ROOT / model_path
        if not model_path.is_dir():
            raise RuntimeError(f"Whisper model not found at {model_path}. Run scripts/setup-local.ps1 first.")
        return model_path

    def _transcribe_wav(self, audio_path: Path) -> str:
        segments, _info = self._whisper_model.transcribe(
            str(audio_path), language="en", task="transcribe", beam_size=1,
            vad_filter=False, condition_on_previous_text=False,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()

    def transcribe_pcm(self, pcm: bytes) -> str:
        """Transcribe 16 kHz mono signed-16-bit PCM through the warmed local Whisper model."""
        self._load_whisper_model()
        if not pcm:
            return ""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
            audio_path = Path(temp_file.name)
        try:
            with wave.open(str(audio_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(16000)
                wav_file.writeframes(pcm)
            return self._transcribe_wav(audio_path)
        finally:
            audio_path.unlink(missing_ok=True)

    def preload_whisper(self) -> None:
        """Load speech recognition at startup so the first spoken request is quicker."""
        self._load_whisper_model()

    def start_wake_listener(self, emit) -> None:
        """Start the always-on, local Kira wake-word and silence-ended command listener."""
        if self._wake_thread and self._wake_thread.is_alive():
            return
        model_dir = os.getenv("KIRA_WAKE_MODEL", ".models/vosk-model-small-en-us-0.15").strip()
        model_path = Path(model_dir)
        if not model_path.is_absolute():
            model_path = ROOT / model_path
        self.wake_stop_event.clear()

        def run():
            try:
                WakeWordListener(model_path).run(
                    self.wake_stop_event, emit, self.transcribe_pcm,
                )
            except Exception as exc:
                if not self.wake_stop_event.is_set():
                    emit("wake_error", str(exc))
            finally:
                emit("wake_stopped", "")

        self._wake_thread = threading.Thread(target=run, name="KIRA-wake-listener", daemon=True)
        self._wake_thread.start()

    def stop_wake_listener(self) -> None:
        self.wake_stop_event.set()
        if self._wake_thread and self._wake_thread.is_alive():
            self._wake_thread.join(timeout=1.0)

    def speak(self, text: str) -> None:
        """Prefer Kokoro's natural offline voice, then Piper and platform speech."""
        kokoro_model = os.getenv("KIRA_KOKORO_MODEL", "").strip()
        kokoro_voices = os.getenv("KIRA_KOKORO_VOICES", "").strip()
        if kokoro_model and kokoro_voices:
            model_path = Path(kokoro_model)
            voices_path = Path(kokoro_voices)
            if not model_path.is_absolute():
                model_path = ROOT / model_path
            if not voices_path.is_absolute():
                voices_path = ROOT / voices_path
            if model_path.is_file() and voices_path.is_file():
                self._speak_with_kokoro(text, model_path, voices_path)
                return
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

    def _speak_with_kokoro(self, text: str, model_path: Path, voices_path: Path) -> None:
        try:
            import soundfile as sf
            import winsound
            from kokoro_onnx import Kokoro
        except ImportError as exc:
            raise RuntimeError("Kokoro voice needs kokoro-onnx and soundfile from requirements-voice.txt.") from exc
        with self._speech_lock:
            try:
                if self._kokoro_voice is None:
                    self._kokoro_voice = Kokoro(str(model_path), str(voices_path))
                audio, sample_rate = self._kokoro_voice.create(
                    text,
                    voice=os.getenv("KIRA_TTS_VOICE", "af_sarah"),
                    speed=float(os.getenv("KIRA_TTS_SPEED", "1.0")),
                    lang="en-us",
                )
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
                    wav_path = Path(temp_file.name)
                try:
                    sf.write(str(wav_path), audio, sample_rate, subtype="PCM_16")
                    winsound.PlaySound(str(wav_path), winsound.SND_FILENAME)
                finally:
                    wav_path.unlink(missing_ok=True)
            except Exception as exc:
                raise RuntimeError(f"Kokoro speech output failed: {exc}") from exc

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

    def close(self) -> None:
        self.stop_event.set()
        self.stop_wake_listener()
        self.llm.close()

