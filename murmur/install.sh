#!/bin/sh
# Murmur installer: creates a private Python environment and your config files.
# Safe to re-run. Never overwrites an existing config.
set -e
ROOT=$(cd "$(dirname "$0")" && pwd)
cd "$ROOT"

PY=""
for c in python3.12 python3.11 python3.13 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if (3, 11) <= sys.version_info < (3, 14) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
[ -n "$PY" ] || { echo "Python 3.11 to 3.13 is required (found none)." >&2; exit 1; }
echo "Using $(command -v "$PY") ($("$PY" --version))"

if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv || { echo "Creating the venv failed. On Debian/Ubuntu: sudo apt install python3-venv" >&2; exit 1; }
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

CONF="${XDG_CONFIG_HOME:-$HOME/.config}/murmur"
mkdir -p "$CONF"
for f in config.toml library.toml; do
  if [ -e "$CONF/$f" ]; then
    echo "Keeping existing $CONF/$f"
  else
    cp "defaults/$f" "$CONF/$f"
    echo "Created $CONF/$f"
  fi
done
chmod +x bin/murmur

echo
missing=""
for t in xclip xdotool notify-send; do
  command -v "$t" >/dev/null 2>&1 || missing="$missing $t"
done
if [ -n "$missing" ]; then
  echo "Missing system tools:$missing"
  echo "  sudo apt install libportaudio2 xclip xdotool libnotify-bin"
fi
.venv/bin/python -c "import sounddevice" 2>/dev/null || {
  echo "The audio library could not load. On Debian/Ubuntu: sudo apt install libportaudio2"
}

echo
echo "Installed. Next:"
echo "  $ROOT/bin/murmur check"
echo "  $ROOT/bin/murmur run        (foreground test; Ctrl+C to stop)"
echo
echo "To start it automatically with WoW, set this as the game's Steam launch option:"
echo "  \"$ROOT/bin/murmur\" wrap %command%"
