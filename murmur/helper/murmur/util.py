from __future__ import annotations

import os
import time
from pathlib import Path


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "murmur"


def state_dir() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "murmur"


def pid_path() -> Path:
    return state_dir() / "murmur.pid"


def log(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def running_pid() -> int | None:
    """PID of a live Murmur helper from the pid file, else None."""
    try:
        pid = int(pid_path().read_text().strip())
        os.kill(pid, 0)
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
        return pid if b"murmur" in cmdline else None
    except (OSError, ValueError):
        return None


def write_pid() -> None:
    state_dir().mkdir(parents=True, exist_ok=True)
    pid_path().write_text(str(os.getpid()))


def remove_pid() -> None:
    try:
        if pid_path().read_text().strip() == str(os.getpid()):
            pid_path().unlink()
    except OSError:
        pass
