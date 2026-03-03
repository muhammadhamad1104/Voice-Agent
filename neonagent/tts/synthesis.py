"""Speech synthesis abstraction.

Engines:
  • pyttsx3 – fully offline, uses OS SAPI5 (Windows) / NSSpeechSynthesizer (macOS).
  • edge-tts – semi-online, high quality Microsoft Edge neural voices.
"""

from __future__ import annotations

import abc
import asyncio
import tempfile
from pathlib import Path
from typing import Any

import structlog

from neonagent.core.settings import settings

log = structlog.get_logger(__name__)


class TTSEngine(abc.ABC):
    """Abstract TTS interface."""

    @abc.abstractmethod
    async def speak(self, text: str) -> None:
        """Speak *text* through the default audio output."""

    @abc.abstractmethod
    async def synthesize(self, text: str) -> bytes:
        """Return WAV/MP3 bytes for *text*."""


# ── Pyttsx3 (offline) ───────────────────────────────────────────────────────


class Pyttsx3Engine(TTSEngine):
    """Offline TTS using pyttsx3 + system voices."""

    def __init__(self, rate: int = 175) -> None:
        self.rate = rate

    def _get_engine(self) -> Any:
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", self.rate)
        return engine

    async def speak(self, text: str) -> None:
        loop = asyncio.get_running_loop()

        def _run() -> None:
            engine = self._get_engine()
            engine.say(text)
            engine.runAndWait()

        await loop.run_in_executor(None, _run)

    async def synthesize(self, text: str) -> bytes:
        loop = asyncio.get_running_loop()

        def _run() -> bytes:
            engine = self._get_engine()
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                tmp_path = f.name
            engine.save_to_file(text, tmp_path)
            engine.runAndWait()
            data = Path(tmp_path).read_bytes()
            Path(tmp_path).unlink(missing_ok=True)
            return data

        return await loop.run_in_executor(None, _run)


# ── Edge-TTS (semi-online, neural) ──────────────────────────────────────────


class EdgeTTSEngine(TTSEngine):
    """High-quality neural TTS via edge-tts library."""

    def __init__(self, voice: str = "en-US-GuyNeural") -> None:
        self.voice = voice

    async def speak(self, text: str) -> None:
        audio = await self.synthesize(text)
        # Play via sounddevice
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._play_bytes, audio)

    async def synthesize(self, text: str) -> bytes:
        import edge_tts
        communicate = edge_tts.Communicate(text, self.voice)
        chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    @staticmethod
    def _play_bytes(data: bytes) -> None:
        import io

        import sounddevice as sd
        import soundfile as sf
        with io.BytesIO(data) as buf:
            audio_arr, sr = sf.read(buf)
            sd.play(audio_arr, sr)
            sd.wait()


# ── Factory ──────────────────────────────────────────────────────────────────


def create_tts_engine() -> TTSEngine:
    """Create the TTS engine from settings."""
    if settings.tts_engine == "edge-tts":
        return EdgeTTSEngine()
    return Pyttsx3Engine()
