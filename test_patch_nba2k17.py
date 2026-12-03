#!/usr/bin/env python3
"""Unit tests for patch_nba2k17_offline_currency.py."""

import os
import struct
import tempfile
import unittest
from pathlib import Path

import patch_nba2k17_offline_currency as patcher


def make_synthetic_pe() -> bytearray:
    buf = bytearray(0x1678300)
    buf[0:2] = b"MZ"
    struct.pack_into("<I", buf, 0x3C, 0x130)
    buf[0x130:0x134] = b"PE\x00\x00"
    for p in patcher.PATCHES:
        buf[p.ra : p.ra + len(p.orig_bytes)] = p.orig_bytes
    # Sentinel pattern for the 280-byte archetype cap table (must remain untouched)
    buf[0x16781B0 : 0x16782C8] = bytes([0xA5] * 280)
    return buf


class TestPatchNBA2K17(unittest.TestCase):
    def test_apply_verify_idempotent_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "NBA2K17.exe"
            bak = Path(td) / "NBA2K17.exe.bak"
            raw = bytes(make_synthetic_pe())
            exe.write_bytes(raw)
            orig_sha = patcher.sha256_bytes(raw)

            self.assertTrue(
                all(s == "original" for _, s in patcher.inspect_bytes(exe.read_bytes()))
            )

            res1 = patcher.apply_patches(
                exe, bak, expected_orig_sha256=orig_sha, check_process=False
            )
            self.assertEqual(res1["status"], "patched")
            self.assertTrue(bak.exists())
            self.assertEqual(patcher.sha256_file(bak), orig_sha)

            patched_bytes = exe.read_bytes()
            self.assertEqual(len(patched_bytes), len(raw))
            self.assertEqual(
                patched_bytes[0x16781B0 : 0x16782C8], raw[0x16781B0 : 0x16782C8]
            )
            self.assertTrue(
                all(s == "patched" for _, s in patcher.inspect_bytes(patched_bytes))
            )
            cs_off = patcher.pe_checksum_offset(patched_bytes)
            stored_cs = struct.unpack_from("<I", patched_bytes, cs_off)[0]
            self.assertEqual(stored_cs, patcher.calc_pe_checksum(patched_bytes))

            res2 = patcher.apply_patches(
                exe, bak, expected_orig_sha256=orig_sha, check_process=False
            )
            self.assertEqual(res2["status"], "already_patched")
            self.assertEqual(patcher.sha256_file(bak), orig_sha)

            res3 = patcher.restore_backup(
                exe, bak, expected_orig_sha256=orig_sha, check_process=False
            )
            self.assertEqual(res3["status"], "restored")
            self.assertEqual(patcher.sha256_file(exe), orig_sha)
            self.assertTrue(
                all(s == "original" for _, s in patcher.inspect_bytes(exe.read_bytes()))
            )

    def test_refuses_mismatched_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "NBA2K17.exe"
            bak = Path(td) / "NBA2K17.exe.bak"
            buf = make_synthetic_pe()
            buf[patcher.PATCHES[0].ra] ^= 0xFF
            exe.write_bytes(buf)
            before_sha = patcher.sha256_file(exe)

            with self.assertRaises(ValueError):
                patcher.apply_patches(
                    exe, bak, expected_orig_sha256=None, check_process=False
                )
            self.assertFalse(bak.exists())
            self.assertEqual(patcher.sha256_file(exe), before_sha)

    def test_does_not_clobber_existing_backup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "NBA2K17.exe"
            bak = Path(td) / "NBA2K17.exe.bak"
            raw = bytes(make_synthetic_pe())
            exe.write_bytes(raw)
            bak.write_bytes(raw)
            os.utime(bak, (1000000, 1000000))
            orig_mtime = bak.stat().st_mtime
            orig_sha = patcher.sha256_bytes(raw)

            res = patcher.apply_patches(
                exe, bak, expected_orig_sha256=orig_sha, check_process=False
            )
            self.assertEqual(res["status"], "patched")
            self.assertEqual(bak.stat().st_mtime, orig_mtime)
            self.assertEqual(patcher.sha256_file(bak), orig_sha)


if __name__ == "__main__":
    unittest.main()
