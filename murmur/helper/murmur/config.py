from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

from .util import config_dir, log

CHANNELS = {"say": "/s", "yell": "/y", "party": "/p", "raid": "/raid",
            "guild": "/g", "officer": "/o", "instance": "/i"}
CHOICES = {
    "mode": ("hold", "toggle"),
    "input": ("paste", "xdotool", "type"),
    "notify": ("off", "errors", "all"),
    "channel": ("sticky", *CHANNELS),
}


# Settings the in-game addon may override (/murmur channel, mode, input, notify, sounds).
INGAME_SETTINGS = ("channel", "mode", "input", "notify", "sounds")


class ConfigError(Exception):
    pass


@dataclass
class Config:
    key: str = "insert"
    mode: str = "hold"
    min_hold: float = 0.35
    release_tail: float = 0.25
    max_seconds: float = 60.0
    model: str = "base"
    language: str = "en"
    device: str = "auto"
    compute_type: str = "int8"
    prompt: str = ""
    input_device: str = ""
    input: str = "paste"
    open_key: str = "enter"
    channel: str = "sticky"
    require_wow_focus: bool = True
    sounds: bool = True
    notify: str = "errors"
    library: str = ""
    wow_dir: str = ""
    exit_with_wow: bool = True

    def library_path(self) -> Path:
        return Path(self.library).expanduser() if self.library else config_dir() / "library.toml"


def default_config_path() -> Path:
    return config_dir() / "config.toml"


def _set(cfg: Config, name: str, value, where) -> None:
    want = type(getattr(cfg, name))
    if want is float and isinstance(value, int) and not isinstance(value, bool):
        value = float(value)
    if not isinstance(value, want) or (want is not bool and isinstance(value, bool)):
        raise ConfigError(f"{where}: '{name}' should be {want.__name__}, got {value!r}")
    setattr(cfg, name, value)


def load_config(path: str | Path | None = None, overrides: dict | None = None) -> tuple[Config, Path]:
    path = Path(path).expanduser() if path else default_config_path()
    cfg = Config()
    if path.exists():
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as e:
            raise ConfigError(f"{path}: {e}") from e
        known = {f.name for f in fields(Config)}
        for name, value in raw.items():
            if name in known:
                _set(cfg, name, value, path)
            else:
                log(f"Ignoring unknown setting '{name}' in {path}")
    for name, value in (overrides or {}).items():
        if value is not None:
            _set(cfg, name, value, "command line")
    for name, allowed in CHOICES.items():
        if getattr(cfg, name) not in allowed:
            raise ConfigError(f"'{name}' must be one of {', '.join(allowed)} (got {getattr(cfg, name)!r})")
    if cfg.min_hold < 0 or cfg.release_tail < 0 or cfg.max_seconds <= 0:
        raise ConfigError("min_hold and release_tail must be >= 0 and max_seconds > 0")
    return cfg, path


def with_ingame(base: Config, settings: dict) -> Config:
    """A copy of `base` with valid in-game overrides applied; bad values are logged and skipped."""
    from dataclasses import replace

    cfg = replace(base)
    for name, value in settings.items():
        if name not in INGAME_SETTINGS:
            continue
        if name == "sounds":
            ok = isinstance(value, bool)
        else:
            ok = isinstance(value, str) and value in CHOICES[name]
        if ok:
            setattr(cfg, name, value)
        else:
            log(f"Ignoring in-game setting {name}={value!r}")
    return cfg
