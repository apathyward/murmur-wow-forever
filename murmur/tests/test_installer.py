import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from install_gui import (
    find_murmur_folders,
    install_addon,
    looks_like_wow_directory,
    package_instructions,
    set_wow_directory,
)


class InstallerTests(unittest.TestCase):
    def test_package_instructions_follow_distribution_family(self):
        self.assertIn("apt install", package_instructions({"ID": "ubuntu"}))
        self.assertIn("dnf install", package_instructions({"ID": "nobara", "ID_LIKE": "fedora"}))
        self.assertIn("your distribution", package_instructions({"ID": "unknown"}))

    def test_wow_directory_updates_without_losing_other_config(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = Path(temporary) / "config.toml"
            config.write_text('key = "insert"\nwow_dir = ""\n', encoding="utf-8")
            wow_dir = Path(temporary) / 'WoW "Forever"'

            set_wow_directory(config, wow_dir)

            saved = tomllib.loads(config.read_text(encoding="utf-8"))
            self.assertEqual(saved, {"key": "insert", "wow_dir": str(wow_dir)})

    def test_wow_directory_is_added_when_missing(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = Path(temporary) / "config.toml"
            config.write_text('key = "insert"\n', encoding="utf-8")

            set_wow_directory(config, Path(temporary) / "wow")

            saved = tomllib.loads(config.read_text(encoding="utf-8"))
            self.assertEqual(saved["wow_dir"], str(Path(temporary) / "wow"))

    def test_detects_similarly_named_addons(self):
        with tempfile.TemporaryDirectory() as temporary:
            addons = Path(temporary)
            (addons / "Murmur").mkdir()
            (addons / "Murmur-Old").mkdir()
            (addons / "Unrelated").mkdir()

            self.assertEqual(
                [path.name for path in find_murmur_folders(addons)],
                ["Murmur", "Murmur-Old"],
            )

    def test_recognizes_wow_flavor_root_and_parent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            flavor = root / "_forever_"
            (flavor / "Interface").mkdir(parents=True)

            self.assertTrue(looks_like_wow_directory(flavor))
            self.assertTrue(looks_like_wow_directory(root))
            self.assertFalse(looks_like_wow_directory(root / "unrelated"))

    def test_addon_replacement_keeps_timestamped_backup(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            addons = root / "AddOns"
            addons.mkdir()
            old = addons / "Murmur"
            old.mkdir()
            (old / "old.lua").write_text("old", encoding="utf-8")
            source = root / "source" / "Murmur"
            source.mkdir(parents=True)
            (source / "Murmur.toc").write_text("new", encoding="utf-8")

            backups = install_addon(addons, [old], source)

            self.assertEqual((addons / "Murmur" / "Murmur.toc").read_text(), "new")
            self.assertEqual(len(backups), 1)
            self.assertFalse((addons / "Murmur" / "old.lua").exists())
            self.assertEqual((backups[0][1] / "old.lua").read_text(), "old")

    def test_failed_addon_copy_restores_original(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            addons = root / "AddOns"
            addons.mkdir()
            old = addons / "Murmur"
            old.mkdir()
            (old / "old.lua").write_text("old", encoding="utf-8")

            with self.assertRaises(FileNotFoundError):
                install_addon(addons, [old], root / "missing-source")

            self.assertEqual((old / "old.lua").read_text(), "old")
            self.assertFalse(any(addons.glob(".Murmur.installing-*")))


if __name__ == "__main__":
    unittest.main()
