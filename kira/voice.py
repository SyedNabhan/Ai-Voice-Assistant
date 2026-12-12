"""Local wake-word detection and silence-ended command capture."""
from __future__ import annotations

import array
import json
import math
import os
import queue
import re
import time
from pathlib import Path
from typing import Callable


WAKE_ALIASES = {"kira", "kiro", "kiera", "keira", "kyra", "kiara"}


def wake_prefix(result: dict) -> tuple[int, float] | None:
    """Return wake-word token count and audio end time if an utterance starts with Kira."""
    words = result.get("result") or []
    tokens = [str(item.get("word", "")).casefold().strip(".,!?;:") for item in words]
    if not tokens:
        tokens = re.sub(r"[^a-z\s]", "", result.get("text", "").casefold()).split()
    prefix = 0
    if len(tokens) >= 2 and tokens[0] in {"hey", "hello"} and tokens[1] in WAKE_ALIASES:
        prefix = 2
    elif tokens and tokens[0] in WAKE_ALIASES:
        prefix = 1
    if not prefix:
        return None

    if words and len(words) >= prefix:
        end_time = float(words[prefix - 1].get("end", 0.0))
    else:
        end_time = 0.9 if prefix == 2 else 0.55
    return prefix, end_time


def rms_level(pcm: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if not samples:
        return 0.0
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples))


class WakeWordListener:
    """Vosk watches for Kira; Whisper transcribes one utterance after silence."""

    def __init__(self, model_path: Path):
        self.model_path = model_path
        self.threshold = float(os.getenv("KIRA_VAD_THRESHOLD", "120"))
        self.silence_seconds = max(0.3, int(os.getenv("KIRA_SILENCE_MS", "650")) / 1000)
        self.max_utterance_seconds = max(5, int(os.getenv("KIRA_MAX_UTTERANCE_SECONDS", "18")))
        self.wake_arm_seconds = max(3, int(os.getenv("KIRA_WAKE_ARM_SECONDS", "8")))

    def run(
        self,
        stop_event,
        emit: Callable[[str, str], None],
        transcribe: Callable[[bytes], str],
    ) -> None:
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model
        except ImportError as exc:
            raise RuntimeError("Wake-word input needs vosk and sounddevice. Run scripts/setup-local.ps1.") from exc
        if not self.model_path.is_dir():
            raise RuntimeError(f"Wake-word model not found at {self.model_path}. Run scripts/setup-local.ps1.")

        model = Model(str(self.model_path))
        audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=80)

        def callback(indata, frames, timing, status):
            if stop_event.is_set():
                raise sd.CallbackStop
            chunk = bytes(indata)
            try:
                audio_queue.put_nowait(chunk)
            except queue.Full:
                try:
                    audio_queue.get_nowait()
                    audio_queue.put_nowait(chunk)
                except (queue.Empty, queue.Full):
                    pass

        armed_until = 0.0
        utterance: list[bytes] = []
        speech_started = False
        noise_floor = 40.0
        silence = 0.0
        duration = 0.0
        block_seconds = 0.2

        def process_utterance(pcm: bytes) -> None:
            nonlocal armed_until
            recognizer = KaldiRecognizer(model, 16000)
            recognizer.SetWords(True)
            recognizer.AcceptWaveform(pcm)
            result = json.loads(recognizer.FinalResult())
            recognized = result.get("text", "").strip()
            now = time.monotonic()
            if recognized:
                emit("voice_heard", recognized)

            if armed_until and now <= armed_until:
                armed_until = 0.0
                emit("transcribing", "TRANSCRIBING YOUR REQUEST…")
                command = transcribe(pcm)
                if command:
                    emit("voice_command", command)
                else:
                    emit("wake_ready", 'WAKE WORD ACTIVE · SAY “KIRA”')
                return
            armed_until = 0.0

            wake = wake_prefix(result)
            if not wake:
                emit("wake_ready", 'WAKE WORD ACTIVE · SAY “KIRA”')
                return

            prefix_count, end_time = wake
            emit("wake_heard", "KIRA HEARD · LISTENING FOR YOUR REQUEST")
            cut = max(0, int((end_time + 0.06) * 16000 * 2))
            command_audio = pcm[cut:]
            if len(command_audio) >= int(0.22 * 16000 * 2):
                emit("transcribing", "TRANSCRIBING YOUR REQUEST…")
                command = transcribe(command_audio)
                if command:
                    emit("voice_command", command)
                    return
            armed_until = time.monotonic() + self.wake_arm_seconds
            emit("wake_armed", "WAKE WORD HEARD · SAY YOUR REQUEST")

        try:
            with sd.RawInputStream(
                samplerate=16000, blocksize=3200, dtype="int16", channels=1,
                callback=callback,
            ):
                emit("wake_ready", 'WAKE WORD ACTIVE · SAY “KIRA”')
                while not stop_event.is_set():
                    if armed_until and time.monotonic() > armed_until:
                        armed_until = 0.0
                        emit("wake_ready", 'WAKE WORD ACTIVE · SAY “KIRA”')
                    try:
                        chunk = audio_queue.get(timeout=0.15)
                    except queue.Empty:
                        continue
                    level = rms_level(chunk)
                    chunk_seconds = len(chunk) / 32000.0
                    if not speech_started:
                        threshold = max(self.threshold, noise_floor * 2.5)
                        if level < threshold:
                            noise_floor = noise_floor * 0.98 + level * 0.02
                            continue
                        speech_started = True
                        utterance = [chunk]
                        silence = 0.0
                        duration = chunk_seconds
                        continue

                    utterance.append(chunk)
                    duration += chunk_seconds
                    silence = silence + chunk_seconds if level < self.threshold else 0.0
                    if silence >= self.silence_seconds or duration >= self.max_utterance_seconds:
                        process_utterance(b"".join(utterance))
                        utterance = []
                        speech_started = False
                        silence = 0.0
                        duration = 0.0
        except Exception as exc:
            if not stop_event.is_set():
                raise RuntimeError(f"Wake-word microphone failed: {exc}") from exc
