from __future__ import annotations

import argparse
import signal
import sys

from .util import log, remove_pid, running_pid, write_pid


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="path to config.toml")
    common.add_argument("--key", help="override the trigger key")
    common.add_argument("--mode", choices=["hold", "toggle"], help="override hold/toggle mode")
    common.add_argument("--input", choices=["paste", "xdotool", "type"], help="override how text is delivered")
    common.add_argument("--any-app", action="store_true", help="send text even if WoW isn't the active window")

    ap = argparse.ArgumentParser(prog="murmur", description="Push-to-talk voice chat for WoW on Linux")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("run", parents=[common], help="run the helper (default)")
    sub.add_parser("check", parents=[common], help="check your setup and exit")
    args = ap.parse_args(argv)
    cmd = args.cmd or "run"
    if args.cmd is None:  # bare `python -m murmur`
        args = ap.parse_args(["run", *(argv or [])])

    from .config import ConfigError, load_config

    try:
        cfg, cfg_path = load_config(args.config, {"key": args.key, "mode": args.mode, "input": args.input})
    except ConfigError as e:
        print(f"murmur: {e}", file=sys.stderr)
        return 2

    if cmd == "check":
        from .check import run_check

        run_check(cfg, cfg_path)
        return 0

    if running_pid():
        print(f"murmur: already running (pid {running_pid()})", file=sys.stderr)
        return 1
    write_pid()
    try:
        from .app import App

        app = App(cfg, any_app=args.any_app)
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(sig, lambda *_: app.stop_event.set())
        log(f"Murmur starting (config: {cfg_path})")
        app.run()
        log("Bye")
        return 0
    except Exception as e:
        log(f"Fatal: {e}")
        return 1
    finally:
        remove_pid()


if __name__ == "__main__":
    sys.exit(main())
