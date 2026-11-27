"""Notice when World of Warcraft is running, so Murmur can quit when the game does."""
from __future__ import annotations

import os
import re
from pathlib import Path

# Wow.exe, WowClassic.exe, WowT.exe, Wow-64.exe ... as the program or as a path component.
_WOW = re.compile(r"(?:^|[\\/ ])wow[a-z0-9_-]*\.exe\b", re.IGNORECASE)


def _is_wow(cmdline: bytes) -> bool:
    text = cmdline.replace(b"\0", b" ").decode("utf-8", "replace")
    if "murmur" in text.lower():  # our own launcher/helper mention the game's command line
        return False
    return bool(_WOW.search(text))


def wow_running(proc: str = "/proc") -> bool:
    me = os.getpid()
    try:
        entries = os.listdir(proc)
    except OSError:
        return False
    for name in entries:
        if not name.isdigit() or int(name) == me:
            continue
        try:
            cmdline = Path(proc, name, "cmdline").read_bytes()
        except OSError:
            continue
        if cmdline and _is_wow(cmdline):
            return True
    return False
