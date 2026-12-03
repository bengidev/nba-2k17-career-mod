#!/usr/bin/env python3
"""Unit tests for mod_cli.wine_reg."""

import os
import tempfile
import unittest
from pathlib import Path

from mod_cli.wine_reg import install_dinput8_override, restore_user_reg


SAMPLE_USER_REG_LF = (
    "WINE REGISTRY Version 2\n"
    ";; All keys relative to REGISTRY\\\\User\\\\S-1-5-21-0-0-0-1000\n"
    "\n"
    "#arch=win64\n"
    "\n"
    "[AppEvents\\\\Schemes\\\\Apps\\\\.Default\\\\MailBeep\\\\.Default] 1793628979\n"
    "#time=1dd6ad4bafc2c30\n"
    '@="C:\\\\Windows\\\\Media\\\\Notify.wav"\n'
    "\n"
    "[Software\\\\Wine\\\\AppDefaults\\\\cxwget.exe\\\\DllOverrides] 1793628979\n"
    "#time=1dd6ad4bafc396e\n"
    '"wininet"="builtin"\n'
    "\n"
    "[Software\\\\Wine\\\\DllOverrides] 1794561678\n"
    "#time=1dd735056c4b802\n"
    '"nvapi64"=""\n'
    "\n"
    "[Software\\\\Wine\\\\Drivers\\\\winecoreaudio.drv] 1793727650\n"
    "#time=1dd6bba7799ac4c\n"
    '"Audio"="coreaudio"\n'
)


class TestWineReg(unittest.TestCase):
    def test_install_preserves_existing_overrides_and_creates_single_backup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            reg_path = Path(td) / "user.reg"
            backup_path = Path(td) / "user.reg.nba2k17mod.bak"
            reg_path.write_bytes(SAMPLE_USER_REG_LF.encode("utf-8"))

            status1 = install_dinput8_override(reg_path, backup_path)
            self.assertIn(status1, ("installed", "updated"))
            self.assertTrue(backup_path.exists())
            self.assertEqual(backup_path.read_bytes(), SAMPLE_USER_REG_LF.encode("utf-8"))

            updated = reg_path.read_text(encoding="utf-8")
            self.assertTrue(updated.startswith("WINE REGISTRY Version 2\n"))
            self.assertIn("#arch=win64\n", updated)
            self.assertIn('"nvapi64"=""\n', updated)
            self.assertIn('"dinput8"="native,builtin"\n', updated)
            self.assertIn('[Software\\\\Wine\\\\Drivers\\\\winecoreaudio.drv] 1793727650\n', updated)

            # Verify dinput8 is placed inside [Software\\Wine\\DllOverrides], not AppDefaults or Drivers
            dll_hdr = "[Software\\\\Wine\\\\DllOverrides] 1794561678\n"
            next_hdr = "[Software\\\\Wine\\\\Drivers\\\\winecoreaudio.drv] 1793727650\n"
            section_body = updated.split(dll_hdr, 1)[1].split(next_hdr, 1)[0]
            self.assertIn('"nvapi64"=""', section_body)
            self.assertIn('"dinput8"="native,builtin"', section_body)

            # Pin backup mtime and verify a second install call does not clobber backup or duplicate entry
            os.utime(backup_path, (1000000, 1000000))
            orig_mtime = backup_path.stat().st_mtime

            status2 = install_dinput8_override(reg_path, backup_path)
            self.assertEqual(status2, "already_installed")
            self.assertEqual(backup_path.stat().st_mtime, orig_mtime)
            self.assertEqual(backup_path.read_bytes(), SAMPLE_USER_REG_LF.encode("utf-8"))
            self.assertEqual(reg_path.read_text(encoding="utf-8").count('"dinput8"='), 1)

    def test_restore_reverts_exact_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            reg_path = Path(td) / "user.reg"
            backup_path = Path(td) / "user.reg.nba2k17mod.bak"
            original_bytes = SAMPLE_USER_REG_LF.encode("utf-8")
            reg_path.write_bytes(original_bytes)

            install_dinput8_override(reg_path, backup_path)
            self.assertNotEqual(reg_path.read_bytes(), original_bytes)

            status = restore_user_reg(reg_path, backup_path)
            self.assertEqual(status, "restored")
            self.assertEqual(reg_path.read_bytes(), original_bytes)

    def test_install_adds_dlloverrides_section_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            reg_path = Path(td) / "user.reg"
            backup_path = Path(td) / "user.reg.nba2k17mod.bak"
            content = (
                "WINE REGISTRY Version 2\n"
                ";; All keys relative to REGISTRY\\\\User\\\\S-1-5-21-0-0-0-1000\n"
                "\n"
                "#arch=win64\n"
                "\n"
                "[Console] 1793692593\n"
                "#time=1dd6b68d7bf3f4e\n"
                '"FaceName"="Consolas"\n'
            )
            reg_path.write_bytes(content.encode("utf-8"))

            status = install_dinput8_override(reg_path, backup_path)
            self.assertEqual(status, "installed")
            updated = reg_path.read_text(encoding="utf-8")
            self.assertIn("[Software\\\\Wine\\\\DllOverrides]\n", updated)
            self.assertIn('"dinput8"="native,builtin"\n', updated)
            self.assertIn('"FaceName"="Consolas"\n', updated)

    def test_install_preserves_crlf_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            reg_path = Path(td) / "user.reg"
            backup_path = Path(td) / "user.reg.nba2k17mod.bak"
            crlf_content = SAMPLE_USER_REG_LF.replace("\n", "\r\n")
            reg_path.write_bytes(crlf_content.encode("utf-8"))

            install_dinput8_override(reg_path, backup_path)
            raw = reg_path.read_bytes()
            self.assertIn(b'"dinput8"="native,builtin"\r\n', raw)
            # Ensure no bare LF was introduced
            self.assertEqual(raw.replace(b"\r\n", b"").find(b"\n"), -1)

    def test_install_updates_existing_dinput8_value(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            reg_path = Path(td) / "user.reg"
            backup_path = Path(td) / "user.reg.nba2k17mod.bak"
            content = SAMPLE_USER_REG_LF.replace(
                '"nvapi64"=""\n',
                '"dinput8"="builtin"\n"nvapi64"=""\n',
            )
            reg_path.write_bytes(content.encode("utf-8"))

            status = install_dinput8_override(reg_path, backup_path)
            self.assertEqual(status, "updated")
            updated = reg_path.read_text(encoding="utf-8")
            self.assertIn('"dinput8"="native,builtin"\n', updated)
            self.assertNotIn('"dinput8"="builtin"', updated)
            self.assertIn('"nvapi64"=""\n', updated)

    def test_missing_files_raise_file_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            reg_path = Path(td) / "missing.reg"
            backup_path = Path(td) / "missing.bak"
            with self.assertRaises(FileNotFoundError):
                install_dinput8_override(reg_path, backup_path)
            with self.assertRaises(FileNotFoundError):
                restore_user_reg(reg_path, backup_path)


if __name__ == "__main__":
    unittest.main()
