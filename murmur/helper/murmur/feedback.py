"""Sounds and desktop notifications, so a terminal isn't needed to see what's happening."""
from __future__ import annotations

import shutil
import subprocess

from .util import log


def _tone(freq: float, seconds: float = 0.08, volume: float = 0.2):
    import numpy as np

    t = np.linspace(0, seconds, int(44_100 * seconds), endpoint=False)
    env = np.minimum(1.0, np.minimum(t / 0.01, (seconds - t) / 0.02))
    return (volume * env * np.sin(2 * np.pi * freq * t)).astype("float32")


class Feedback:
    def __init__(self, sounds: bool, notify: str):
        self.sounds, self.notify = sounds, notify
        self._tones = None
        self._notify_send = shutil.which("notify-send")

    def _play(self, name: str) -> None:
        if not self.sounds:
            return
        try:
            import numpy as np
            import sounddevice as sd

            if self._tones is None:
                self._tones = {"start": _tone(880), "stop": np.concatenate([_tone(660), _tone(440)]),
                               "error": _tone(220, 0.2)}
            sd.play(self._tones[name], 44_100)
        except Exception as e:  # a beep must never break the flow
            log(f"Sound failed: {e}")

    def _notify(self, title: str, body: str) -> None:
        if self._notify_send:
            try:
                subprocess.Popen([self._notify_send, "-a", "Murmur", "-t", "3500", "-u", "low", title, body],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def start(self) -> None:
        self._play("start")

    def stop(self) -> None:
        self._play("stop")

    def error(self, message: str) -> None:
        log(message)
        self._play("error")
        if self.notify in ("errors", "all"):
            self._notify("Murmur", message)

    def sent(self, text: str) -> None:
        if self.notify == "all":
            self._notify("Murmur sent", text)

    def info(self, message: str) -> None:
        log(message)
        if self.notify == "all":
            self._notify("Murmur", message)
