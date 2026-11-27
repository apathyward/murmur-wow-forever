from __future__ import annotations

import os
import threading
import time

from .config import CHANNELS, Config, with_ingame
from .feedback import Feedback
from .hotkey import KeyTrigger, PushToTalk
from .inject import Injector, parse_combo, wow_is_frontmost, frontmost_title
from .speech import SAMPLE_RATE, Recorder, Transcriber
from .savedvars import SavedVars, clean
from .textfx import LibraryError, TextFX
from .util import log
from .watch import wow_running

CHAT_LIMIT = 255
POLL_SECONDS = 2.0        # how often the in-game settings file and the WoW process are checked
WOW_EXIT_DELAY = 15.0     # quit this long after WoW has gone away
WOW_START_GRACE = 300.0   # when started by `murmur wrap`: quit if WoW never shows up in this time


class App:
    IDLE, RECORDING, FINALIZING = "idle", "recording", "finalizing"

    def __init__(self, cfg: Config, any_app: bool = False):
        self.base_cfg = cfg  # config.toml; in-game settings are layered on top of it
        self.any_app = any_app
        self.sv = SavedVars(cfg.wow_dir)
        data = self.sv.poll()
        ingame = clean(data) if data is not None else {
            "rev": 0, "settings": {}, "words": {}, "commands": {}, "symbols": {}}
        if data is not None:
            log(f"Loaded in-game settings (rev {ingame['rev']}) from {self.sv.path}")
        self._pending: dict | None = None
        self.cfg = cfg = with_ingame(cfg, ingame["settings"])
        self.fx = self._build_fx(cfg, ingame)
        self.fb = Feedback(cfg.sounds, cfg.notify)
        self.recorder = Recorder(cfg.input_device)
        self.stt = Transcriber(cfg)
        self._model_generation = 0
        self.injector = Injector(cfg.input)
        self.open_combo = parse_combo(cfg.open_key)
        if self.open_combo is None and cfg.open_key.strip().lower() != "none":
            log(f"Can't parse open_key '{cfg.open_key}'; using enter")
            self.open_combo = parse_combo("enter")
        self.channel_prefix = None if cfg.channel == "sticky" else CHANNELS[cfg.channel]

        self.state = self.IDLE
        self.ready = threading.Event()
        self.stop_event = threading.Event()
        self._started_at = 0.0
        self._max_timer: threading.Timer | None = None
        self._lock = threading.RLock()

        self.ptt = PushToTalk(cfg.mode, self._begin, self._end, lambda: self.state == self.RECORDING,
                              tail=cfg.release_tail)
        self.trigger = KeyTrigger(cfg.key, self.ptt.down, self.ptt.up, busy=self.injector.busy.is_set)
        self._running = False

    # -- lifecycle ---------------------------------------------------------

    def run(self) -> None:
        self._request_model_load(self.cfg)
        threading.Thread(target=self._watch_loop, daemon=True).start()
        self.trigger.start()
        self._running = True
        self.stop_event.wait()
        self.trigger.stop()
        self._running = False

    # -- in-game settings and the WoW watchdog -----------------------------

    def _build_fx(self, cfg: Config, ingame: dict) -> TextFX:
        return TextFX(cfg.library_path(), extra_words=ingame["words"],
                      extra_commands=ingame["commands"], extra_symbols=ingame["symbols"])

    def _apply_ingame(self, ingame: dict) -> bool:
        """Switch to new in-game settings; False if busy (try again when idle)."""
        with self._lock:
            if self.state != self.IDLE:
                return False
            try:
                new = with_ingame(self.base_cfg, ingame["settings"])
                fx = self._build_fx(new, ingame)
            except LibraryError as e:
                log(f"In-game settings not applied, library problem: {e}")
                return True

            old = self.cfg
            model_changed = (new.model, new.device, new.compute_type) != (
                old.model, old.device, old.compute_type)
            key_changed = new.key != old.key
            next_trigger = None
            if key_changed:
                try:
                    next_trigger = KeyTrigger(new.key, self.ptt.down, self.ptt.up,
                                              busy=self.injector.busy.is_set)
                except (ImportError, ValueError) as e:
                    log(f"In-game key setting not applied: {e}")
                    new.key = old.key
                    key_changed = False

            self.cfg = new
            self.fx = fx
            self.fb.sounds, self.fb.notify = new.sounds, new.notify
            self.channel_prefix = None if new.channel == "sticky" else CHANNELS[new.channel]
            self.ptt.mode = new.mode
            self.ptt.tail = new.release_tail
            self.injector.set_method(new.input)
            self.open_combo = parse_combo(new.open_key)
            if self.open_combo is None and new.open_key.strip().lower() != "none":
                log(f"Can't parse open_key '{new.open_key}'; using enter")
                self.open_combo = parse_combo("enter")
            self.sv.wow_dir = new.wow_dir
            if new.input_device != old.input_device:
                self.recorder = Recorder(new.input_device)
            self.stt.cfg = new
            if key_changed and next_trigger is not None:
                previous = self.trigger
                previous.stop()
                try:
                    if self._running:
                        next_trigger.start()
                    self.trigger = next_trigger
                except Exception as e:
                    self.trigger = previous
                    self.cfg.key = old.key
                    try:
                        previous.start()
                    except Exception as restore_error:
                        self.fb.error(f"Could not restore the previous Murmur key listener: {restore_error}")
                    log(f"In-game key setting could not be activated: {e}")
            if model_changed:
                self._request_model_load(new)
        self.fb.info(f"In-game settings applied (rev {ingame['rev']}): {len(ingame['settings'])} settings, "
                     f"{len(ingame['words'])} words, {len(ingame['commands'])} commands, "
                     f"{len(ingame['symbols'])} symbols")
        return True

    def _poll_ingame(self) -> None:
        try:
            data = self.sv.poll()
        except Exception as e:  # never let an odd file kill the watcher
            log(f"Checking in-game settings failed: {e}")
            return
        if data is not None:
            self._pending = clean(data)
        if self._pending is not None and self._apply_ingame(self._pending):
            self._pending = None

    def _watch_loop(self) -> None:
        keep = bool(os.environ.get("MURMUR_KEEP"))
        wrapped = bool(os.environ.get("MURMUR_WRAPPED"))
        began = time.monotonic()
        seen, gone_since = False, None
        while not self.stop_event.wait(POLL_SECONDS):
            self._poll_ingame()
            if not self.cfg.exit_with_wow or keep:
                continue
            now = time.monotonic()
            if wow_running():
                seen, gone_since = True, None
            elif seen:
                gone_since = gone_since or now
                if now - gone_since >= WOW_EXIT_DELAY:
                    log("WoW has closed; Murmur is exiting")
                    self.stop_event.set()
                    return
            elif wrapped and now - began >= WOW_START_GRACE:
                log("WoW never started; Murmur is exiting")
                self.stop_event.set()
                return

    def _request_model_load(self, cfg: Config) -> None:
        with self._lock:
            self._model_generation += 1
            generation = self._model_generation
            self.ready.clear()
        threading.Thread(target=self._load_model, args=(cfg, generation), daemon=True).start()

    def _load_model(self, cfg: Config, generation: int) -> None:
        transcriber = Transcriber(cfg)
        try:
            transcriber.load()
        except Exception as e:
            with self._lock:
                if generation == self._model_generation:
                    if self.stt.model is None:
                        self.fb.error(f"Could not load the speech model: {e}")
                        self.stop_event.set()
                    else:
                        self.fb.error(f"Could not load the new speech model: {e}; keeping the current model")
                        self.ready.set()
            return
        with self._lock:
            if generation != self._model_generation:
                return
            self.stt = transcriber
            self.ready.set()
            current = self.cfg
        verb = "Hold" if current.mode == "hold" else "Press"
        log(f"Ready. {verb} '{current.key}' to talk (mode={current.mode}, input={current.input}).")

    # -- recording ---------------------------------------------------------

    def _begin(self) -> None:
        with self._lock:
            if not self.ready.is_set():
                self.fb.error("Murmur is still loading the speech model")
                return
            if self.state != self.IDLE:
                log(f"Busy ({self.state}); ignoring press")
                return
            try:
                self.recorder.start()
            except Exception as e:
                self.fb.error(f"Could not open the microphone: {e}")
                return
            self.state = self.RECORDING
            self._started_at = time.monotonic()
            self._max_timer = threading.Timer(self.cfg.max_seconds, self._auto_stop)
            self._max_timer.daemon = True
            self._max_timer.start()
            self.fb.start()
            log("Recording...")

    def _auto_stop(self) -> None:
        log("Max duration reached, stopping")
        self._end()

    def _end(self) -> None:
        with self._lock:
            if self.state != self.RECORDING:
                return
            self.state = self.FINALIZING
            if self._max_timer:
                self._max_timer.cancel()
                self._max_timer = None
        audio = self.recorder.stop()
        seconds = audio.size / SAMPLE_RATE
        tail = self.cfg.release_tail if self.cfg.mode == "hold" else 0.0
        if seconds - tail < self.cfg.min_hold:  # measure the hold itself, not the release tail
            log(f"Too short ({max(seconds - tail, 0):.2f}s held), ignored")
            self.state = self.IDLE
            return
        self.fb.stop()
        log(f"Recorded {seconds:.1f}s, transcribing...")
        threading.Thread(target=self._finish, args=(audio,), daemon=True).start()

    # -- text --------------------------------------------------------------

    def prepare(self, text: str) -> str:
        out = self.fx.apply(text)
        if self.channel_prefix and out and not out.startswith("/"):
            out = f"{self.channel_prefix} {out}"
        return out.replace("\n", " ").strip()

    def _finish(self, audio) -> None:
        try:
            t0 = time.monotonic()
            try:
                text = self.stt.transcribe(audio)
            except Exception as e:
                self.fb.error(f"Transcription failed: {e}")
                return
            ms = int((time.monotonic() - t0) * 1000)
            if not text:
                self.fb.error(f"Nothing heard ({ms}ms)")
                return
            final = self.prepare(text)
            log(f"Heard ({ms}ms): {text}")
            if final != text:
                log(f"Sending: {final}")
            if not final:
                self.fb.error("Nothing left to send after rewriting")
                return
            if len(final) > CHAT_LIMIT:
                log(f"Warning: {len(final)} characters; WoW chat keeps only {CHAT_LIMIT}")
            if self.cfg.require_wow_focus and not self.any_app and wow_is_frontmost() is False:
                self.fb.error(f"WoW isn't the active window ({frontmost_title()}); nothing sent")
                return
            try:
                self.injector.deliver(final, self.open_combo)
            except Exception as e:
                self.fb.error(f"Could not send the text: {e}")
                return
            self.fb.sent(final)
            log("Sent")
        finally:
            self.state = self.IDLE
