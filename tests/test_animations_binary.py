import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE_BAK = ROOT / "NBA 2K17" / "NBA2K17.exe.bak"
ANIM_C = ROOT / "mod_src" / "mod_animations.c"


def _parse_pe_sections(data: bytes):
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    num_sec = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", data, pe_off + 20)[0]
    image_base = struct.unpack_from("<Q", data, pe_off + 24 + 24)[0]
    sec_off = pe_off + 24 + opt_sz
    sections = []
    for i in range(num_sec):
        o = sec_off + i * 40
        name = data[o : o + 8].rstrip(b"\x00").decode("ascii", "ignore")
        vsize, rva, rsize, raw = struct.unpack_from("<IIII", data, o + 8)
        sections.append((name, rva, vsize, raw, rsize))
    return image_base, sections


class TestAnimationsBinary(unittest.TestCase):
    def test_all_68_getter_setter_vas_are_valid_non_padding_text(self):
        self.assertTrue(EXE_BAK.exists(), f"Missing {EXE_BAK}")
        self.assertTrue(ANIM_C.exists(), f"Missing {ANIM_C}")

        c_src = ANIM_C.read_text(encoding="utf-8")
        pattern = re.compile(
            r'\{\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*(\d+)\s*,\s*(0x[0-9a-fA-F]+|0)ULL\s*,\s*(0x[0-9a-fA-F]+|0)ULL\s*,\s*(?:0x[0-9a-fA-F]+|0)u\s*\}'
        )
        entries = pattern.findall(c_src)
        self.assertEqual(len(entries), 70, f"Expected 70 animation slots, found {len(entries)}")

        getter_vas = [int(e[3], 16) if e[3].startswith("0x") else 0 for e in entries]
        setter_vas = [int(e[4], 16) if e[4].startswith("0x") else 0 for e in entries]
        nonzero_getters = [v for v in getter_vas if v != 0]
        nonzero_setters = [v for v in setter_vas if v != 0]
        self.assertEqual(len(set(nonzero_getters)), 68, "Expected 68 unique non-zero getter VAs")
        self.assertEqual(len(set(nonzero_setters)), 68, "Expected 68 unique non-zero setter VAs")

        exe_data = EXE_BAK.read_bytes()
        image_base, sections = _parse_pe_sections(exe_data)
        text_secs = [s for s in sections if s[0] == ".text"]
        self.assertEqual(len(text_secs), 1, "Expected .text section in NBA2K17.exe.bak")
        _, t_rva, t_vsize, t_raw, t_rsize = text_secs[0]

        for name, category, max_val_str, getter_hex, setter_hex in entries:
            for kind, va_hex in (("getter", getter_hex), ("setter", setter_hex)):
                va = int(va_hex, 16) if va_hex.startswith("0x") else 0
                if va == 0:
                    self.assertIn(name, ("rhythm_dribble", "jumpshot_landing"))
                    continue
                rva = va - image_base
                self.assertGreaterEqual(rva, t_rva, f"{name} {kind} {va_hex} below .text")
                self.assertLess(rva, t_rva + t_vsize, f"{name} {kind} {va_hex} above .text")
                file_off = t_raw + (rva - t_rva)
                self.assertLess(file_off, t_raw + t_rsize, f"{name} {kind} {va_hex} out of raw .text")
                self.assertGreater(file_off, 0, f"{name} {kind} {va_hex} at file offset 0")
                prev_byte = exe_data[file_off - 1]
                self.assertIn(
                    prev_byte,
                    (0xCC, 0x90, 0xC3),
                    f"{name} {kind} {va_hex} not preceded by 0xCC/0x90/0xC3 (got {hex(prev_byte)})",
                )
                first_byte = exe_data[file_off]
                self.assertNotIn(
                    first_byte,
                    (0xCC, 0x90),
                    f"{name} {kind} {va_hex} points to padding byte {hex(first_byte)}",
                )
                window = exe_data[file_off : file_off + 96]
                self.assertIn(
                    0xC3,
                    window,
                    f"{name} {kind} {va_hex} has no ret (0xC3) within 96 bytes",
                )

    def test_ram_option_lookup_vas_match_expected_prologues(self):
        exe_data = EXE_BAK.read_bytes()
        image_base, sections = _parse_pe_sections(exe_data)
        text_secs = [s for s in sections if s[0] == ".text"]
        _, t_rva, _, t_raw, _ = text_secs[0]

        expected = {
            0x1410426B0: bytes.fromhex("833d29d35d0800"),  # VA_GET_ANIM_BANK
            0x141042FE0: bytes.fromhex("448b4918488b4120"),  # VA_GET_ANIM_ENTRY
            0x141043670: bytes.fromhex("488b15d9e45908"),  # VA_GET_FT_HASH
            0x1412D8110: bytes.fromhex("48895c24084889742410"),  # VA_GET_LOC_WSTRING
        }
        for va, prefix in expected.items():
            off = t_raw + ((va - image_base) - t_rva)
            self.assertEqual(
                exe_data[off : off + len(prefix)],
                prefix,
                f"Prologue mismatch at {hex(va)}",
            )

    def test_is_animation_owned_patch_prologue_and_career_offsets(self):
        exe_data = EXE_BAK.read_bytes()
        image_base, sections = _parse_pe_sections(exe_data)
        text_secs = [s for s in sections if s[0] == ".text"]
        _, t_rva, _, t_raw, _ = text_secs[0]

        owned_off = t_raw + ((0x140BF69A0 - image_base) - t_rva)
        self.assertEqual(
            exe_data[owned_off : owned_off + 6],
            bytes.fromhex("48895c240857"),
            "IsAnimationOwned prologue mismatch at 0x140bf69a0",
        )

        sync_start = t_raw + ((0x140BC33CE - image_base) - t_rva)
        sync_end = t_raw + ((0x140BC39F0 - image_base) - t_rva)
        sync_slice = exe_data[sync_start:sync_end]

        c_src = ANIM_C.read_text(encoding="utf-8")
        pattern = re.compile(
            r'\{\s*"([^"]+)"\s*,\s*"[^"]+"\s*,\s*\d+\s*,\s*(?:0x[0-9a-fA-F]+|0)ULL\s*,\s*(?:0x[0-9a-fA-F]+|0)ULL\s*,\s*(0x[0-9a-fA-F]+|0)u\s*\}'
        )
        entries = pattern.findall(c_src)
        self.assertEqual(len(entries), 70)
        for name, off_str in entries:
            off_val = int(off_str, 16) if off_str.startswith("0x") else int(off_str, 10)
            if off_val == 0:
                self.assertIn(name, ("best_hand", "best_dunk_hand"))
                continue
            self.assertIn(
                struct.pack("<I", off_val),
                sync_slice,
                f"CareerData offset {off_str} for {name} not found in 0x140bc33ce..0x140bc39f0",
            )


if __name__ == "__main__":
    unittest.main()
