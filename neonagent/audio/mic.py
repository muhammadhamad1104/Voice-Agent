"""Microphone capture with sounddevice.

Provides both blocking and async (callback-based) capture.
Cross-platform (Windows/macOS/Linux) via PortAudio.
"""

from __future__ import annotations

import asyncio
import queue

import sounddevice as sd
import structlog

log = structlog.get_logger(__name__)

# Default audio params
SAMPLE_RATE = 16_000
CHANNELS = 1
BLOCK_DURATION_MS = 30  # ~30 ms frames for WebRTC VAD compatibility
BLOCK_SIZE = int(SAMPLE_RATE * BLOCK_DURATION_MS / 1000)


class MicrophoneStream:
    """Captures audio from the default input device and pushes frames to a queue."""

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        channels: int = CHANNELS,
        block_size: int = BLOCK_SIZE,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.block_size = block_size
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=200)
        self._stream: sd.RawInputStream | None = None
        self._running = False

    # -- sounddevice callback --------------------------------------------------

    def _callback(
        self, indata: bytes, frames: int,
        time_info: dict, status: sd.CallbackFlags,
    ) -> None:
        if status:
            log.warning("mic_callback_status", status=str(status))
        self._queue.put(bytes(indata))

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> None:
        if self._running:
            return
        self._stream = sd.RawInputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            blocksize=self.block_size,
            dtype="int16",
            callback=self._callback,
        )
        self._stream.start()
        self._running = True
        log.info("microphone_started", rate=self.sample_rate, block=self.block_size)

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
        self._running = False
        log.info("microphone_stopped")

    def read_frame(self, timeout: float = 1.0) -> bytes | None:
        """Blocking read of one audio frame."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    @property
    def is_running(self) -> bool:
        return self._running


class AsyncMicrophoneStream:
    """Async wrapper around MicrophoneStream for use in asyncio event loops."""

    def __init__(self, mic: MicrophoneStream | None = None) -> None:
        self._mic = mic or MicrophoneStream()
        self._loop: asyncio.AbstractEventLoop | None = None

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        await self._loop.run_in_executor(None, self._mic.start)

    async def stop(self) -> None:
        if self._loop:
            await self._loop.run_in_executor(None, self._mic.stop)

    async def read_frame(self) -> bytes | None:
        if self._loop is None:
            self._loop = asyncio.get_running_loop()
        return await self._loop.run_in_executor(None, self._mic.read_frame, 1.0)
