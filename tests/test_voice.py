from __future__ import annotations

import unittest

from kira.voice import rms_level, wake_prefix


class WakeWordTests(unittest.TestCase):
    def test_accepts_kira_and_recognizer_variants(self):
        for name in ("kira", "kiro", "kiera", "keira", "kyra", "kiara"):
            with self.subTest(name=name):
                self.assertEqual(wake_prefix({"text": name}), (1, 0.55))

    def test_accepts_hey_and_hello_wake_phrases_with_word_timing(self):
        for greeting in ("hey", "hello"):
            with self.subTest(greeting=greeting):
                found = wake_prefix({"text": f"{greeting} kiro tell me a joke", "result": [
                    {"word": greeting, "end": 0.24}, {"word": "kiro", "end": 0.68},
                    {"word": "tell", "end": 0.91},
                ]})
                self.assertEqual(found, (2, 0.68))

    def test_wake_phrase_must_start_the_utterance(self):
        self.assertIsNone(wake_prefix({"text": "please call Kira"}))

    def test_rms_level_distinguishes_silence_from_speech(self):
        self.assertEqual(rms_level(b"\x00\x00" * 100), 0)
        self.assertGreater(rms_level(b"\xff\x1f" * 100), 1000)


if __name__ == "__main__":
    unittest.main()
