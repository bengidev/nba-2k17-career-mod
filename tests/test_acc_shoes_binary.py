import re
import struct
import unittest
from pathlib import Path

import patch_nba2k17_offline_currency as currency_patch

ROOT = Path(__file__).resolve().parent.parent
EXE_BAK = ROOT / "NBA 2K17" / "NBA2K17.exe.bak"
ACC_SHOES_C = ROOT / "mod_src" / "mod_accessories_shoes.c"


def _parse_pe_sections(exe_path: Path):
    with exe_path.open("rb") as f:
        hdr = f.read(4096)
    pe_off = struct.unpack_from("<I", hdr, 0x3C)[0]
    num_sec = struct.unpack_from("<H", hdr, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", hdr, pe_off + 20)[0]
    sec_off = pe_off + 24 + opt_sz
    secs = []
    for i in range(num_sec):
        s = sec_off + i * 40
        vsize, vaddr, rsize, roff = struct.unpack_from("<IIII", hdr, s + 8)
        secs.append((vaddr, vsize, roff, rsize))
    return secs


def _va_to_off(secs, va: int) -> int:
    rva = va - 0x140000000
    for vaddr, vsize, roff, rsize in secs:
        if vaddr <= rva < vaddr + max(vsize, rsize):
            return roff + (rva - vaddr)
    raise ValueError(f"VA 0x{va:x} not in any PE section")


class TestAccShoesBinary(unittest.TestCase):
    def test_validate_clothes_orig_bytes_match_exe_bak(self):
        src = ACC_SHOES_C.read_text(encoding="utf-8")
        m_va = re.search(r"#define\s+VA_VALIDATE_CLOTHES\s+0x([0-9a-fA-F]+)ULL", src)
        self.assertIsNotNone(m_va)
        va = int(m_va.group(1), 16)
        self.assertEqual(va, 0x1407A0510)

        m_bytes = re.search(
            r"kValidateClothesOrig\[\d+\]\s*=\s*\{([^}]+)\}", src
        )
        self.assertIsNotNone(m_bytes)
        expected = bytes(int(x.strip(), 16) for x in m_bytes.group(1).split(","))
        self.assertEqual(expected, bytes.fromhex("48 89 5c 24 08"))

        secs = _parse_pe_sections(EXE_BAK)
        off = _va_to_off(secs, va)
        with EXE_BAK.open("rb") as f:
            f.seek(off)
            actual = f.read(len(expected))
        self.assertEqual(actual, expected)

    def test_get_shoe_table_va_matches_exe_bak(self):
        src = ACC_SHOES_C.read_text(encoding="utf-8")
        m_va = re.search(r"GetShoeTableFn\)\(void \*\)game_va\(0x([0-9a-fA-F]+)ULL\)", src)
        self.assertIsNotNone(m_va)
        va = int(m_va.group(1), 16)
        self.assertEqual(va, 0x140BC8300)

        secs = _parse_pe_sections(EXE_BAK)
        off = _va_to_off(secs, va)
        expected = bytes.fromhex("48 8b 05 a1 de 94 08 c3")
        with EXE_BAK.open("rb") as f:
            f.seek(off)
            actual = f.read(len(expected))
        self.assertEqual(actual, expected)

    def test_all_32_color_getter_setter_vas_are_unique_and_non_padding(self):
        src = ACC_SHOES_C.read_text(encoding="utf-8")
        pairs = re.findall(
            r'\{\s*"(color_\d+_(?:home|away))"\s*,\s*(\d+)\s*,\s*0x([0-9a-fA-F]+)ULL\s*,\s*0x([0-9a-fA-F]+)ULL\s*\}',
            src,
        )
        self.assertEqual(len(pairs), 32)
        expected_names = {
            f"color_{idx}_{side}"
            for idx in range(16)
            for side in ("home", "away")
        }
        self.assertEqual({name for name, _, _, _ in pairs}, expected_names)
        for name, max_val, _, _ in pairs:
            self.assertEqual(int(max_val), 3, f"{name} expected max_val == 3")

        getters = [int(g, 16) for _, _, g, _ in pairs]
        setters = [int(s, 16) for _, _, _, s in pairs]
        self.assertEqual(len(set(getters)), 32, "Duplicate color getter VA found")
        self.assertEqual(len(set(setters)), 32, "Duplicate color setter VA found")

        secs = _parse_pe_sections(EXE_BAK)
        with EXE_BAK.open("rb") as f:
            for name, _, g_hex, s_hex in pairs:
                for va in (int(g_hex, 16), int(s_hex, 16)):
                    off = _va_to_off(secs, va)
                    f.seek(off)
                    b = f.read(32)
                    self.assertNotEqual(b[:1], b"\xcc", f"{name} VA 0x{va:x} points to int3 padding")
                    self.assertNotEqual(b[:1], b"\x90", f"{name} VA 0x{va:x} points to nop padding")
                    self.assertIn(0xC3, b, f"{name} VA 0x{va:x} has no ret (0xC3) within 32 bytes")

    def test_acc_slots_are_19_and_4_byte_aligned(self):
        src = ACC_SHOES_C.read_text(encoding="utf-8")
        slots = re.findall(
            r'\{\s*"([a-z_]+)"\s*,\s*(0x[0-9a-fA-F]+)\s*,\s*(\d+)\s*,\s*(0x[0-9a-fA-F]+)\s*,\s*(\d+)\s*\}',
            src,
        )
        self.assertEqual(len(slots), 19)
        for name, off_hex, sh_str, mask_hex, max_str in slots:
            off = int(off_hex, 16)
            sh = int(sh_str)
            mask = int(mask_hex, 16)
            max_val = int(max_str)
            self.assertEqual(off % 4, 0, f"{name} offset 0x{off:x} is not 4-byte aligned")
            self.assertGreaterEqual(off, 0x138)
            self.assertLessEqual(off, 0x148)
            self.assertLess(sh, 32)
            self.assertLessEqual(max_val, mask)

    def test_retail_shoe_db_and_loc_wstring_vas_match_exe_bak(self):
        src = ACC_SHOES_C.read_text(encoding="utf-8")
        expected_funcs = {
            "VA_GET_RETAIL_SHOE_DB": (0x140BC84E0, "48 8b 05 d1 dd 94 08 c3"),
            "VA_GET_LOC_WSTRING": (0x1412D8110, "48 89 5c 24 08 48 89 74"),
        }
        secs = _parse_pe_sections(EXE_BAK)
        with EXE_BAK.open("rb") as f:
            for name, (expected_va, hex_bytes) in expected_funcs.items():
                m_va = re.search(rf"#define\s+{name}\s+0x([0-9a-fA-F]+)ULL", src)
                self.assertIsNotNone(m_va, f"Missing {name} define in mod_accessories_shoes.c")
                va = int(m_va.group(1), 16)
                self.assertEqual(va, expected_va, f"{name} VA mismatch")

                expected = bytes.fromhex(hex_bytes)
                off = _va_to_off(secs, va)
                f.seek(off)
                actual = f.read(len(expected))
                self.assertEqual(actual, expected, f"{name} bytes mismatch at 0x{va:x}")

    def test_navmenu_offline_gate_orig_bytes_and_zero_currency_overlap(self):
        src = ACC_SHOES_C.read_text(encoding="utf-8")
        m_va = re.search(r"#define\s+VA_NAVMENU_OFFLINE_GATE\s+0x([0-9a-fA-F]+)ULL", src)
        self.assertIsNotNone(m_va)
        va = int(m_va.group(1), 16)
        self.assertEqual(va, 0x1407A9528)

        m_bytes = re.search(
            r"kNavMenuOfflineGateOrig\[\d+\]\s*=\s*\{([^}]+)\}", src
        )
        self.assertIsNotNone(m_bytes)
        expected = bytes(int(x.strip(), 16) for x in m_bytes.group(1).split(","))
        self.assertEqual(expected, bytes.fromhex("e8 e3 ce 20 00"))

        secs = _parse_pe_sections(EXE_BAK)
        off = _va_to_off(secs, va)
        with EXE_BAK.open("rb") as f:
            f.seek(off)
            actual = f.read(len(expected))
        self.assertEqual(actual, expected)

        gate_start = va
        gate_end = gate_start + len(expected)
        for entry in currency_patch.PATCHES:
            c_start = entry.va
            c_end = entry.va + len(entry.orig_bytes)
            overlaps = max(gate_start, c_start) < min(gate_end, c_end)
            self.assertFalse(
                overlaps,
                f"VA_NAVMENU_OFFLINE_GATE [0x{gate_start:x}, 0x{gate_end:x}) overlaps "
                f"{entry.name} [0x{c_start:x}, 0x{c_end:x})",
            )

    def test_mycourt_acc_hooks_orig_bytes_and_zero_currency_overlap(self):
        src = ACC_SHOES_C.read_text(encoding="utf-8")
        patch_specs = (
            ("VA_CREATE_MODE_MASK_138", 0x14070567D, "kCreateModeMaskOrig", "83 e0 0e"),
            ("VA_CREATE_MODE_CLEAR_ACC", 0x140705AC8, "kCreateModeClearAccOrig", "e8 73 d6 e6 ff"),
            ("VA_CREATE_MODE_CLEAR_ACC_M6", 0x140705AFB, "kCreateModeClearAccM6Orig", "e8 40 d6 e6 ff"),
            ("VA_CREATE_MODE_CLEAR_ACC_M45", 0x140705B2E, "kCreateModeClearAccM45Orig", "e8 0d d6 e6 ff"),
            ("VA_RUNTIME_ACC_SYNC_MYCOURT_JE", 0x140B164BA, "kRuntimeAccSyncMyCourtOrig", "0f 84 9a 00 00 00"),
            ("VA_SPAWN_ACC_SKIP_JE", 0x140A49850, "kSpawnAccSkipOrig", "75 10"),
            ("VA_SYNC_ALL_COURT_ACC_MYCOURT_JE", 0x140B163A6, "kSyncAllCourtAccMyCourtOrig", "0f 84 88 00 00 00"),
            ("VA_HIDE_ACC_NO_UNIFORM_JNE", 0x140A9F6E5, "kHideAccNoUniformOrig", "75 78"),
            ("VA_SKIN_DEPTH_BIAS_JNE", 0x140AB5C56, "kSkinDepthBiasOrig", "75 09"),
            ("VA_MYPLAYER_SAVE_TEX_UPLOAD_CALL", 0x140798301, "kMyPlayerSaveTexUploadOrig", "e8 8a 01 00 00"),
            ("VA_ENTER_MYCOURT_CALL_5818B0", 0x140BC625A, "kEnterMyCourtCallOrig", "e8 51 b6 9b ff"),
            ("VA_CREATE_MODE_PLAYER", 0x1407054B0, "kCreateModePlayerPrologue", "48 89 4c 24 08 53 57"),
            ("VA_APPLY_MODE_CLOTHES_SHOES", 0x140712080, "kApplyModeClothesPrologue", "40 53 41 57 48 83 ec 38"),
            ("VA_GET_ACCESSORY_COLOR", 0x140A29290, "kGetAccessoryColorPrologue", "48 89 5c 24 08"),
            ("VA_LOAD_NBA_HEADBAND", 0x140A2DF00, "kLoadNbaHeadbandPrologue", "40 53 57 41 56 48 83 ec 30"),
            ("VA_UPDATE_HEADBAND", 0x140AAE8C0, "kUpdateHeadbandPrologue", "48 89 5c 24 20 56 48 83 ec 30"),
        )
        secs = _parse_pe_sections(EXE_BAK)
        with EXE_BAK.open("rb") as f:
            for va_name, expected_va, orig_arr, expected_hex in patch_specs:
                m_va = re.search(rf"#define\s+{va_name}\s+0x([0-9a-fA-F]+)ULL", src)
                self.assertIsNotNone(m_va, f"Missing {va_name}")
                va = int(m_va.group(1), 16)
                self.assertEqual(va, expected_va, f"{va_name} VA mismatch")

                m_bytes = re.search(rf"{orig_arr}\[\d+\]\s*=\s*\{{([^}}]+)\}}", src)
                self.assertIsNotNone(m_bytes, f"Missing {orig_arr}")
                orig = bytes(int(x.strip(), 16) for x in m_bytes.group(1).split(","))
                self.assertEqual(orig, bytes.fromhex(expected_hex), f"{orig_arr} mismatch")

                off = _va_to_off(secs, va)
                f.seek(off)
                self.assertEqual(f.read(len(orig)), orig, f"{va_name} bytes mismatch in exe.bak")

                p_start = va
                p_end = va + len(orig)
                for entry in currency_patch.PATCHES:
                    c_start = entry.va
                    c_end = entry.va + len(entry.orig_bytes)
                    self.assertFalse(
                        max(p_start, c_start) < min(p_end, c_end),
                        f"{va_name} [0x{p_start:x}, 0x{p_end:x}) overlaps "
                        f"{entry.name} [0x{c_start:x}, 0x{c_end:x})",
                    )

        self.assertIn("0x8fffffffu", src.lower(), "Must mask +0x2e8 outfit mode bits when +0xb8 is NULL")
        self.assertNotIn("VA_MYCOURT_OFFLINE_UNIFORM_JE", src)
        self.assertNotIn("0x140b16a52", src.lower())
        m_skin_patched = re.search(
            r"kSkinDepthBiasPatched\[\d+\]\s*=\s*\{([^}]+)\}", src
        )
        self.assertIsNotNone(m_skin_patched, "Missing kSkinDepthBiasPatched")
        self.assertEqual(
            bytes(int(x.strip(), 16) for x in m_skin_patched.group(1).split(",")),
            b"\x90\x90",
        )
        self.assertIn('"SkinDepthBias"', src)
        m_save_upload_patched = re.search(
            r"kMyPlayerSaveTexUploadPatched\[\d+\]\s*=\s*\{([^}]+)\}", src
        )
        self.assertIsNotNone(m_save_upload_patched, "Missing kMyPlayerSaveTexUploadPatched")
        self.assertEqual(
            bytes(int(x.strip(), 16) for x in m_save_upload_patched.group(1).split(",")),
            b"\xb8\x01\x00\x00\x00",
        )
        self.assertIn('"MyPlayerSaveTexUpload"', src)
        proxy_src = (ROOT / "mod_src" / "dinput8_proxy.c").read_text(encoding="utf-8")
        m_startup = re.search(
            r"static\s+void\s+apply_startup_patches\s*\([^)]*\)\s*\{([^}]+)\}",
            proxy_src,
        )
        self.assertIsNotNone(m_startup, "Missing apply_startup_patches in dinput8_proxy.c")
        self.assertIn("acc_shoes_apply_offline_save_patch();", m_startup.group(1))
        self.assertRegex(
            src,
            r"typedef\s+void\s*\(\*UpdateHeadbandFn\)\s*\(\s*void\s*\*loader\s*,\s*void\s*\*model\s*,\s*void\s*\*arg3\s*\)",
        )
        self.assertRegex(
            src,
            r"static\s+void\s+hook_update_headband\s*\(\s*void\s*\*loader\s*,\s*void\s*\*model\s*,\s*void\s*\*arg3\s*\)",
        )

        helper_vas = (
            ("VA_GET_TEAM_UNIFORM_DESC", 0x1409F2BC0, "48 89 5c 24 08"),
            ("VA_APPEARANCE_CTX_GET_UNIFORM", 0x140A6FC00, "48 8b 41 70 c3"),
        )
        with EXE_BAK.open("rb") as f:
            for va_name, expected_va, expected_hex in helper_vas:
                m_va = re.search(rf"#define\s+{va_name}\s+0x([0-9a-fA-F]+)ULL", src)
                self.assertIsNotNone(m_va, f"Missing {va_name}")
                va = int(m_va.group(1), 16)
                self.assertEqual(va, expected_va, f"{va_name} VA mismatch")
                expected = bytes.fromhex(expected_hex)
                f.seek(_va_to_off(secs, va))
                self.assertEqual(f.read(len(expected)), expected, f"{va_name} bytes mismatch in exe.bak")

            f.seek(_va_to_off(secs, 0x140AAE8D0))
            self.assertEqual(f.read(5), bytes.fromhex("e8 4b e4 ff ff"))
            f.seek(_va_to_off(secs, 0x140AACD20))
            self.assertEqual(f.read(5), bytes.fromhex("4c 89 44 24 18"))

        game_api_src = (ROOT / "mod_src" / "game_api.c").read_text(encoding="utf-8")
        self.assertIn("0x146a06008ULL", game_api_src)
        self.assertIn("0x146a064d0ULL", game_api_src)
        with EXE_BAK.open("rb") as f:
            for insn_va, expected_target in ((0x140B2CE4B, 0x146A06008), (0x140B2CE73, 0x146A064D0)):
                f.seek(_va_to_off(secs, insn_va))
                insn = f.read(7)
                self.assertEqual(insn[:3], b"\x48\x8d\x0d")
                disp = struct.unpack_from("<i", insn, 3)[0]
                self.assertEqual(insn_va + 7 + disp, expected_target)


if __name__ == "__main__":
    unittest.main()
