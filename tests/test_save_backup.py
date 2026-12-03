#!/usr/bin/env python3
"""Unit tests for mod_cli.save_backup."""

import tempfile
import unittest
from pathlib import Path

from mod_cli.save_backup import backup_saves, restore_saves


class TestSaveBackup(unittest.TestCase):
    def test_backup_and_restore_saves(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            remote_dir = root / "remote"
            remote_dir.mkdir()
            backup_root = root / "save_backups"

            orig_files = {
                "userdata": b"\x01\x02\x03userdata-payload" * 100,
                "userdatatattoos": b"\xaa\xbb\xcctattoos-payload" * 50,
                "savedescriptions": b"MyCAREER SG 6-5",
                "settings": b"\x00\xffsettings",
            }
            for name, payload in orig_files.items():
                (remote_dir / name).write_bytes(payload)

            backup_dir = backup_saves(remote_dir, backup_root)
            self.assertTrue(backup_dir.is_dir())
            self.assertEqual(backup_dir.parent, backup_root)

            # Verify all files copied byte-for-byte and no temp dirs/files remain
            for name, payload in orig_files.items():
                backed_up = backup_dir / name
                self.assertTrue(backed_up.is_file(), f"Missing {name} in backup")
                self.assertEqual(backed_up.read_bytes(), payload)

            leftovers = [p.name for p in backup_root.iterdir() if ".tmp" in p.name]
            self.assertEqual(leftovers, [])

            # Mutate remote_dir: overwrite userdata, delete userdatatattoos
            (remote_dir / "userdata").write_bytes(b"corrupted")
            (remote_dir / "userdatatattoos").unlink()

            restored = restore_saves(backup_dir, remote_dir)
            self.assertEqual(sorted(restored), sorted(orig_files.keys()))
            for name, payload in orig_files.items():
                self.assertEqual((remote_dir / name).read_bytes(), payload)

            remote_leftovers = [p.name for p in remote_dir.iterdir() if ".tmp" in p.name]
            self.assertEqual(remote_leftovers, [])

    def test_multiple_backups_create_distinct_directories(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            remote_dir = root / "remote"
            remote_dir.mkdir()
            backup_root = root / "save_backups"
            (remote_dir / "userdata").write_bytes(b"v1")

            b1 = backup_saves(remote_dir, backup_root)
            (remote_dir / "userdata").write_bytes(b"v2")
            b2 = backup_saves(remote_dir, backup_root)

            self.assertNotEqual(b1, b2)
            self.assertEqual((b1 / "userdata").read_bytes(), b"v1")
            self.assertEqual((b2 / "userdata").read_bytes(), b"v2")

    def test_missing_directories_raise_file_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(FileNotFoundError):
                backup_saves(root / "nonexistent_remote", root / "backups")
            with self.assertRaises(FileNotFoundError):
                restore_saves(root / "nonexistent_backup", root / "remote")


if __name__ == "__main__":
    unittest.main()
