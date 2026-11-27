# Murmur

Push-to-talk voice chat for World of Warcraft on Linux. Hold a key, speak, release: your words
are transcribed locally with Whisper, rewritten by your own library ("slash guild" -> `/g`,
"berry" -> "barry"), and sent to WoW chat. No audio leaves your machine.

## Install

    sh install.sh          # builds a private Python env, creates ~/.config/murmur/*.toml
    bin/murmur check       # verifies mic, key, clipboard tool, text library
    bin/murmur run         # foreground test; Ctrl+C stops it

System packages (Debian/Ubuntu): `sudo apt install libportaudio2 xclip xdotool libnotify-bin`

## Run it with the game (no terminal)

Set the game's Steam launch option to (path printed by install.sh):

    /home/you/murmur/bin/murmur wrap %command%

Murmur starts when the game launches and stops when it exits. Without Steam, use
`murmur start` / `murmur stop`. Other commands: `status`, `logs`, `restart`, `help`.
Set `MURMUR_KEEP=1` in the launch option to leave it running after the game closes.

Murmur also watches for the WoW process itself: about 15 seconds after the game is gone it exits
on its own, even if Steam crashed and never ran its cleanup. Turn that off with `exit_with_wow = false`.

## Configure

* `~/.config/murmur/config.toml`  key, hold/toggle, model, language, how text is delivered
* `~/.config/murmur/library.toml` your commands, word replacements and symbols

Apply changes with `murmur restart`. Logs: `~/.local/state/murmur/murmur.log`.

## In-game settings (the addon)

Copy the addon to `<WoW folder>/Interface/AddOns/Murmur/` (`Murmur.toc` + `Murmur.lua`). In game,
`/murmur help` lists the commands: `channel`, `mode`, `input`, `notify`, `sounds`, `word`, `command`,
`list`, `reset` and `apply`. WoW only writes the addon's saved file on reload or logout, so after a
change run `/murmur apply` (it reloads the UI). The helper notices the new file within a couple of
seconds and switches over **without a restart**.

Set `wow_dir` in `config.toml` to your WoW folder (the one containing `WTF/`) if it isn't found
automatically inside your Steam Proton prefixes. Values set in game override `config.toml`; library
entries added in game are merged on top of `library.toml`. `/murmur reset settings` hands control
back to `config.toml`. `murmur check` shows which file the helper found.

## If something is off

* Nothing appears in chat: try `input = "xdotool"` in config.toml, then `"type"`.
* Wrong language or odd words: set `language`, try `model = "small"`, add names to `prompt`.
* Key does nothing: needs an X11 session (or XWayland focus). `murmur check` shows the session type.
* "WoW isn't the active window": check the window title with `murmur check`; `--any-app` bypasses it for testing.

Self-test of the logic (no mic or game needed): `PYTHONPATH=helper python3 tests/test_core.py`
