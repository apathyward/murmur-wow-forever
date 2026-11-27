from __future__ import annotations

import re
import threading
import time

import numpy as np

from .util import log

SAMPLE_RATE = 16_000


class Recorder:
    """Opens the microphone only while a recording is in progress."""

    def __init__(self, device: str = ""):
        self.device = int(device) if device.isdigit() else (device or None)
        self._chunks: list[np.ndarray] = []
        self._stream = None
        self._lock = threading.Lock()

    def start(self) -> None:
        import sounddevice as sd

        self._chunks = []
        self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                      device=self.device, blocksize=1024, callback=self._callback)
        self._stream.start()

    def _callback(self, indata, frames, time_info, status) -> None:
        if status:
            log(f"Audio status: {status}")
        with self._lock:
            self._chunks.append(indata[:, 0].copy())

    def stop(self) -> np.ndarray:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        with self._lock:
            audio = np.concatenate(self._chunks) if self._chunks else np.zeros(0, dtype="float32")
            self._chunks = []
        return audio


class Transcriber:
    def __init__(self, cfg):
        self.cfg = cfg
        self.model = None

    def load(self) -> None:
        from faster_whisper import WhisperModel

        t0 = time.monotonic()
        log(f"Loading Whisper model '{self.cfg.model}' ({self.cfg.device}/{self.cfg.compute_type}); "
            "the first run downloads it")
        self.model = WhisperModel(self.cfg.model, device=self.cfg.device, compute_type=self.cfg.compute_type)
        log(f"Model ready in {time.monotonic() - t0:.1f}s")

    def transcribe(self, audio: np.ndarray) -> str:
        if self.model is None or audio.size < SAMPLE_RATE // 4:
            return ""
        segments, _info = self.model.transcribe(
            audio, language=self.cfg.language or None, beam_size=1, best_of=1,
            vad_filter=True, condition_on_previous_text=False, without_timestamps=True,
            initial_prompt=self.cfg.prompt or None)
        text = " ".join(s.text.strip() for s in segments)
        return re.sub(r"\s+", " ", text).strip()
