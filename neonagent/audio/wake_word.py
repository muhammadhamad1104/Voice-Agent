"""Simple wake-word detection using energy + keyword matching.

This is a lightweight approach.  For production, swap in a proper
wake-word engine (Porcupine, openWakeWord, etc.) behind this same interface.
"""

from __future__ import annotations

import numpy as np
import structlog

log = structlog.get_logger(__name__)

DEFAULT_WAKE_WORDS = ["hey neon", "neon", "hey agent"]


class WakeWordDetector:
    """Detect a wake-word in transcribed text (post-STT approach).

    This is intentionally simple – the agent transcribes background audio
    in small chunks and looks for the trigger phrase.  Replace with a
    dedicated model for lower-latency, pre-STT detection.
    """

    def __init__(self, wake_words: list[str] | None = None) -> None:
        self.wake_words = [w.lower() for w in (wake_words or DEFAULT_WAKE_WORDS)]

    def detect(self, transcript: str) -> bool:
        """Return True if any wake word appears in *transcript*."""
        text = transcript.lower().strip()
        for ww in self.wake_words:
            if ww in text:
                log.info("wake_word_detected", word=ww)
                return True
        return False


class EnergyWakeDetector:
    """Pre-STT energy gate – skip STT if audio is below an energy threshold."""

    def __init__(self, threshold: float = 500.0) -> None:
        self.threshold = threshold

    def above_threshold(self, pcm_bytes: bytes) -> bool:
        """True if the RMS energy of int16 PCM exceeds threshold."""
        audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
        rms = np.sqrt(np.mean(audio**2))
        return float(rms) > self.threshold
