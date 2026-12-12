from __future__ import annotations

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

    def test_model_context_filters_deprecated_ollama_answers_but_keeps_user_history(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = Memory(Path(directory) / "history.md")
            memory.add("You", "Which model do you use?")
            memory.add("KIRA", "Install Ollama and set KIRA_OLLAMA_MODEL in .env.")
            memory.add("You", "I prefer concise answers.")
            memory.add("KIRA", "Syed Nabhan won the World Cup for Pakistan.")
            context = memory.context_for_model()
            self.assertIn("Which model do you use?", context)
            self.assertIn("I prefer concise answers.", context)
            self.assertNotIn("KIRA_OLLAMA_MODEL", context)

    def test_query_context_never_uses_old_assistant_answers_as_facts(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = Memory(Path(directory) / "history.md")
            memory.add("You", "Who won the 2002 World Cup?")
            memory.add("KIRA", "Syed Nabhan won the 2002 World Cup.")
            context = memory.context_for_query("who won the 2002 world cup")
            self.assertIn("Who won the 2002 World Cup?", context)
            self.assertNotIn("Syed Nabhan", context)

    def test_query_context_keeps_related_older_facts_and_recent_turns(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = Memory(Path(directory) / "history.md")
            memory.add("You", "Remember that my favorite color is blue")
            memory.add("KIRA", "I'll remember that your favorite color is blue.")
            memory.add("You", "Let's talk about music")
            memory.add("KIRA", "Sure, what kind of music do you enjoy?")
            context = memory.context_for_query("What is my favorite color?")
            self.assertIn("favorite color is blue", context)
            self.assertIn("music", context)

    def test_chat_context_keeps_only_recent_turns_from_current_session(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = Memory(Path(directory) / "history.md")
            memory.add("You", "Old question from yesterday")
            memory.add("KIRA", "Old incorrect answer")
            memory.begin_session()
            memory.add("You", "I am planning a trip to Rome")
            memory.add("KIRA", "How many days will you be there?")
            context = memory.current_session_context()
            self.assertIn("planning a trip to Rome", context)
            self.assertIn("How many days", context)
            self.assertNotIn("Old incorrect answer", context)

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

    def test_known_world_cup_winner_uses_curated_fact_instead_of_model_guess(self):
        self.ai.llm.chat = Mock(side_effect=AssertionError("curated tournament fact should be used"))
        self.assertEqual(
            self.ai.respond("Who won the 2002 FIFA World Cup?"),
            "Brazil won the 2002 FIFA World Cup.",
        )
        self.ai.llm.chat.assert_not_called()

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

    def test_missing_local_llm_gives_setup_instructions(self):
        self.ai.llm.chat = Mock(side_effect=RuntimeError("Qwen model missing; run setup-local.ps1"))
        self.assertIn("run setup-local.ps1", self.ai.respond("tell me a joke"))

    def test_clear_memory_deletes_old_context(self):
        self.ai.memory.add("You", "private remembered phrase")
        self.assertIn("private remembered phrase", self.ai.memory.context())
        self.assertEqual(self.ai.respond("clear memory"), "Local conversation memory cleared.")
        self.assertNotIn("private remembered phrase", self.ai.memory.context())

    def test_local_model_success_receives_recent_context(self):
        self.ai.memory.add("You", "remember my favorite color is blue")
        self.ai.llm.chat = Mock(return_value="Your favorite color is blue.")
        answer = self.ai.respond("What is my favorite color?")
        self.assertEqual(answer, "Your favorite color is blue.")
        messages = self.ai.llm.chat.call_args.args[0]
        self.assertIn("favorite color is blue", messages[1]["content"])
        self.assertIn("configured answer model", messages[0]["content"])

    def test_cloud_provider_is_used_only_when_selected(self):
        self.ai.llm_provider = "openai"
        self.ai.cloud_llm.chat = Mock(return_value="A specific cloud answer.")
        self.ai.llm.chat = Mock(side_effect=AssertionError("local model must not be called"))
        self.assertEqual(self.ai.respond("Explain photosynthesis"), "A specific cloud answer.")
        self.ai.cloud_llm.chat.assert_called_once()
        self.ai.llm.chat.assert_not_called()

    def test_model_identity_question_uses_runtime_configuration(self):
        self.ai.llm.chat = Mock(side_effect=AssertionError("identity must come from config"))
        answer = self.ai.respond("Which model do you use?")
        self.assertIn("Qwen3.5 4B Q4_K_M", answer)
        self.assertIn("llama.cpp", answer)
        self.assertIn("does not use Ollama", answer)
        self.ai.llm.chat.assert_not_called()

    def test_local_model_unavailable_is_graceful(self):
        self.ai.llm.chat = Mock(side_effect=RuntimeError("server not ready"))
        self.assertIn("couldn't run KIRA's local Qwen", self.ai.respond("hello"))

    def test_voice_without_model_gives_setup_instructions(self):
        with patch.dict(os.environ, {"KIRA_WHISPER_MODEL": ""}):
            with self.assertRaisesRegex(RuntimeError, "KIRA_WHISPER_MODEL"):
                self.ai.listen_once()

    def test_voice_missing_packages_gives_install_instructions(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"KIRA_WHISPER_MODEL": directory}), patch.dict(sys.modules, {"faster_whisper": None}):
            with self.assertRaisesRegex(RuntimeError, "requirements-voice.txt"):
                self.ai._listen_whisper(Path(directory))

    def test_voice_invalid_model_path_is_explained(self):
        with patch.dict(os.environ, {"KIRA_WHISPER_MODEL": "missing-model"}):
            with self.assertRaisesRegex(RuntimeError, "Whisper model not found"):
                self.ai.listen_once()

    def test_microphone_device_failure_is_explained_and_stop_state_resets(self):
        class FakeModel:
            def __init__(self, path): pass
        class BrokenSoundDevice(types.ModuleType):
            CallbackStop = type("CallbackStop", (Exception,), {})
            def RawInputStream(self, **kwargs): raise OSError("no input device")
        fake_whisper = types.ModuleType("faster_whisper")
        fake_whisper.WhisperModel = Mock(return_value=Mock())
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {"sounddevice": BrokenSoundDevice("sounddevice"), "faster_whisper": fake_whisper}), patch.dict(os.environ, {"KIRA_WHISPER_MODEL": directory}):
            with self.assertRaisesRegex(RuntimeError, "Whisper microphone recognition failed"):
                self.ai.listen_once()
        self.assertFalse(self.ai.stop_event.is_set())

    def test_offline_listener_joins_recognized_and_final_text(self):
        class FakeModel:
            def __init__(self, *args, **kwargs): pass
            def transcribe(self, *args, **kwargs):
                return iter([types.SimpleNamespace(text="hello KIRA")]), types.SimpleNamespace(language="en")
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
        fake_whisper = types.ModuleType("faster_whisper")
        fake_whisper.WhisperModel = FakeModel
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {"sounddevice": FakeSoundDevice("sounddevice", self.ai.stop_event), "faster_whisper": fake_whisper}), patch.dict(os.environ, {"KIRA_WHISPER_MODEL": directory}):
            self.assertEqual(self.ai.listen_once(), "hello KIRA")

    def test_speech_output_calls_local_engine_and_selected_voice(self):
        engine = Mock()
        engine.getProperty.return_value = [types.SimpleNamespace(id="voice-id", name="Friendly Voice")]
        fake = types.ModuleType("pyttsx3")
        fake.init = Mock(return_value=engine)
        with patch.dict(sys.modules, {"pyttsx3": fake}), patch.dict(os.environ, {"KIRA_VOICE": "Friendly", "KIRA_PIPER_MODEL": "", "KIRA_KOKORO_MODEL": "", "KIRA_KOKORO_VOICES": ""}):
            self.ai.voice = "Friendly"
            self.ai.speak("Hello there")
        engine.setProperty.assert_called_once_with("voice", "voice-id")
        engine.say.assert_called_once_with("Hello there")
        engine.runAndWait.assert_called_once()

    def test_speech_engine_failure_is_visible_to_caller(self):
        fake = types.ModuleType("pyttsx3")
        fake.init = Mock(side_effect=RuntimeError("audio device unavailable"))
        with patch.dict(sys.modules, {"pyttsx3": fake}), patch.dict(os.environ, {"KIRA_PIPER_MODEL": "", "KIRA_KOKORO_MODEL": "", "KIRA_KOKORO_VOICES": ""}):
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
            with patch.dict(sys.modules, {"piper_tts": fake_piper, "winsound": fake_sound}), patch.dict(os.environ, {"KIRA_PIPER_MODEL": str(model_path), "KIRA_KOKORO_MODEL": "", "KIRA_KOKORO_VOICES": ""}):
                self.ai.speak("Speak this response")
            voice.synthesize_wav.assert_called_once()
            fake_sound.PlaySound.assert_called_once()

    def test_kokoro_voice_is_preferred_and_played_from_temporary_wav(self):
        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory) / "kokoro.onnx"
            voices_path = Path(directory) / "voices.bin"
            model_path.write_bytes(b"model")
            voices_path.write_bytes(b"voices")
            voice = Mock()
            voice.create.return_value = ([0.0, 0.1, -0.1], 24000)
            fake_kokoro = types.ModuleType("kokoro_onnx")
            fake_kokoro.Kokoro = Mock(return_value=voice)
            fake_soundfile = types.ModuleType("soundfile")
            fake_soundfile.write = Mock()
            fake_winsound = types.ModuleType("winsound")
            fake_winsound.SND_FILENAME = 0
            fake_winsound.PlaySound = Mock()
            with patch.dict(sys.modules, {
                "kokoro_onnx": fake_kokoro, "soundfile": fake_soundfile,
                "winsound": fake_winsound,
            }), patch.dict(os.environ, {
                "KIRA_KOKORO_MODEL": str(model_path),
                "KIRA_KOKORO_VOICES": str(voices_path),
                "KIRA_TTS_VOICE": "af_sarah",
            }):
                self.ai.speak("A natural spoken reply")
            fake_kokoro.Kokoro.assert_called_once_with(str(model_path), str(voices_path))
            voice.create.assert_called_once()
            self.assertEqual(voice.create.call_args.kwargs["voice"], "af_sarah")
            fake_soundfile.write.assert_called_once()
            fake_winsound.PlaySound.assert_called_once()

    @patch("kira.assistant.subprocess.run")
    def test_windows_builtin_speech_fallback(self, run):
        run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        Assistant._speak_with_windows_sapi("Hello from KIRA")
        args, kwargs = run.call_args
        self.assertEqual(args[0][0], "powershell.exe")
        self.assertEqual(kwargs["env"]["KIRA_TTS_TEXT"], "Hello from KIRA")


if __name__ == "__main__":
    unittest.main()
