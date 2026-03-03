"""Transcription engine abstraction.

Primary: OpenAI Whisper (local, via faster-whisper or whisper.cpp).
Fallback: Groq Whisper API if local model unavailable.

Both conform to the same Transcriber interface.
"""

from __future__ import annotations

import abc
import io
import tempfile
import wave
from pathlib import Path
from typing import Any

import httpx
import structlog

from neonagent.core.settings import settings

log = structlog.get_logger(__name__)


class Transcriber(abc.ABC):
    """Abstract transcription interface."""

    @abc.abstractmethod
    async def transcribe(self, audio_bytes: bytes, sample_rate: int = 16_000) -> str:
        """Transcribe raw int16 PCM audio → text."""


# ── Local Whisper (via faster-whisper) ──────────────────────────────────────


class LocalWhisperTranscriber(Transcriber):
    """Uses faster-whisper for local, offline transcription."""

    def __init__(self, model_size: str | None = None) -> None:
        self.model_size = model_size or settings.whisper_model
        self._model: Any = None

    def _ensure_model(self) -> Any:
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
                self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
                log.info("whisper_model_loaded", size=self.model_size)
            except ImportError:
                raise RuntimeError(
                    "faster-whisper not installed. "
                    "Install with: pip install faster-whisper"
                )
        return self._model

    async def transcribe(self, audio_bytes: bytes, sample_rate: int = 16_000) -> str:
        import asyncio
        model = self._ensure_model()

        def _run() -> str:
            # Write to temp WAV
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                tmp_path = f.name
                with wave.open(f, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)  # int16
                    wf.setframerate(sample_rate)
                    wf.writeframes(audio_bytes)
            segments, _ = model.transcribe(tmp_path, language="en")
            text = " ".join(seg.text for seg in segments).strip()
            Path(tmp_path).unlink(missing_ok=True)
            return text

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _run)


# ── Groq Whisper API ────────────────────────────────────────────────────────


class GroqWhisperTranscriber(Transcriber):
    """Groq-hosted Whisper API transcription."""

    URL = "https://api.groq.com/openai/v1/audio/transcriptions"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or settings.groq_api_key

    async def transcribe(self, audio_bytes: bytes, sample_rate: int = 16_000) -> str:
        # Build WAV in memory
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(audio_bytes)
        wav_bytes = buf.getvalue()

        headers = {"Authorization": f"Bearer {self.api_key}"}
        files = {"file": ("audio.wav", wav_bytes, "audio/wav")}
        data = {"model": "whisper-large-v3", "language": "en"}

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(self.URL, headers=headers, files=files, data=data)
            resp.raise_for_status()
            return resp.json().get("text", "").strip()


# ── Factory ──────────────────────────────────────────────────────────────────


def create_transcriber() -> Transcriber:
    """Create the best available transcriber."""
    try:
        return LocalWhisperTranscriber()
    except Exception:
        log.warning("local_whisper_unavailable, falling back to Groq API")
        return GroqWhisperTranscriber()
