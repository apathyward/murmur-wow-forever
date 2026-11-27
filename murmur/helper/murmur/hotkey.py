"""Push-to-talk key handling.

PushToTalk is pure logic (no pynput) so it can be tested; KeyTrigger feeds it
real key events from a global pynput listener.
"""
from __future__ import annotations

import threading
from typing import Callable


class PushToTalk:
    """Turns raw key down/up events into start/stop calls.

    hold mode:   down -> start, up -> (after `tail` seconds) stop
    toggle mode: down -> start, next down -> stop

    X11 can report auto-repeat as an up immediately followed by a down. An up that
    is followed by a down within `debounce` seconds is therefore ignored, and a new
    press during the release tail simply continues the same recording.
    """

    def __init__(self, mode: str, on_start: Callable[[], None], on_stop: Callable[[], None],
                 is_recording: Callable[[], bool], debounce: float = 0.06, tail: float = 0.25):
        self.mode = mode
        self.on_start, self.on_stop, self.is_recording = on_start, on_stop, is_recording
        self.debounce, self.tail = debounce, tail
        self._lock = threading.RLock()
        self._held = False
        self._debounce_timer: threading.Timer | None = None
        self._tail_timer: threading.Timer | None = None

    def down(self) -> None:
        with self._lock:
            if self._debounce_timer is not None:  # up+down pair: auto-repeat
                self._debounce_timer.cancel()
                self._debounce_timer = None
                return
            if self._held:
                return
            self._held = True
            if self._tail_timer is not None:  # pressed again while finishing: keep recording
                self._tail_timer.cancel()
                self._tail_timer = None
                return
            if self.mode == "toggle" and self.is_recording():
                self.on_stop()
            else:
                self.on_start()

    def up(self) -> None:
        with self._lock:
            if not self._held or self._debounce_timer is not None:
                return
            self._debounce_timer = threading.Timer(self.debounce, self._confirmed_up)
            self._debounce_timer.daemon = True
            self._debounce_timer.start()

    def _confirmed_up(self) -> None:
        with self._lock:
            self._debounce_timer = None
            self._held = False
            if self.mode == "hold" and self.is_recording():
                self._tail_timer = threading.Timer(self.tail, self._tail_done)
                self._tail_timer.daemon = True
                self._tail_timer.start()

    def _tail_done(self) -> None:
        with self._lock:
            self._tail_timer = None
        self.on_stop()


def parse_key(name: str):
    """A single character (str) or a pynput Key."""
    from pynput import keyboard

    name = name.strip()
    if len(name) == 1:
        return name.lower()
    try:
        return getattr(keyboard.Key, name.lower())
    except AttributeError:
        raise ValueError(f"unknown key {name!r}; try f9, insert, scroll_lock, pause, ctrl_r or one character") from None


class KeyTrigger:
    def __init__(self, key: str, on_down: Callable[[], None], on_up: Callable[[], None],
                 busy: Callable[[], bool] = lambda: False):
        self.key = parse_key(key)
        self.on_down, self.on_up, self.busy = on_down, on_up, busy
        self._listener = None

    def _matches(self, k) -> bool:
        if isinstance(self.key, str):
            char = getattr(k, "char", None)
            return bool(char) and char.lower() == self.key
        return k == self.key

    def _press(self, k) -> None:
        # Ignore our own injected keystrokes (a "|" in a message would otherwise match).
        if self._matches(k) and not self.busy():
            self.on_down()

    def _release(self, k) -> None:
        if self._matches(k):
            self.on_up()

    def start(self) -> None:
        from pynput import keyboard

        self._listener = keyboard.Listener(on_press=self._press, on_release=self._release)
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
