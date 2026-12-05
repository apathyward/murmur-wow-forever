# Murmur

Push-to-talk voice chat for World of Warcraft on Linux. Hold a key, speak, release: your words
are transcribed locally with Whisper, rewritten by your own library ("slash guild" -> `/g`,
"berry" -> "barry"), and sent to WoW chat. No audio leaves your machine.

## Install

Download and extract the release, then open `Install Murmur` in the extracted `murmur/` folder.
Choose your WoW installation and AddOns folders in the installer. After installation succeeds, it
renames the versioned extracted folder to `murmur-wow-forever` so the Steam launch option keeps a
stable path. If that folder already exists, move or rename it before installing. The installer
creates the Python environment, installs Murmur's Python packages, writes the selected WoW folder
to your config, and installs the addon. If a Murmur-named addon folder already exists, the installer
asks before moving it to a timestamped backup.

The graphical launcher requires Python 3.11 or newer and Tkinter; the Murmur helper itself requires
Python 3.11-3.13. System packages are not installed automatically; the installer detects common
Linux distributions and displays a package-manager
command you can copy and run. Keep the extracted folder in place after installing because the Steam
launch option uses its path. The same setup can still be run from a terminal with `sh install.sh`.

From the repository root, enter the `murmur/` directory first:

    cd murmur
    sh install.sh          # builds .venv here; creates ~/.config/murmur/*.toml
    bin/murmur check       # verifies mic, key, clipboard tool, text library
    bin/murmur run         # foreground test; Ctrl+C stops it

System packages (Debian/Ubuntu): `sudo apt install libportaudio2 xclip xdotool libnotify-bin`
The executable stays in this checkout at `murmur/bin/murmur`; the installer prints its full path.

## Run it with the game (no terminal)

Set the game's Steam launch option to (path printed by install.sh):

    "/home/you/murmur/bin/murmur" wrap %command%

Murmur starts in the background without opening a terminal. The wrapper stops it
when the game command exits; its WoW-process watcher also exits about 15 seconds
after the game process disappears, including if Steam crashes. Without Steam, use
`murmur start` / `murmur stop`. Other commands: `status`, `logs`, `restart`, `help`.
Set `MURMUR_KEEP=1` in the launch option to leave it running after the game closes.

Turn off the process watcher with `exit_with_wow = false`.

## Configure

* `~/.config/murmur/config.toml`  key, hold/toggle, model, language, how text is delivered
* `~/.config/murmur/library.toml` your commands, word replacements and symbols

Apply changes with `murmur restart`. Logs: `~/.local/state/murmur/murmur.log`.

## In-game settings UI

The addon is optional. The helper works with only `config.toml` and `library.toml`. The addon
gives you a settings window inside WoW so you don't have to edit those files by hand. It only
shows and stores settings: it doesn't hear audio, send chat, or press keys. The helper does all of
that outside the game.

> **Disclaimer:** Murmur is unofficial and isn't affiliated with or endorsed by Blizzard or any WoW
> Forever service. It sends synthetic key presses to deliver chat text, which some terms of service
> treat as third-party input software. You use it at your own risk. Check the rules of the server
> you play on. Murmur doesn't automate gameplay and is meant for chat dictation only. Don't map
> spoken phrases to gameplay actions.

Copy the ready-to-install `addon/Murmur/` folder into
`<WoW folder>/Interface/AddOns/`. The resulting addon directory must be named `Murmur`
and contain `Murmur.toc`, `Murmur.lua`, and `MurmurUI.lua` directly (not nested in another folder).
The TOC targets interface 16001 (WoW Forever 1.60.x).

Open the dark, draggable settings window with `/murmur` or the Murmur minimap icon (left-click;
right-drag to reposition). Settings are grouped into Voice, Speech, Chat, Feedback, and Advanced.
Unset fields inherit from `config.toml`; Reset returns an individual field to that state. In the
Library overlay, click a text field to type, then choose **Words**, **Commands**, or **Symbols**.
For **Words**, enter the spoken word in **Listen for** and its output in **Replace with**, then click
**Add Mapping**. Commands require a slash command (for example, `/g`); symbols let you choose
spacing. Use **Save** or **Delete** to edit existing entries. The overlay's **Close** button returns
to the previous screen; **X** closes the main window. Use **Apply & Reload UI** to save changes for
Murmur.

WoW addons cannot write arbitrary files, and SavedVariables are written to disk only on UI reload or
logout. **Apply & Reload UI** saves the addon data; Murmur detects the updated SavedVariables file
and applies valid settings and library entries within a couple of seconds. Thus edits reach Murmur
from WoW, but applying them reloads the WoW UI.

Set `wow_dir` in `config.toml` to your WoW folder (the one containing `WTF/`) if it isn't found
automatically inside your Steam Proton prefixes. Values set in game override `config.toml`; library
entries added in game are merged on top of `library.toml`. Clearing an addon override hands control
back to `config.toml`. `murmur check` shows which file the helper found.

## Test in game

1. Install Murmur as described above, then copy `addon/Murmur/` into your game's
   `Interface/AddOns/` directory. For example, from `murmur/`:
   `cp -a addon/Murmur "/path/to/_forever_/Interface/AddOns/"`.
2. Run `bin/murmur check` from the `murmur/` directory. If it cannot find WoW's SavedVariables,
   set `wow_dir` in `~/.config/murmur/config.toml` to the WoW folder containing `WTF/`
   (the `_forever_` directory, not `Interface/AddOns`).
3. Launch WoW through Steam with the documented launch option (or start Murmur with
   `bin/murmur start`). If the addon is marked out of date, enable **Load out of date AddOns**
   on the character-select AddOns screen.
4. In game, enter `/murmur`. The window opens with a sidebar (Voice/Speech/Chat/Feedback/Advanced,
   then Words/Commands/Symbols). Try a toggle, a choice, and a text/number field in a Settings
   category; verify the minimap button opens the same window. Click **Words** in the sidebar and
   add a mapping: Listen for `murmur test phrase`, Replace with `Murmur verified`, then click
   **Apply & Reload UI** in the footer.
5. After the UI reloads, press your Murmur push-to-talk key while WoW chat is open and say the
   heard phrase. Confirm the replacement appears in the chat input. Only send it if you intend to.
   The helper should pick up the saved change within a couple of seconds.
6. Quit WoW. When using the Steam wrapper, verify Murmur stops after the game exits; check with
   `bin/murmur status`.

## If something is off

* Nothing appears in chat: try `input = "xdotool"` in config.toml, then `"type"`.
* Wrong language or odd words: set `language`, try `model = "small"`, add names to `prompt`.
* Key does nothing: needs an X11 session (or XWayland focus). `murmur check` shows the session type.
* "WoW isn't the active window": check the window title with `murmur check`; `--any-app` bypasses it for testing.

Self-test of the logic (no mic or game needed): `PYTHONPATH=helper python3 tests/test_core.py`
Addon syntax check (install the compiler with `sudo apt install lua5.1`):

`luac5.1 -p addon/Murmur/Murmur.lua addon/Murmur/MurmurUI.lua`
