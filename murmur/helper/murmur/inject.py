"""Getting text into the game: open chat, deliver the text, press Enter."""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time

from .util import log


def clipboard_commands() -> tuple[list[str], list[str]] | None:
    """(copy, paste) commands for the system clipboard, or None if no tool is installed."""
    if shutil.which("xclip"):
        return (["xclip", "-selection", "clipboard", "-i"], ["xclip", "-selection", "clipboard", "-o"])
    if shutil.which("xsel"):
        return (["xsel", "-b", "-i"], ["xsel", "-b", "-o"])
    if shutil.which("wl-copy"):
        return (["wl-copy"], ["wl-paste", "--no-newline"])
    return None


def frontmost_title() -> str | None:
    try:
        out = subprocess.run(["xdotool", "getactivewindow", "getwindowname"],
                             capture_output=True, text=True, timeout=2)
        return out.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def wow_is_frontmost() -> bool | None:
    """True/False, or None when the active window can't be determined."""
    title = frontmost_title()
    if title is None:
        return None
    t = title.lower()
    return "warcraft" in t or t.startswith("wow")


_NAMED = {"enter": "enter", "return": "enter", "space": "space", "tab": "tab", "esc": "esc",
          "escape": "esc", "insert": "insert", "home": "home", "end": "end", "backspace": "backspace",
          **{f"f{i}": f"f{i}" for i in range(1, 21)}}
_MODS = {"ctrl": "ctrl", "control": "ctrl", "shift": "shift", "alt": "alt",
         "cmd": "cmd", "meta": "cmd", "super": "cmd"}


def parse_combo(spec: str):
    """'enter', 'f12' or 'ctrl+shift+f12' -> (modifier Keys, key), or None for 'none'/invalid."""
    from pynput.keyboard import Key

    parts = [p for p in re.split(r"\+", spec.strip().lower()) if p]
    if not parts or parts == ["none"]:
        return None
    mods = []
    for m in parts[:-1]:
        if m not in _MODS:
            return None
        mods.append(getattr(Key, _MODS[m]))
    last = parts[-1]
    if last in _NAMED and hasattr(Key, _NAMED[last]):
        return tuple(mods), getattr(Key, _NAMED[last])
    return (tuple(mods), last) if len(last) == 1 else None


class Injector:
    def __init__(self, method: str):
        from pynput.keyboard import Controller

        self.kb = Controller()
        self.busy = threading.Event()  # set while injecting, so the trigger key ignores our own keystrokes
        self.clip = clipboard_commands()
        self.set_method(method)

    def set_method(self, method: str) -> None:
        self.methods = {"paste": ["paste", "xdotool", "type"],
                        "xdotool": ["xdotool", "paste", "type"],
                        "type": ["type"]}[method]
        if method == "paste" and not self.clip:
            log("No clipboard tool found (sudo apt install xclip); falling back to xdotool/typing")

    # -- ways to put text into the focused window --------------------------

    def _paste(self, text: str) -> None:
        from pynput.keyboard import Key

        if not self.clip:
            raise RuntimeError("no clipboard tool")
        copy_cmd, paste_cmd = self.clip
        old = None
        try:
            r = subprocess.run(paste_cmd, capture_output=True, timeout=2)
            if r.returncode == 0:
                old = r.stdout
        except (OSError, subprocess.TimeoutExpired):
            pass
        quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2, check=True)
        subprocess.run(copy_cmd, input=text.encode("utf-8"), **quiet)
        time.sleep(0.05)
        self.kb.press(Key.ctrl)
        self.kb.press("v")
        time.sleep(0.01)
        self.kb.release("v")
        self.kb.release(Key.ctrl)
        time.sleep(0.3)  # let the game read the clipboard before it is restored
        if old:
            try:
                subprocess.run(copy_cmd, input=old, **quiet)
            except (OSError, subprocess.SubprocessError):
                pass

    def _xdotool(self, text: str) -> None:
        if not shutil.which("xdotool"):
            raise RuntimeError("xdotool not installed")
        subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "8", "--", text],
                       check=True, timeout=20)

    def _type(self, text: str) -> None:
        for ch in text:
            self.kb.press(ch)
            self.kb.release(ch)
            time.sleep(0.002)

    def send_text(self, text: str) -> None:
        last_error = None
        for name in self.methods:
            try:
                getattr(self, "_" + name)(text)
                return
            except Exception as e:
                last_error = e
                log(f"Input method '{name}' failed ({e}); trying the next one")
        raise RuntimeError(f"no input method worked: {last_error}")

    # -- chat flow ---------------------------------------------------------

    def _tap(self, mods, key) -> None:
        for m in mods:
            self.kb.press(m)
            time.sleep(0.005)
        self.kb.press(key)
        time.sleep(0.01)
        self.kb.release(key)
        for m in reversed(mods):
            time.sleep(0.005)
            self.kb.release(m)

    def deliver(self, text: str, open_combo) -> None:
        from pynput.keyboard import Key

        self.busy.set()
        try:
            if open_combo:
                self._tap(*open_combo)
                time.sleep(0.12)
            self.send_text(text)
            time.sleep(0.05)
            self._tap((), Key.enter)
        finally:
            time.sleep(0.05)
            self.busy.clear()
