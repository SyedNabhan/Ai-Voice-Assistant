from __future__ import annotations

import json
import os
import sys
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from kira.assistant import Assistant, Memory, load_local_env


class MemoryTests(unittest.TestCase):
    def test_creates_appends_and_clears_markdown_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.md"
            memory = Memory(path)
            self.assertIn("# KIRA Conversation Memory", path.read_text(encoding="utf-8"))
            memory.add("You", "Remember I like jazz")
            memory.add("KIRA", "I will keep that in mind")
            self.assertIn("Remember I like jazz", memory.context())
            self.assertIn("I will keep that in mind", memory.context())
            memory.clear()
            self.assertNotIn("Remember I like jazz", memory.context())

    def test_history_survives_a_new_assistant_instance(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.md"
            Assistant(path).respond("help")
            reopened = Assistant(path)
            self.assertIn("help", reopened.memory.context())

    def test_context_is_bounded_to_requested_length(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.md"
            memory = Memory(path)
            memory.add("You", "x" * 1000)
            self.assertLessEqual(len(memory.context(128)), 128)

    def test_env_loader_ignores_comments_and_does_not_override_existing_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text('# comment\nKIRA_TEST_SETTING="local value"\nINVALID\n', encoding="utf-8")
            with patch.dict(os.environ, {"KIRA_TEST_SETTING": "existing"}, clear=False):
                load_local_env(path)
                self.assertEqual(os.environ["KIRA_TEST_SETTING"], "existing")
            with patch.dict(os.environ, {}, clear=True):
                load_local_env(path)
                self.assertEqual(os.environ["KIRA_TEST_SETTING"], "local value")


class AssistantCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ai = Assistant(Path(self.tmp.name) / "history.md")

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_message_is_handled_without_model_or_memory_write(self):
        self.assertIn("didn't catch", self.ai.respond("  "))
        self.assertNotIn("You", self.ai.memory.context())

    def test_help_is_offline_and_remembered(self):
        reply = self.ai.respond("help")
        self.assertIn("search the web", reply)
        self.assertIn("help", self.ai.memory.context())

    def test_time_command(self):
        reply = self.ai.respond("What time is it?")
        self.assertRegex(reply, r"The time is \d{2}:\d{2} (AM|PM)")

    @patch("kira.assistant.webbrowser.open")
    def test_search_commands_encode_query_and_extract_for_phrase(self, open_browser):
        reply = self.ai.respond("Search for cats and dogs")
        self.assertIn("cats and dogs", reply)
        self.assertIn("q=cats+and+dogs", open_browser.call_args.args[0])
        self.assertIn("cats and dogs", self.ai.memory.context())

    @patch("kira.assistant.webbrowser.open")
    def test_empty_search_prompts_for_a_term(self, open_browser):
        self.assertIn("what would you like", self.ai.respond("search" ).lower())
        open_browser.assert_not_called()

    @patch("kira.assistant.webbrowser.open", side_effect=OSError("browser unavailable"))
    def test_search_browser_failure_is_reported(self, _open_browser):
        self.assertIn("couldn't open", self.ai.respond("google example").lower())

    @patch("kira.assistant.webbrowser.open")
    def test_known_sites_open(self, open_browser):
        self.assertIn("Opening youtube", self.ai.respond("open YouTube"))
        self.assertEqual(open_browser.call_args.args[0], "https://youtube.com")

    @patch("kira.assistant.webbrowser.open")
    def test_unknown_site_is_safe(self, open_browser):
        self.assertIn("can open YouTube", self.ai.respond("open a random program"))
        open_browser.assert_not_called()

    def test_no_ollama_model_has_helpful_offline_response(self):
        with patch.dict(os.environ, {"KIRA_OLLAMA_MODEL": ""}):
            self.assertIn("install Ollama", self.ai.respond("tell me a joke"))

    def test_clear_memory_deletes_old_context(self):
        self.ai.memory.add("You", "private remembered phrase")
        self.assertIn("private remembered phrase", self.ai.memory.context())
        self.assertEqual(self.ai.respond("clear memory"), "Local conversation memory cleared.")
        self.assertNotIn("private remembered phrase", self.ai.memory.context())

    @patch("kira.assistant.urlopen")
    def test_ollama_success_receives_recent_context(self, open_url):
        self.ai.memory.add("You", "remember my favorite color is blue")
        response = Mock()
        response.read.return_value = json.dumps({"message": {"content": "Your favorite color is blue."}}).encode()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        open_url.return_value = response
        with patch.dict(os.environ, {"KIRA_OLLAMA_MODEL": "qwen2.5:3b", "OLLAMA_HOST": "http://localhost:11434"}):
            answer = self.ai.respond("What is my favorite color?")
        self.assertEqual(answer, "Your favorite color is blue.")
        req = open_url.call_args.args[0]
        self.assertIn("favorite color is blue", json.loads(req.data)["messages"][1]["content"])
        self.assertEqual(req.full_url, "http://localhost:11434/api/chat")

    @patch("kira.assistant.urlopen", side_effect=OSError("connection refused"))
    def test_ollama_unavailable_is_graceful(self, _open_url):
        with patch.dict(os.environ, {"KIRA_OLLAMA_MODEL": "qwen2.5:3b"}):
            self.assertIn("couldn't reach", self.ai.respond("hello").lower())

    def test_voice_without_model_gives_setup_instructions(self):
        with patch.dict(os.environ, {"KIRA_VOSK_MODEL": ""}):
            with self.assertRaisesRegex(RuntimeError, "KIRA_VOSK_MODEL"):
                self.ai.listen_once()

    def test_voice_missing_packages_gives_install_instructions(self):
        with patch.dict(os.environ, {"KIRA_VOSK_MODEL": "unused"}), patch.dict(sys.modules, {"sounddevice": None}):
            with self.assertRaisesRegex(RuntimeError, "requirements-voice.txt"):
                self.ai.listen_once()

    def test_voice_invalid_model_path_is_explained(self):
        fake_vosk = types.ModuleType("vosk")
        fake_vosk.Model = Mock(side_effect=OSError("model files not found"))
        fake_vosk.KaldiRecognizer = Mock()
        fake_sound = types.ModuleType("sounddevice")
        with patch.dict(sys.modules, {"sounddevice": fake_sound, "vosk": fake_vosk}), patch.dict(os.environ, {"KIRA_VOSK_MODEL": "missing-model"}):
            with self.assertRaisesRegex(RuntimeError, "Couldn't load the Vosk model"):
                self.ai.listen_once()

    def test_microphone_device_failure_is_explained_and_stop_state_resets(self):
        class FakeModel:
            def __init__(self, path): pass
        class FakeRecognizer:
            def __init__(self, model, rate): pass
        class BrokenSoundDevice(types.ModuleType):
            CallbackStop = type("CallbackStop", (Exception,), {})
            def RawInputStream(self, **kwargs): raise OSError("no input device")
        fake_vosk = types.ModuleType("vosk")
        fake_vosk.Model = FakeModel
        fake_vosk.KaldiRecognizer = FakeRecognizer
        with patch.dict(sys.modules, {"sounddevice": BrokenSoundDevice("sounddevice"), "vosk": fake_vosk}), patch.dict(os.environ, {"KIRA_VOSK_MODEL": "model-folder"}):
            with self.assertRaisesRegex(RuntimeError, "Microphone listening failed"):
                self.ai.listen_once()
        self.assertFalse(self.ai.stop_event.is_set())

    def test_offline_listener_joins_recognized_and_final_text(self):
        class FakeRecognizer:
            def __init__(self, model, rate): pass
            def AcceptWaveform(self, audio): return True
            def Result(self): return json.dumps({"text": "hello kira"})
            def FinalResult(self): return json.dumps({"text": "how are you"})
        class FakeModel:
            def __init__(self, path): pass
        class FakeStream:
            def __init__(self, event, **kwargs): self.callback = kwargs["callback"]; self.event = event
            def __enter__(self):
                self.callback(b"audio", 1, None, None)
                self.event.set()
                return self
            def __exit__(self, *args): return False
        class FakeSoundDevice(types.ModuleType):
            def __init__(self, name, event): super().__init__(name); self.event = event
            CallbackStop = type("CallbackStop", (Exception,), {})
            def RawInputStream(self, **kwargs): return FakeStream(self.event, **kwargs)
        fake_vosk = types.ModuleType("vosk")
        fake_vosk.KaldiRecognizer = FakeRecognizer
        fake_vosk.Model = FakeModel
        with patch.dict(sys.modules, {"sounddevice": FakeSoundDevice("sounddevice", self.ai.stop_event), "vosk": fake_vosk}), patch.dict(os.environ, {"KIRA_VOSK_MODEL": "model-folder"}):
            self.assertEqual(self.ai.listen_once(), "hello kira how are you")

    def test_speech_output_calls_local_engine_and_selected_voice(self):
        engine = Mock()
        engine.getProperty.return_value = [types.SimpleNamespace(id="voice-id", name="Friendly Voice")]
        fake = types.ModuleType("pyttsx3")
        fake.init = Mock(return_value=engine)
        with patch.dict(sys.modules, {"pyttsx3": fake}), patch.dict(os.environ, {"KIRA_VOICE": "Friendly", "KIRA_PIPER_MODEL": ""}):
            self.ai.voice = "Friendly"
            self.ai.speak("Hello there")
        engine.setProperty.assert_called_once_with("voice", "voice-id")
        engine.say.assert_called_once_with("Hello there")
        engine.runAndWait.assert_called_once()

    def test_speech_engine_failure_is_visible_to_caller(self):
        fake = types.ModuleType("pyttsx3")
        fake.init = Mock(side_effect=RuntimeError("audio device unavailable"))
        with patch.dict(sys.modules, {"pyttsx3": fake}), patch.dict(os.environ, {"KIRA_PIPER_MODEL": ""}):
            with self.assertRaisesRegex(RuntimeError, "Speech output failed"):
                self.ai.speak("Hello")

    def test_piper_voice_is_loaded_and_played_from_temporary_wav(self):
        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory) / "voice.onnx"
            model_path.write_bytes(b"test")
            voice = Mock()
            def write_wav(text, target):
                target.setnchannels(1)
                target.setframerate(22050)
                target.setsampwidth(2)
                target.writeframes(b"\x00\x00" * 16)
            voice.synthesize_wav.side_effect = write_wav
            fake_piper = types.ModuleType("piper_tts")
            fake_piper.PiperVoice = types.SimpleNamespace(load=Mock(return_value=voice))
            fake_sound = types.ModuleType("winsound")
            fake_sound.SND_FILENAME = 0
            fake_sound.PlaySound = Mock()
            with patch.dict(sys.modules, {"piper_tts": fake_piper, "winsound": fake_sound}), patch.dict(os.environ, {"KIRA_PIPER_MODEL": str(model_path)}):
                self.ai.speak("Speak this response")
            voice.synthesize_wav.assert_called_once()
            fake_sound.PlaySound.assert_called_once()

    @patch("kira.assistant.subprocess.run")
    def test_windows_builtin_speech_fallback(self, run):
        run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        Assistant._speak_with_windows_sapi("Hello from KIRA")
        args, kwargs = run.call_args
        self.assertEqual(args[0][0], "powershell.exe")
        self.assertEqual(kwargs["env"]["KIRA_TTS_TEXT"], "Hello from KIRA")


if __name__ == "__main__":
    unittest.main()

