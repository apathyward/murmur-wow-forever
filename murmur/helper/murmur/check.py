from __future__ import annotations

import os
import platform
import shutil

from .config import Config
from .hotkey import parse_key
from .inject import clipboard_commands, frontmost_title, wow_is_frontmost
from .savedvars import SavedVars, clean
from .textfx import TextFX
from .util import running_pid
from .watch import wow_running


def run_check(cfg: Config, cfg_path) -> None:
    print(f"Python:         {platform.python_version()} on {platform.system()}")
    session = os.environ.get("XDG_SESSION_TYPE", "unknown")
    print(f"Session:        {session} (DISPLAY={os.environ.get('DISPLAY', 'unset')})")
    if session == "wayland":
        print("                note: the global hotkey only sees keys while an X11/XWayland window has focus;"
              " an X11 session is the safest choice")
    print(f"Config:         {cfg_path} {'(found)' if cfg_path.exists() else '(not found, using defaults)'}")
    lib = cfg.library_path()
    print(f"Library:        {lib} {'(found)' if lib.exists() else '(not found, built-ins only)'}")
    try:
        parse_key(cfg.key)
        print(f"Trigger key:    {cfg.key!r} ({cfg.mode} mode): parsed ok")
    except Exception as e:
        print(f"Trigger key:    {e}")
    print(f"Speech model:   {cfg.model} ({cfg.device}/{cfg.compute_type}), language={cfg.language or 'auto'}")
    try:
        fx = TextFX(lib)
        print(f"Text library:   {len(fx.commands)} commands, {len(fx.words)} words, {len(fx.symbols)} symbols")
        for sample in ("Slash guild hello Berry", "Slash target focus"):
            print(f"  {sample!r} -> {fx.apply(sample)!r}")
    except Exception as e:
        print(f"Text library:   ERROR {e}")
    try:
        import sounddevice as sd

        print(f"Microphone:     {sd.query_devices(kind='input')['name']}")
    except Exception as e:
        print(f"Microphone:     none ({e})")
    clip = clipboard_commands()
    print(f"Clipboard tool: {clip[0][0] if clip else 'none (input = \"paste\" will fall back)'}")
    print(f"xdotool:        {'found' if shutil.which('xdotool') else 'missing (needed for the WoW-focus check)'}")
    print(f"notify-send:    {'found' if shutil.which('notify-send') else 'missing (no desktop notifications)'}")
    print(f"Active window:  {frontmost_title() or 'unknown'} (WoW: {wow_is_frontmost()})")
    try:
        from pynput.keyboard import Controller

        Controller()
        print("Key injection:  pynput ok")
    except Exception as e:
        print(f"Key injection:  FAILED ({e})")
    sv = SavedVars(cfg.wow_dir)
    data = sv.poll()
    if data is not None:
        ing = clean(data)
        print(f"In-game file:   {sv.path}")
        print(f"                rev {ing['rev']}: settings {ing['settings'] or 'none'}, "
              f"{len(ing['words'])} words, {len(ing['commands'])} commands, "
              f"{len(ing['symbols'])} symbols")
    else:
        print("In-game file:   not found yet (set wow_dir in config.toml; the file appears after your first /murmur apply or logout)")
    print(f"WoW process:    {'running' if wow_running() else 'not running'} (exit_with_wow = {cfg.exit_with_wow})")
    pid = running_pid()
    print(f"Background:     {'running, pid ' + str(pid) if pid else 'not running'}")
