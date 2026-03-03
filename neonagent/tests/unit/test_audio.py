"""Unit tests for VAD and wake-word."""

from __future__ import annotations

import numpy as np

from neonagent.audio.vad import VADDetector
from neonagent.audio.wake_word import EnergyWakeDetector, WakeWordDetector


class TestVADDetector:
    """Tests for the VAD."""

    def test_silence_no_segment(self) -> None:
        vad = VADDetector(aggressiveness=3)
        # Feed 50 frames of silence – should not trigger
        silence = b"\x00" * 960  # 30ms at 16kHz, 16-bit mono
        for _ in range(50):
            result = vad.process_frame(silence)
        assert result is None

    def test_reset(self) -> None:
        vad = VADDetector()
        vad.reset()
        # Should not raise
        assert not vad._triggered


class TestWakeWordDetector:
    """Tests for keyword-based wake-word detection."""

    def test_detect_default_wake_word(self) -> None:
        detector = WakeWordDetector()
        assert detector.detect("Hey Neon, what's the time?")
        assert detector.detect("neon open notepad")

    def test_no_false_positive(self) -> None:
        detector = WakeWordDetector()
        assert not detector.detect("Hello, how are you?")
        assert not detector.detect("Open the calculator please")

    def test_custom_wake_words(self) -> None:
        detector = WakeWordDetector(wake_words=["jarvis", "computer"])
        assert detector.detect("Jarvis, play music")
        assert not detector.detect("Hey Neon, play music")


class TestEnergyWakeDetector:
    """Tests for energy-based pre-STT gating."""

    def test_silence_below_threshold(self) -> None:
        detector = EnergyWakeDetector(threshold=500)
        silence = np.zeros(480, dtype=np.int16).tobytes()
        assert not detector.above_threshold(silence)

    def test_loud_above_threshold(self) -> None:
        detector = EnergyWakeDetector(threshold=500)
        loud = (np.ones(480, dtype=np.int16) * 5000).tobytes()
        assert detector.above_threshold(loud)
