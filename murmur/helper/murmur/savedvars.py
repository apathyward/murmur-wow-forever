"""Read the in-game settings the Murmur addon saves (WoW SavedVariables).

WoW writes WTF/Account/<ACCOUNT>/SavedVariables/Murmur.lua only on /reload or logout, so this
module simply notices when that file changes and parses it. The file is Lua, not JSON, so a tiny
parser for the subset WoW writes (tables, strings, numbers, booleans, nil, comments) lives here.
"""
from __future__ import annotations

import glob
import os
import re
from pathlib import Path

from .util import log

VARIABLE = "MurmurDB"
FILENAME = "Murmur.lua"


class LuaError(ValueError):
    pass


_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>--\[(?P<ceq>=*)\[.*?\](?P=ceq)\]|--[^\n]*)
  | (?P<longstr>\[(?P<seq>=*)\[.*?\](?P=seq)\])
  | (?P<number>-?(?:0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?))
  | (?P<name>[A-Za-z_][A-Za-z_0-9]*)
  | (?P<punct>[{}\[\]=,;])
""", re.VERBOSE | re.DOTALL)

_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "a": "\a", "b": "\b", "f": "\f", "v": "\v",
            "\\": "\\", '"': '"', "'": "'", "\n": "\n"}


def _read_string(src: str, pos: int) -> tuple[str, int]:
    quote = src[pos]
    out = []
    i = pos + 1
    while i < len(src):
        c = src[i]
        if c == quote:
            return "".join(out), i + 1
        if c == "\\":
            i += 1
            if i >= len(src):
                break
            e = src[i]
            if e in _ESCAPES:
                out.append(_ESCAPES[e])
                i += 1
            elif e.isdigit():
                j = i
                while j < len(src) and j < i + 3 and src[j].isdigit():
                    j += 1
                out.append(chr(int(src[i:j])))
                i = j
            elif e == "x":
                out.append(chr(int(src[i + 1:i + 3], 16)))
                i += 3
            else:
                out.append(e)
                i += 1
        elif c == "\n":
            raise LuaError("unfinished string")
        else:
            out.append(c)
            i += 1
    raise LuaError("unfinished string")


def _tokenize(src: str) -> list[tuple[str, object]]:
    toks: list[tuple[str, object]] = []
    pos = 0
    while pos < len(src):
        if src[pos] in "\"'":
            value, pos = _read_string(src, pos)
            toks.append(("str", value))
            continue
        m = _TOKEN.match(src, pos)
        if not m:
            raise LuaError(f"unexpected character {src[pos]!r}")
        pos = m.end()
        kind = m.lastgroup
        if m.group("ws") is not None or m.group("comment") is not None:
            continue
        if m.group("longstr") is not None:
            body = m.group("longstr")
            lvl = len(m.group("seq"))
            body = body[lvl + 2:len(body) - lvl - 2]
            toks.append(("str", body[1:] if body.startswith("\n") else body))
        elif m.group("number") is not None:
            text = m.group("number")
            toks.append(("num", int(text, 16) if text.lower().startswith(("0x", "-0x")) else
                         (int(text) if re.fullmatch(r"-?\d+", text) else float(text))))
        elif m.group("name") is not None:
            toks.append(("name", m.group("name")))
        else:
            toks.append(("p", m.group("punct")))
    return toks


class _Parser:
    def __init__(self, toks):
        self.toks, self.i = toks, 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else ("eof", None)

    def take(self):
        t = self.peek()
        self.i += 1
        return t

    def expect(self, ch):
        t = self.take()
        if t != ("p", ch):
            raise LuaError(f"expected {ch!r}")

    def value(self):
        kind, val = self.take()
        if kind in ("str", "num"):
            return val
        if kind == "name":
            if val == "true":
                return True
            if val == "false":
                return False
            if val == "nil":
                return None
            raise LuaError(f"unexpected name {val!r}")
        if (kind, val) == ("p", "{"):
            return self.table()
        raise LuaError("unexpected end of data" if kind == "eof" else f"unexpected {val!r}")

    def table(self):
        out: dict = {}
        n = 0
        while True:
            if self.peek() == ("p", "}"):
                self.take()
                return out
            if self.peek() == ("p", "["):
                self.take()
                key = self.value()
                self.expect("]")
                self.expect("=")
                out[key] = self.value()
            elif self.peek()[0] == "name" and self.toks[self.i + 1:self.i + 2] == [("p", "=")]:
                key = self.take()[1]
                self.take()
                out[key] = self.value()
            else:
                n += 1
                out[n] = self.value()
            if self.peek() in (("p", ","), ("p", ";")):
                self.take()
            elif self.peek() != ("p", "}"):
                raise LuaError("expected ',' or '}'")


def parse_savedvars(text: str, variable: str = VARIABLE) -> dict:
    """Value of `variable = { ... }` in a SavedVariables file, as nested dicts."""
    toks = _tokenize(text)
    for i, t in enumerate(toks):
        if t == ("name", variable) and toks[i + 1:i + 2] == [("p", "=")]:
            parser = _Parser(toks)
            parser.i = i + 2
            value = parser.value()
            if not isinstance(value, dict):
                raise LuaError(f"{variable} is not a table")
            return value
    raise LuaError(f"{variable} not found")


# -- finding and watching the file ------------------------------------------

def _steam_roots() -> list[Path]:
    home = Path.home()
    roots = [home / ".steam" / "debian-installation", home / ".steam" / "steam",
             home / ".local" / "share" / "Steam",
             home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam"]
    seen, out = set(), []
    for r in roots:
        try:
            real = r.resolve()
        except OSError:
            continue
        if real not in seen and real.is_dir():
            seen.add(real)
            out.append(real)
    return out


def candidate_files(wow_dir: str = "") -> list[Path]:
    """Every Murmur.lua SavedVariables file that exists, newest first."""
    patterns: list[str] = []
    if wow_dir:
        base = glob.escape(str(Path(wow_dir).expanduser()))
        patterns += [f"{base}/WTF/Account/*/SavedVariables/{FILENAME}",
                     f"{base}/_*_/WTF/Account/*/SavedVariables/{FILENAME}"]
    else:
        for root in _steam_roots():
            r = glob.escape(str(root))
            patterns.append(f"{r}/steamapps/compatdata/*/pfx/drive_c/Program Files*/World of Warcraft/"
                            f"_*_/WTF/Account/*/SavedVariables/{FILENAME}")
    files = {Path(p) for pat in patterns for p in glob.glob(pat)}
    return sorted((f for f in files if f.is_file()), key=lambda f: f.stat().st_mtime, reverse=True)


class SavedVars:
    """poll() returns the parsed table when the file is new or changed, otherwise None."""

    def __init__(self, wow_dir: str = ""):
        self.wow_dir = wow_dir
        self._sig = None
        self._bad_sig = None
        self.path: Path | None = None

    def poll(self) -> dict | None:
        files = candidate_files(self.wow_dir)
        if not files:
            self.path = None
            return None
        path = files[0]
        try:
            st = path.stat()
        except OSError:
            return None
        sig = (str(path), st.st_mtime_ns, st.st_size)
        if sig == self._sig or sig == self._bad_sig:
            return None
        try:
            data = parse_savedvars(path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, LuaError) as e:
            self._bad_sig = sig  # maybe caught mid-write: a later change gets another try
            log(f"Could not read in-game settings from {path}: {e}")
            return None
        self._sig, self.path = sig, path
        return data


def clean(data: dict) -> dict:
    """Keep only settings and plain-text library entries in the addon data."""
    def table(name):
        t = data.get(name)
        return t if isinstance(t, dict) else {}

    words = {k: v for k, v in table("words").items()
             if isinstance(k, str) and k.strip() and isinstance(v, str) and v}
    commands = {k: v for k, v in table("commands").items()
                if isinstance(k, str) and k.strip() and isinstance(v, str) and v.startswith("/")}
    symbols = {}
    for key, value in table("symbols").items():
        if not isinstance(key, str) or not key.strip():
            continue
        if isinstance(value, str):
            symbols[key] = value
        elif (isinstance(value, dict) and isinstance(value.get("text"), str)
              and value.get("mode", "tight") in ("tight", "open", "close", "loose")):
            symbols[key] = {"text": value["text"], "mode": value.get("mode", "tight")}

    return {
        "rev": data.get("rev") if isinstance(data.get("rev"), (int, float)) else 0,
        "settings": {k: v for k, v in table("settings").items() if isinstance(k, str)},
        "words": words,
        "commands": commands,
        "symbols": symbols,
    }
