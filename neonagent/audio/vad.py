"""Voice Activity Detection using WebRTC VAD.

Segments continuous audio into speech chunks for transcription.
"""

from __future__ import annotations

import collections

import structlog
import webrtcvad

log = structlog.get_logger(__name__)


class VADDetector:
    """Buffers audio frames and yields speech segments."""

    def __init__(
        self,
        aggressiveness: int = 2,
        sample_rate: int = 16_000,
        frame_duration_ms: int = 30,
        padding_frames: int = 15,
        speech_ratio: float = 0.75,
        silence_ratio: float = 0.75,
    ) -> None:
        """
        Args:
            aggressiveness: VAD aggressiveness (0-3, higher = more aggressive filtering).
            sample_rate: Must be 8000, 16000, 32000, or 48000.
            frame_duration_ms: Must be 10, 20, or 30.
            padding_frames: Number of frames to ring-buffer for speech boundary detection.
            speech_ratio: Ratio of voiced frames to trigger speech start.
            silence_ratio: Ratio of unvoiced frames to trigger speech end.
        """
        self.vad = webrtcvad.Vad(aggressiveness)
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.padding_frames = padding_frames
        self.speech_ratio = speech_ratio
        self.silence_ratio = silence_ratio
        self._ring_buffer: collections.deque[tuple[bytes, bool]] = collections.deque(
            maxlen=padding_frames
        )
        self._triggered = False
        self._voiced_frames: list[bytes] = []

    def is_speech(self, frame: bytes) -> bool:
        """Check if a single frame contains speech."""
        try:
            return self.vad.is_speech(frame, self.sample_rate)
        except Exception:
            return False

    def process_frame(self, frame: bytes) -> bytes | None:
        """Feed a single frame; returns a complete speech segment
        (bytes) when detected, else None."""
        voiced = self.is_speech(frame)

        if not self._triggered:
            self._ring_buffer.append((frame, voiced))
            num_voiced = sum(1 for _, v in self._ring_buffer if v)
            if num_voiced > self.speech_ratio * self._ring_buffer.maxlen:
                self._triggered = True
                self._voiced_frames = [f for f, _ in self._ring_buffer]
                self._ring_buffer.clear()
                log.debug("vad_speech_start")
            return None

        # We are inside a speech segment
        self._voiced_frames.append(frame)
        self._ring_buffer.append((frame, voiced))
        num_unvoiced = sum(1 for _, v in self._ring_buffer if not v)

        if num_unvoiced > self.silence_ratio * self._ring_buffer.maxlen:
            # Speech segment complete
            segment = b"".join(self._voiced_frames)
            self._reset()
            log.debug("vad_speech_end", segment_bytes=len(segment))
            return segment

        return None

    def _reset(self) -> None:
        self._triggered = False
        self._ring_buffer.clear()
        self._voiced_frames.clear()

    def reset(self) -> None:
        """Public reset for restarting detection."""
        self._reset()
