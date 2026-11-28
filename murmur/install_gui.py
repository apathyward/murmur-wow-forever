#!/usr/bin/env python3
"""Graphical installer for the Murmur helper and WoW addon."""
from __future__ import annotations

import ctypes.util
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ADDON_SOURCE = ROOT / "addon" / "Murmur"


def release_directory_target(root: Path) -> Path:
    release_dir = root.parent
    if not release_dir.name.startswith("murmur-wow-forever-"):
        return root

    stable_dir = release_dir.with_name("murmur-wow-forever")
    if stable_dir.exists():
        raise FileExistsError(
            f"Cannot rename {release_dir} to {stable_dir}: the destination already exists. "
            "Move or rename the existing folder, then run the installer again."
        )
    return stable_dir / root.name


def normalize_release_directory(root: Path) -> Path:
    target = release_directory_target(root)
    if target != root:
        root.parent.rename(target.parent)
    return target


PACKAGE_COMMANDS = {
    "debian": "sudo apt install python3 python3-venv python3-tk libportaudio2 xclip xdotool libnotify-bin",
    "fedora": "sudo dnf install python3 python3-tkinter portaudio xclip xdotool libnotify",
    "arch": "sudo pacman -S python tk portaudio xclip xdotool libnotify",
    "opensuse": "sudo zypper install python3 python3-tk portaudio xclip xdotool libnotify-tools",
    "alpine": "sudo apk add python3 py3-tkinter portaudio xclip xdotool libnotify",
}


def read_os_release(path: Path = Path("/etc/os-release")) -> dict[str, str]:
    values = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for line in lines:
        key, separator, value = line.partition("=")
        if separator:
            values[key] = value.strip().strip('"').strip("'")
    return values


def package_instructions(os_release: dict[str, str] | None = None) -> str:
    release = os_release if os_release is not None else read_os_release()
    distro = release.get("ID", "").lower()
    like = release.get("ID_LIKE", "").lower().split()
    aliases = {
        "ubuntu": "debian",
        "linuxmint": "debian",
        "pop": "debian",
        "manjaro": "arch",
        "endeavouros": "arch",
        "opensuse-leap": "opensuse",
        "opensuse-tumbleweed": "opensuse",
    }
    family = next(
        (aliases.get(name, name) for name in (distro, *like)
         if aliases.get(name, name) in PACKAGE_COMMANDS),
        None,
    )
    if family:
        return PACKAGE_COMMANDS[family]
    return (
        "Install Python 3.11-3.13, its venv and Tkinter modules, PortAudio, "
        "xclip, xdotool, and libnotify using your distribution's package manager."
    )


def find_murmur_folders(addons_dir: Path) -> list[Path]:
    if not addons_dir.is_dir():
        return []
    return sorted(
        (path for path in addons_dir.iterdir()
         if path.is_dir() and "murmur" in path.name.casefold()),
        key=lambda path: path.name.casefold(),
    )


def looks_like_wow_directory(path: Path) -> bool:
    if not path.is_dir():
        return False
    if (path / "Interface").is_dir():
        return True
    return any(
        child.is_dir() and child.name.startswith("_") and (child / "Interface").is_dir()
        for child in path.iterdir()
    )


def set_wow_directory(config_path: Path, wow_dir: Path) -> None:
    content = config_path.read_text(encoding="utf-8")
    tomllib.loads(content)
    line = f"wow_dir = {json.dumps(str(wow_dir))}"
    if re.search(r"(?m)^\s*wow_dir\s*=", content):
        content = re.sub(r"(?m)^\s*wow_dir\s*=.*$", line, content, count=1)
    else:
        content = content.rstrip() + "\n\n" + line + "\n"
    config_path.write_text(content, encoding="utf-8")


def _backup_path(path: Path, stamp: str) -> Path:
    candidate = path.with_name(f"{path.name}.backup-{stamp}")
    suffix = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.backup-{stamp}-{suffix}")
        suffix += 1
    return candidate


def install_addon(
    addons_dir: Path, conflicts: list[Path], addon_source: Path | None = None
) -> list[tuple[Path, Path]]:
    addon_source = addon_source or ADDON_SOURCE
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backups: list[tuple[Path, Path]] = []
    staging = addons_dir / f".Murmur.installing-{stamp}"
    target = addons_dir / "Murmur"
    target_created = False
    try:
        for conflict in conflicts:
            backup = _backup_path(conflict, stamp)
            shutil.move(str(conflict), str(backup))
            backups.append((conflict, backup))
        shutil.copytree(addon_source, staging)
        staging.rename(target)
        target_created = True
    except (OSError, shutil.Error):
        if staging.exists():
            shutil.rmtree(staging)
        if target_created and target.exists():
            shutil.rmtree(target)
        for original, backup in reversed(backups):
            if backup.exists() and not original.exists():
                shutil.move(str(backup), str(original))
        raise
    return backups


class Installer:
    def __init__(self, tk, ttk, filedialog, messagebox):
        self.tk = tk
        self.ttk = ttk
        self.filedialog = filedialog
        self.messagebox = messagebox
        self.root = tk.Tk()
        self.root.title("Install Murmur")
        self.root.geometry("720x640")
        self.root.minsize(660, 580)
        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self.running = False

        container = ttk.Frame(self.root, padding=18)
        container.pack(fill="both", expand=True)
        header = ttk.Frame(container)
        header.pack(fill="x")
        ttk.Label(header, text="Install Murmur", font=("TkDefaultFont", 18, "bold")).pack(
            side="left", anchor="w"
        )
        self.install_button = ttk.Button(
            header, text="Install Murmur", command=self._start_install
        )
        self.install_button.pack(side="right")
        ttk.Label(
            container,
            text="Choose your WoW installation and AddOns folder. Python packages are installed "
                 "automatically; system package commands are shown for your Linux distribution.",
            wraplength=670,
        ).pack(anchor="w", pady=(5, 14))

        self.wow_var = tk.StringVar()
        self.addons_var = tk.StringVar()
        self._path_row(container, "WoW installation folder", self.wow_var, self._browse_wow)
        self._path_row(container, "WoW AddOns folder", self.addons_var, self._browse_addons)

        dependency_frame = ttk.LabelFrame(container, text="System dependencies", padding=10)
        dependency_frame.pack(fill="x", pady=(12, 8))
        distro = read_os_release().get("PRETTY_NAME", "Linux")
        ttk.Label(dependency_frame, text=f"Detected system: {distro}").pack(anchor="w")
        ttk.Label(
            dependency_frame,
            text="Install this command in a terminal if these packages are missing:",
            wraplength=640,
        ).pack(anchor="w", pady=(4, 5))
        self.command_var = tk.StringVar(value=package_instructions())
        ttk.Entry(dependency_frame, textvariable=self.command_var, state="readonly").pack(
            fill="x", pady=(0, 6)
        )
        ttk.Button(dependency_frame, text="Copy command", command=self._copy_command).pack(anchor="e")
        missing = [
            tool for tool in ("xclip", "xdotool", "notify-send")
            if shutil.which(tool) is None
        ]
        if ctypes.util.find_library("portaudio") is None:
            missing.append("PortAudio audio library")
        dependency_status = (
            "Missing: " + ", ".join(missing) if missing
            else "Common system tools and the PortAudio library are available."
        )
        self.dependency_status = dependency_status
        ttk.Label(dependency_frame, text=dependency_status, wraplength=640).pack(
            anchor="w", pady=(5, 0)
        )
        ttk.Label(
            container,
            text="The installer creates an isolated Python environment and installs Murmur's "
                 "Python packages. It does not run system package commands as administrator.",
            wraplength=670,
        ).pack(anchor="w", pady=(0, 10))

        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(container, textvariable=self.status_var).pack(anchor="w")
        self.log = tk.Text(container, height=10, wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True, pady=(5, 10))

        self.root.after(100, self._drain_events)

    def _path_row(self, parent, label, variable, browse):
        frame = self.ttk.Frame(parent)
        frame.pack(fill="x", pady=4)
        self.ttk.Label(frame, text=label).pack(anchor="w")
        controls = self.ttk.Frame(frame)
        controls.pack(fill="x", pady=(3, 0))
        self.ttk.Entry(controls, textvariable=variable).pack(side="left", fill="x", expand=True)
        self.ttk.Button(controls, text="Browse...", command=browse).pack(side="left", padx=(6, 0))

    def _browse_wow(self):
        selected = self.filedialog.askdirectory(title="Select the World of Warcraft folder")
        if selected:
            self.wow_var.set(selected)
            default_addons = Path(selected) / "Interface" / "AddOns"
            if not self.addons_var.get():
                self.addons_var.set(str(default_addons))

    def _browse_addons(self):
        selected = self.filedialog.askdirectory(title="Select the WoW AddOns folder")
        if selected:
            self.addons_var.set(selected)

    def _copy_command(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.command_var.get())
        self.status_var.set("Dependency command copied to clipboard.")

    def _start_install(self):
        if self.running:
            return
        wow_dir = Path(self.wow_var.get()).expanduser()
        addons_dir = Path(self.addons_var.get()).expanduser()
        if not wow_dir.is_dir():
            self.messagebox.showerror("Choose WoW folder", "Select an existing WoW installation folder.")
            return
        if not looks_like_wow_directory(wow_dir):
            if not self.messagebox.askyesno(
                "Check WoW folder",
                "This folder does not appear to contain WoW's Interface folder. Continue anyway?",
            ):
                return
        if not addons_dir.is_dir():
            self.messagebox.showerror("Choose AddOns folder", "Select an existing WoW AddOns folder.")
            return
        if not os.access(addons_dir, os.W_OK):
            self.messagebox.showerror(
                "AddOns folder is not writable",
                "Choose a folder your account can modify, or adjust its permissions before installing.",
            )
            return
        if addons_dir.name.casefold() != "addons" or addons_dir.parent.name.casefold() != "interface":
            if not self.messagebox.askyesno(
                "Check AddOns folder",
                "This folder is not named Interface/AddOns. Install Murmur here anyway?",
            ):
                return
        if not ADDON_SOURCE.is_dir() or not (ROOT / "install.sh").is_file():
            self.messagebox.showerror(
                "Installer files missing",
                "The installer must remain beside install.sh and the addon/ and helper/ folders.",
            )
            return

        try:
            release_directory_target(ROOT)
        except OSError as error:
            self.messagebox.showerror("Cannot use stable Murmur folder", str(error))
            return

        try:
            conflicts = find_murmur_folders(addons_dir)
        except OSError as error:
            self.messagebox.showerror("Could not inspect AddOns folder", str(error))
            return
        if conflicts:
            names = "\n".join(f"  - {path.name}" for path in conflicts)
            if not self.messagebox.askyesno(
                "Existing Murmur folder found",
                f"These existing folders may conflict:\n{names}\n\n"
                "Move them to timestamped backups, then install a fresh Murmur addon?",
            ):
                return

        self.running = True
        self.install_button.configure(state="disabled")
        self.status_var.set("Installing Murmur...")
        threading.Thread(
            target=self._install_worker, args=(wow_dir.resolve(), addons_dir.resolve(), conflicts),
            daemon=True,
        ).start()

    def _install_worker(self, wow_dir: Path, addons_dir: Path, conflicts: list[Path]):
        global ROOT, ADDON_SOURCE
        try:
            process = subprocess.Popen(
                ["sh", str(ROOT / "install.sh")],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert process.stdout is not None
            for line in process.stdout:
                self.events.put(("log", line.rstrip()))
            result = process.wait()
            if result:
                raise subprocess.CalledProcessError(result, process.args)

            backups = install_addon(addons_dir, conflicts)
            config_dir = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "murmur"
            set_wow_directory(config_dir / "config.toml", wow_dir)
            ROOT = normalize_release_directory(ROOT)
            ADDON_SOURCE = ROOT / "addon" / "Murmur"
            self.events.put(("done", "\n".join(f"{old} -> {backup}" for old, backup in backups)))
        except (OSError, UnicodeError, tomllib.TOMLDecodeError, subprocess.CalledProcessError) as error:
            self.events.put(("error", str(error)))

    def _drain_events(self):
        while True:
            try:
                kind, message = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self.log.configure(state="normal")
                self.log.insert("end", message + "\n")
                self.log.see("end")
                self.log.configure(state="disabled")
            elif kind == "done":
                self.running = False
                self.install_button.configure(state="normal")
                self.status_var.set("Murmur installed.")
                backups = f"\n\nExisting folders were backed up:\n{message}" if message else ""
                self.messagebox.showinfo(
                    "Installation complete",
                    "Murmur's helper and addon are installed. Use this launch option in Steam:\n\n"
                    f'"{ROOT / "bin" / "murmur"}" wrap %command%\n\n'
                    f"Run {ROOT / 'bin' / 'murmur'} check to verify setup.{backups}"
                    + ("\n\n" + self.dependency_status if self.dependency_status.startswith("Missing:") else ""),
                )
            elif kind == "error":
                self.running = False
                self.install_button.configure(state="normal")
                self.status_var.set("Installation failed.")
                self.messagebox.showerror("Installation failed", message)
        self.root.after(100, self._drain_events)

    def run(self):
        self.root.mainloop()


def main() -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print("Murmur's graphical installer needs Python Tkinter.")
        print("Install Python 3.11 or newer and its Tkinter package using your Linux package manager.")
        print(package_instructions())
        return 1
    Installer(tk, ttk, filedialog, messagebox).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
