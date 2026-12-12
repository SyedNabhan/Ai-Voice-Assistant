from __future__ import annotations

import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from kira.assistant import Assistant
from kira.gui import KiraApp


class KiraGuiIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = KiraApp(self.root)
        self.app.ai = Assistant(Path(self.tmp.name) / "history.md")
        self.app.ai.speak = Mock()

    def tearDown(self):
        try:
            self.app.close()
        except tk.TclError:
            pass
        self.tmp.cleanup()

    def wait_for(self, predicate, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                self.root.update()
            except tk.TclError:
                break
            if predicate():
                return True
            time.sleep(0.01)
        return predicate()

    def test_layout_and_typed_help_command(self):
        self.root.deiconify()
        self.root.update()
        self.assertTrue(self.app.input.winfo_viewable())
        self.assertTrue(self.app.wake_button.winfo_viewable())
        self.assertTrue(self.app.history_button.winfo_viewable())
        footer = self.app.history_button.master
        self.assertLessEqual(footer.winfo_y() + footer.winfo_height(), self.root.winfo_height())
        self.app.input.insert(0, "help")
        self.app.send()
        self.assertTrue(self.wait_for(lambda: "local AI" in self.app.chat.get("1.0", "end")))
        self.assertIn("help", self.app.ai.memory.context())
        self.app.ai.speak.assert_called_once()

    def test_speech_output_failure_keeps_text_reply_available(self):
        self.app.ai.speak = Mock(side_effect=RuntimeError("audio unavailable"))
        self.app.input.insert(0, "help")
        self.app.send()
        self.assertTrue(self.wait_for(lambda: "SPEECH OUTPUT UNAVAILABLE" in self.app.status.get()))
        self.assertIn("local AI", self.app.chat.get("1.0", "end"))

    def test_wake_word_toggle_starts_and_stops_listener(self):
        with patch.object(self.app.ai, "start_wake_listener") as start, patch.object(self.app.ai, "stop_wake_listener") as stop:
            self.app.toggle_wake_word()
            self.assertTrue(self.app.wake_enabled)
            self.assertEqual(self.app.wake_button.cget("text"), "DISABLE WAKE WORD")
            start.assert_called_once()
            self.app.toggle_wake_word()
            self.assertFalse(self.app.wake_enabled)
            self.assertEqual(self.app.wake_button.cget("text"), "ENABLE WAKE WORD")
            stop.assert_called_once()

    def test_voice_transcript_is_shown_then_submitted_to_the_assistant(self):
        self.app.ai.respond = Mock(return_value="Yes, I can hear you.")
        self.app.events.put(("voice_heard", "kira can you hear me"))
        self.app.events.put(("voice_command", "Can you hear me?"))
        self.assertTrue(self.wait_for(lambda: "Yes, I can hear you." in self.app.chat.get("1.0", "end")))
        self.assertEqual(self.app.ai.respond.call_args.args[0], "Can you hear me?")

    def test_clear_memory_button_handler_clears_local_history(self):
        self.app.ai.memory.add("You", "remove this fact")
        with patch("kira.gui.messagebox.askyesno", return_value=True):
            self.app.clear_memory()
        self.assertNotIn("remove this fact", self.app.ai.memory.context())
        self.assertIn("Local conversation memory cleared", self.app.chat.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
