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
            self.root.destroy()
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
        self.assertTrue(self.app.listen_button.winfo_viewable())
        self.assertTrue(self.app.history_button.winfo_viewable())
        footer = self.app.history_button.master
        self.assertLessEqual(footer.winfo_y() + footer.winfo_height(), self.root.winfo_height())
        self.app.input.insert(0, "help")
        self.app.send()
        self.assertTrue(self.wait_for(lambda: "I can tell the time" in self.app.chat.get("1.0", "end")))
        self.assertIn("help", self.app.ai.memory.context())
        self.app.ai.speak.assert_called_once()

    def test_speech_output_failure_keeps_text_reply_available(self):
        self.app.ai.speak = Mock(side_effect=RuntimeError("audio unavailable"))
        self.app.input.insert(0, "help")
        self.app.send()
        self.assertTrue(self.wait_for(lambda: "SPEECH OUTPUT UNAVAILABLE" in self.app.status.get()))
        self.assertIn("I can tell the time", self.app.chat.get("1.0", "end"))

    def test_microphone_configuration_problem_is_shown_and_button_resets(self):
        with patch.dict(os.environ, {"KIRA_VOSK_MODEL": ""}), patch("kira.gui.messagebox.showinfo") as showinfo:
            self.app.toggle_voice()
            self.assertTrue(self.wait_for(lambda: showinfo.called))
        self.assertIn("KIRA_VOSK_MODEL", showinfo.call_args.args[1])
        self.assertFalse(self.app.listening)
        self.assertEqual(self.app.listen_button.cget("text"), "🎙 LISTEN")

    def test_clear_memory_button_handler_clears_local_history(self):
        self.app.ai.memory.add("You", "remove this fact")
        with patch("kira.gui.messagebox.askyesno", return_value=True):
            self.app.clear_memory()
        self.assertNotIn("remove this fact", self.app.ai.memory.context())
        self.assertIn("Local conversation memory cleared", self.app.chat.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
