"""Self-contained checks (no pytest needed):  PYTHONPATH=helper python3 tests/test_core.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

from murmur.config import ConfigError, load_config
from murmur.hotkey import PushToTalk
from murmur.textfx import LibraryError, TextFX

failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    failures += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))


# --- text library -----------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
lib = tmp / "library.toml"
lib.write_text("""
[words]
berry = "barry"
fairy = "barry"
gild = "guild"
[commands]
trade = "/2"
gild = "/g"
"and guild" = "/g"
[symbols]
"open quote" = { text = "\\"", mode = "open" }
""")
fx = TextFX(lib)
for said, want in [
    ("Slash guild", "/g"),
    ("Slash guild, hello everyone.", "/g hello everyone."),
    ("slash party ready check", "/p ready check"),
    ("Slash reply on my way", "/r on my way"),
    ("Slash say hi", "/s hi"),
    ("slash raid warning pull in ten", "/rw pull in ten"),
    ("Slash, whisper Berry hello there", "/w Barry hello there"),
    ("slash trade LFG", "/2 LFG"),
    ("Berry is tanking", "Barry is tanking"),
    ("tell berry thanks", "tell barry thanks"),
    ("BERRY", "BARRY"),
    ("berries are tasty", "berries are tasty"),
    ("Slash target focus", "/target focus"),
    ("user underscore name at sign example", "user_name@example"),
    ("say open quote hi", 'say "hi'),
    ("literal slash", "slash"),
    ("dot the target", "dot the target"),
    ("forward slash cast Fireball", "/cast Fireball"),
    # transcripts from a real run
    ("Slash Guild Fairy Hello.", "/g Barry Hello."),
    ("Slash-gild berry hello", "/g barry hello"),
    ("Slash and Guild Fairy Hello.", "/g Barry Hello."),
    ("Slash raid-warning pull now", "/rw pull now"),
    ("Slash - guild hello", "/g hello"),
]:
    check(f"textfx {said!r}", fx.apply(said), want)
try:
    bad = tmp / "bad.toml"
    bad.write_text('[symbols]\nfoo = { text = "x", mode = "sideways" }\n')
    TextFX(bad)
    check("bad symbol mode rejected", False, True)
except LibraryError:
    check("bad symbol mode rejected", True, True)

# --- config -----------------------------------------------------------------
cfg_file = tmp / "config.toml"
cfg_file.write_text('key = "|"\nmode = "toggle"\nmax_seconds = 30\n')
cfg, _ = load_config(cfg_file)
check("config values", (cfg.key, cfg.mode, cfg.max_seconds, cfg.model), ("|", "toggle", 30.0, "base"))
cfg, _ = load_config(cfg_file, {"mode": "hold"})
check("cli override", cfg.mode, "hold")
cfg_file.write_text('mode = "sideways"\n')
try:
    load_config(cfg_file)
    check("bad enum rejected", False, True)
except ConfigError:
    check("bad enum rejected", True, True)
cfg_file.write_text('min_hold = "x"\n')
try:
    load_config(cfg_file)
    check("bad type rejected", False, True)
except ConfigError:
    check("bad type rejected", True, True)


# --- push-to-talk logic -----------------------------------------------------
class Rig:
    def __init__(self, mode):
        self.events, self.recording = [], False
        self.p = PushToTalk(mode, self.start, self.stop, lambda: self.recording, debounce=0.03, tail=0.08)

    def start(self):
        self.recording = True
        self.events.append("start")

    def stop(self):
        self.recording = False
        self.events.append("stop")


r = Rig("hold")
r.p.down(); time.sleep(0.05); r.p.up(); time.sleep(0.25)
check("hold: press/release -> start, stop", r.events, ["start", "stop"])

r = Rig("hold")
r.p.down()
for _ in range(5):  # X11 auto-repeat: up immediately followed by down
    time.sleep(0.01); r.p.up(); r.p.down()
time.sleep(0.1)
check("hold: auto-repeat pairs don't stop recording", r.events, ["start"])
r.p.up(); time.sleep(0.25)
check("hold: real release after repeats stops once", r.events, ["start", "stop"])

r = Rig("hold")
r.p.down()
for _ in range(5):  # repeated downs with no ups
    time.sleep(0.01); r.p.down()
check("hold: repeated downs start only once", r.events, ["start"])
r.p.up(); time.sleep(0.25)

r = Rig("hold")
r.p.down(); r.p.up(); time.sleep(0.06)   # released; tail pending
r.p.down()                               # pressed again during the tail
time.sleep(0.2)
check("hold: re-press during tail continues recording", r.events, ["start"])
r.p.up(); time.sleep(0.25)
check("hold: ...and stops after the second release", r.events, ["start", "stop"])

r = Rig("toggle")
r.p.down(); time.sleep(0.01); r.p.up(); time.sleep(0.1)
check("toggle: first press starts, release does nothing", r.events, ["start"])
r.p.down(); time.sleep(0.01); r.p.up(); time.sleep(0.1)
check("toggle: second press stops", r.events, ["start", "stop"])


# --- in-game settings (addon SavedVariables) -------------------------------------
from murmur.config import Config, with_ingame
from murmur.savedvars import SavedVars, clean, parse_savedvars
from murmur.watch import _is_wow, wow_running

LUA = """MurmurDB = {
	["words"] = {
		["fairy"] = "barry",
		["pipe test"] = "a\\"b\\\\c\\124d",
	},
	["rev"] = 3,
	["updated"] = 1732700000,
	["version"] = 1,
	["settings"] = {
		["sounds"] = false,
		["channel"] = "guild",
		["mode"] = "toggle",
	},
	["commands"] = {
		["gild"] = "/g",
		["bad"] = "nope",
	},
	["symbols"] = {
		["open quote"] = { ["text"] = "\\"", ["mode"] = "open" },
	},
}
-- comment
MurmurOther = { 1, 2, x = nil }
"""
db = parse_savedvars(LUA)
check("lua: numbers and strings", (db["rev"], db["words"]["fairy"]), (3, "barry"))
check("lua: escapes", db["words"]["pipe test"], 'a"b\\c|d')
check("lua: false stays False", db["settings"]["sounds"], False)
ing = clean(db)
check("clean: drops commands without a slash", ing["commands"], {"gild": "/g"})
check("clean: text-entry symbols", ing["symbols"], {"open quote": {"text": '"', "mode": "open"}})
check("lua: empty table", parse_savedvars("MurmurDB = {}"), {})
for bad in ("MurmurDB = {", 'MurmurDB = { ["a"] = }', "Other = {}"):
    try:
        parse_savedvars(bad)
        check(f"lua: rejects {bad!r}", "accepted", "error")
    except ValueError:
        check(f"lua: rejects {bad!r}", "error", "error")

base = Config(channel="sticky", sounds=True, mode="hold")
new = with_ingame(base, ing["settings"])
check("merge: in-game overrides config.toml", (new.channel, new.mode, new.sounds), ("guild", "toggle", False))
check("merge: base untouched", (base.channel, base.mode, base.sounds), ("sticky", "hold", True))
bad = with_ingame(base, {"channel": "nope", "sounds": "off", "key": 42})
check("merge: invalid values ignored", (bad.channel, bad.sounds, bad.key), ("sticky", True, base.key))
full = with_ingame(Config(), {
    "key": "f9", "mode": "toggle", "min_hold": 0.1, "release_tail": 0.4, "max_seconds": 20,
    "model": "small", "language": "no", "device": "cpu", "compute_type": "int8",
    "prompt": "names", "input_device": "USB microphone", "input": "xdotool", "open_key": "f12",
    "channel": "guild", "require_wow_focus": False, "sounds": False, "notify": "all",
    "library": "/tmp/custom-library.toml", "wow_dir": "/tmp/wow", "exit_with_wow": False,
})
check("merge: full in-game configuration",
      (full.key, full.min_hold, full.model, full.device, full.input_device, full.channel,
       full.require_wow_focus, full.library, full.wow_dir, full.exit_with_wow),
      ("f9", 0.1, "small", "cpu", "USB microphone", "guild", False,
       "/tmp/custom-library.toml", "/tmp/wow", False))
invalid_full = with_ingame(Config(), {"min_hold": -1, "device": "npu", "sounds": "false"})
check("merge: invalid full-config values are rejected",
      (invalid_full.min_hold, invalid_full.device, invalid_full.sounds), (0.35, "auto", True))

cleaned = clean({
    "settings": {"key": "f9", "min_hold": 0.2},
    "words": {"berry": "barry", "": "ignored", "bad": 1},
    "commands": {"guild": "/g", "bad": "g"},
    "symbols": {
        "open quote": {"text": '"', "mode": "open"},
        "pipe": "|",
        "bad": {"text": "x", "mode": "unknown"},
    },
})
check("SavedVariables: text-entry library shape",
      (cleaned["words"], cleaned["commands"], cleaned["symbols"]),
      ({"berry": "barry"}, {"guild": "/g"},
       {"open quote": {"text": '"', "mode": "open"}, "pipe": "|"}))

fx2 = TextFX(lib, extra_words={"fairy": "FAIRY"}, extra_commands={"assist": "/assist", "oops": "g"})
check("library: in-game word overrides library.toml", fx2.apply("the fairy says hi"), "the FAIRY says hi")
check("library: in-game command", fx2.apply("slash assist"), "/assist")
fx3 = TextFX(lib, extra_symbols={"open quote": {"text": '"', "mode": "open"}})
check("library: in-game symbol", fx3.apply("say open quote hi"), 'say "hi')

wow = tmp / "wow"
sv_dir = wow / "_forever_" / "WTF" / "Account" / "ACCT" / "SavedVariables"
sv_dir.mkdir(parents=True)
sv = SavedVars(str(wow))
check("watch file: nothing yet", sv.poll(), None)
(sv_dir / "Murmur.lua").write_text(LUA)
check("watch file: found and parsed", (sv.poll() or {}).get("rev"), 3)
check("watch file: unchanged -> None", sv.poll(), None)
time.sleep(0.01)
(sv_dir / "Murmur.lua").write_text(LUA.replace('["rev"] = 3', '["rev"] = 4'))
check("watch file: change noticed", (sv.poll() or {}).get("rev"), 4)
sv2 = SavedVars(str(wow / "_forever_"))
check("watch file: wow_dir may be the flavor folder", (sv2.poll() or {}).get("rev"), 4)
(sv_dir / "Murmur.lua").write_text("MurmurDB = {")
check("watch file: half-written file is skipped", sv.poll(), None)

for cmd, want in [(r"Z:\home\mike\World of Warcraft\_forever_\Wow.exe", True),
                  (r"C:\Program Files (x86)\World of Warcraft\_classic_era_\WowClassic.exe -launcherlogin", True),
                  ("/usr/bin/python -m murmur run", False),
                  ("sh /home/mike/murmur/bin/murmur wrap proton run Wow.exe", False),
                  ("/usr/bin/firefox https://wowhead.com", False)]:
    check(f"wow process match: {cmd[:40]}", _is_wow(cmd.replace(" ", "\0").encode()), want)
check("wow_running: bogus proc dir", wow_running(str(tmp / "no-proc")), False)
fake = tmp / "proc"
(fake / "1234").mkdir(parents=True)
(fake / "1234" / "cmdline").write_bytes(b"wine\0Z:\\games\\Wow.exe\0")
check("wow_running: sees a Wow.exe process", wow_running(str(fake)), True)
(fake / "1234" / "cmdline").write_bytes(b"bash\0")
check("wow_running: ignores others", wow_running(str(fake)), False)

print("\nFAILED" if failures else "\nall tests passed")
sys.exit(1 if failures else 0)
