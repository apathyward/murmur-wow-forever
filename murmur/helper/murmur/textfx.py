"""Rewrite a Whisper transcript before it is sent to WoW chat.

Three layers, applied in this order:
1. commands  "slash guild hello"     -> "/g hello"        (only at the very start)
2. words     "berry says hi"         -> "barry says hi"   (whole words, case kept)
3. symbols   "user underscore name"  -> "user_name"       (spoken symbol names)

Anything that isn't a known command still works through the generic path:
"slash target focus" -> "/target focus".  "literal slash" -> the word "slash".

Your own entries live in library.toml; see defaults/library.toml.
"""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

TIGHT, OPEN, CLOSE, LOOSE = "tight", "open", "close", "loose"
MODES = (TIGHT, OPEN, CLOSE, LOOSE)

DEFAULT_SYMBOLS: dict[str, tuple[str, str]] = {
    "slash": ("/", TIGHT), "forward slash": ("/", TIGHT),
    "backslash": ("\\", TIGHT), "back slash": ("\\", TIGHT),
    "pipe": ("|", TIGHT), "hyphen": ("-", TIGHT), "underscore": ("_", TIGHT),
    "colon": (":", TIGHT), "semicolon": (";", TIGHT), "at sign": ("@", TIGHT),
    "hashtag": ("#", OPEN), "percent sign": ("%", TIGHT), "ampersand": ("&", TIGHT),
    "asterisk": ("*", TIGHT), "plus sign": ("+", TIGHT), "equals sign": ("=", TIGHT),
    "tilde": ("~", TIGHT), "caret": ("^", TIGHT), "dollar sign": ("$", OPEN),
    "open paren": ("(", OPEN), "close paren": (")", CLOSE),
    "open bracket": ("[", OPEN), "close bracket": ("]", CLOSE),
    "open brace": ("{", OPEN), "close brace": ("}", CLOSE),
}
DEFAULT_COMMANDS: dict[str, str] = {
    "say": "/s", "yell": "/y", "party": "/p", "guild": "/g", "officer": "/o",
    "raid": "/raid", "raid warning": "/rw", "instance": "/i", "reply": "/r", "whisper": "/w",
}
_PUNCT = r"[,.;:!?]*"


class LibraryError(ValueError):
    pass


def _norm(phrase: str) -> str:
    # Whisper often writes "raid-warning" or "slash-guild"; spaces and hyphens are interchangeable.
    return re.sub(r"[\s-]+", " ", phrase.lower()).strip()


def _phrase_rx(phrase: str) -> str:
    return r"[\s-]+".join(re.escape(w) for w in phrase.split())


def _symbol(value, where: str) -> tuple[str, str]:
    if isinstance(value, str):
        return value, TIGHT
    if isinstance(value, dict) and isinstance(value.get("text"), str):
        mode = value.get("mode", TIGHT)
        if mode not in MODES:
            raise LibraryError(f"{where}: mode must be one of {', '.join(MODES)} (got {mode!r})")
        return value["text"], mode
    raise LibraryError(f"{where}: use a string or a table like {{ text = \"(\", mode = \"open\" }}")


def _match_case(source: str, replacement: str) -> str:
    if not replacement.islower():
        return replacement  # deliberate casing such as "WoW" is left alone
    if len(source) > 1 and source.isupper():
        return replacement.upper()
    if source[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


class TextFX:
    def __init__(self, path: str | Path | None = None, lowercase_commands: bool = True,
                 extra_words: dict[str, str] | None = None, extra_commands: dict[str, str] | None = None,
                 extra_symbols: dict[str, str | dict] | None = None):
        symbols = dict(DEFAULT_SYMBOLS)
        commands = dict(DEFAULT_COMMANDS)
        words: dict[str, str] = {}

        if path and Path(path).exists():
            try:
                raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
            except tomllib.TOMLDecodeError as e:
                raise LibraryError(f"{path}: {e}") from e
            for phrase, value in raw.get("symbols", {}).items():
                symbols[_norm(phrase)] = _symbol(value, f"{path} [symbols] {phrase}")
            for phrase, value in raw.get("commands", {}).items():
                if not isinstance(value, str):
                    raise LibraryError(f"{path} [commands] {phrase}: expected text such as \"/g\"")
                commands[_norm(phrase)] = value
            for phrase, value in raw.get("words", {}).items():
                if not isinstance(value, str):
                    raise LibraryError(f"{path} [words] {phrase}: expected replacement text")
                words[_norm(phrase)] = value

        # Entries added in game (Murmur addon) go on top of library.toml.
        for phrase, value in (extra_commands or {}).items():
            if isinstance(value, str) and value.startswith("/") and _norm(phrase):
                commands[_norm(phrase)] = value
        for phrase, value in (extra_words or {}).items():
            if isinstance(value, str) and value and _norm(phrase):
                words[_norm(phrase)] = value
        for phrase, value in (extra_symbols or {}).items():
            if _norm(phrase):
                symbols[_norm(phrase)] = _symbol(value, f"in-game symbols {phrase}")

        self.symbols, self.commands, self.words = symbols, commands, words
        self.lowercase_commands = lowercase_commands

        sym_alt = "|".join(_phrase_rx(p) for p in sorted(symbols, key=len, reverse=True))
        self._sym_rx = re.compile(
            r"(\s*)(?<!\w)(literal(?:ly)?\s+)?(" + sym_alt + r")(?!\w)(" + _PUNCT + r")(\s*)", re.IGNORECASE)

        cmd_alt = "|".join(_phrase_rx(p) for p in sorted(commands, key=len, reverse=True))
        self._cmd_rx = re.compile(
            r"^\s*(?:forward[\s-]+)?slash" + _PUNCT + r"[\s-]+(" + cmd_alt + r")(?!\w)" + _PUNCT + r"\s*(.*)$",
            re.IGNORECASE | re.DOTALL)

        if words:
            word_alt = "|".join(_phrase_rx(p) for p in sorted(words, key=len, reverse=True))
            self._word_rx = re.compile(r"(?<!\w)(" + word_alt + r")(?!\w)", re.IGNORECASE)
        else:
            self._word_rx = None

    def _repl_word(self, m: re.Match) -> str:
        return _match_case(m.group(1), self.words[_norm(m.group(1))])

    def _repl_symbol(self, m: re.Match) -> str:
        before, literal, phrase, punct, after = m.groups()
        if literal:
            return f"{before}{phrase}{punct}{after}"
        symbol, mode = self.symbols[_norm(phrase)]
        sp_before = " " if before else ""
        sp_after = " " if after else ""
        if mode == TIGHT:
            sp_before = sp_after = ""
        elif mode == OPEN:
            sp_after = ""
        elif mode == CLOSE:
            sp_before = ""
        return f"{sp_before}{symbol}{sp_after}"

    def _body(self, text: str) -> str:
        if self._word_rx:
            text = self._word_rx.sub(self._repl_word, text)
        return self._sym_rx.sub(self._repl_symbol, text).strip()

    def apply(self, text: str) -> str:
        m = self._cmd_rx.match(text)
        if m:
            command = self.commands[_norm(m.group(1))]
            rest = self._body(m.group(2))
            return f"{command} {rest}" if rest else command
        out = self._body(text)
        if self.lowercase_commands and out.startswith("/"):
            head, _, rest = out.partition(" ")
            out = head.lower() + (" " + rest if rest else "")
        return out
