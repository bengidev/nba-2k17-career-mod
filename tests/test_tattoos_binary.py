import re
import struct
import unittest
from pathlib import Path

import patch_nba2k17_offline_currency as currency_patch

ROOT = Path(__file__).resolve().parent.parent
EXE_BAK = ROOT / "NBA 2K17" / "NBA2K17.exe.bak"
TATTOOS_C = ROOT / "mod_src" / "mod_tattoos.c"


def _parse_pe_sections(exe_path: Path):
    with exe_path.open("rb") as f:
        hdr = f.read(4096)
    pe_off = struct.unpack_from("<I", hdr, 0x3C)[0]
    num_sec = struct.unpack_from("<H", hdr, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", hdr, pe_off + 20)[0]
    image_base = struct.unpack_from("<Q", hdr, pe_off + 24 + 24)[0]
    sec_off = pe_off + 24 + opt_sz
    secs = []
    for i in range(num_sec):
        s = sec_off + i * 40
        name = hdr[s : s + 8].rstrip(b"\x00").decode("ascii", "ignore")
        vsize, vaddr, rsize, roff = struct.unpack_from("<IIII", hdr, s + 8)
        secs.append((name, image_base + vaddr, vsize, roff, rsize))
    return secs


def _va_to_off(secs, va: int) -> int:
    for _, sec_va, vsize, roff, rsize in secs:
        if sec_va <= va < sec_va + max(vsize, rsize):
            return roff + (va - sec_va)
    raise ValueError(f"VA 0x{va:x} not in any PE section")


class TestTattoosBinary(unittest.TestCase):
    def test_tattoo_menu_gate_orig_bytes_match_exe_bak(self):
        src = TATTOOS_C.read_text(encoding="utf-8")
        m_va = re.search(r"#define\s+VA_TATTOO_MENU_GATE\s+0x([0-9a-fA-F]+)ULL", src)
        self.assertIsNotNone(m_va)
        va = int(m_va.group(1), 16)
        self.assertEqual(va, 0x140D273BC)

        m_bytes = re.search(r"kTattooMenuGateOrig\[\d+\]\s*=\s*\{([^}]+)\}", src)
        self.assertIsNotNone(m_bytes)
        expected = bytes(int(x.strip(), 16) for x in m_bytes.group(1).split(","))
        self.assertEqual(expected, bytes.fromhex("0f 85 17 01 00 00"))

        secs = _parse_pe_sections(EXE_BAK)
        off = _va_to_off(secs, va)
        with EXE_BAK.open("rb") as f:
            f.seek(off)
            actual = f.read(len(expected))
        self.assertEqual(actual, expected)

    def test_all_9_tattoo_engine_prologues_match_exe_bak(self):
        src = TATTOOS_C.read_text(encoding="utf-8")
        expected_funcs = {
            "VA_TATTOO_GET_POS": (0x140797EB0, "48 85 c9 74 3e"),
            "VA_TATTOO_GET_ROT": (0x140797F60, "48 85 c9 74 64"),
            "VA_TATTOO_GET_SCALE": (0x140797FD0, "48 85 c9 74 3f"),
            "VA_TATTOO_CLEAR": (0x140798020, "48 85 c9 74 11 81 61 08"),
            "VA_TATTOO_SET_POS": (0x140798040, "4c 8b d1 48 85 c9 74 7c"),
            "VA_TATTOO_SET_ROT": (0x1407980D0, "4c 8b c1 48 85 c9 0f 84"),
            "VA_TATTOO_SET_SCALE": (0x140798160, "4c 8b d1 48 85 c9 74 7d"),
            "VA_TATTOO_GET_IFF": (0x140A6B7A0, "40 55 48 8d ac 24 a0 dc"),
            "VA_TATTOO_MARK_DIRTY": (0x140797950, "89 91 a4 af 01 00 c3"),
        }

        secs = _parse_pe_sections(EXE_BAK)
        with EXE_BAK.open("rb") as f:
            for name, (expected_va, hex_prologue) in expected_funcs.items():
                m_va = re.search(rf"#define\s+{name}\s+0x([0-9a-fA-F]+)ULL", src)
                self.assertIsNotNone(m_va, f"Missing {name} define in mod_tattoos.c")
                va = int(m_va.group(1), 16)
                self.assertEqual(va, expected_va, f"{name} VA mismatch")

                expected = bytes.fromhex(hex_prologue)
                off = _va_to_off(secs, va)
                f.seek(off)
                actual = f.read(len(expected))
                self.assertEqual(actual, expected, f"{name} prologue mismatch at 0x{va:x}")

    def test_tattoo_hash_table_non_zero_and_inventory_bounds(self):
        src = TATTOOS_C.read_text(encoding="utf-8")
        self.assertNotIn("1423e7bd0", src.lower(), "Must never touch 0x1423e7bd0")

        secs = _parse_pe_sections(EXE_BAK)
        hash_va = 0x141C1CE80
        hash_count = 0x48C
        off = _va_to_off(secs, hash_va)
        with EXE_BAK.open("rb") as f:
            f.seek(off)
            raw = f.read(hash_count * 4)
        self.assertEqual(len(raw), hash_count * 4)
        hashes = struct.unpack(f"<{hash_count}I", raw)
        self.assertTrue(all(h != 0 for h in hashes), "Found zero entry in tattoo hash table")
        self.assertEqual(len(set(hashes)), hash_count, "Duplicate entry in tattoo hash table")

        inv_arr = 0x143C03130
        inv_cnt = 0x144BB4A70
        self.assertLessEqual(inv_arr + 1163 * 0xBB0, inv_cnt)

    def test_zero_overlap_with_offline_currency_patches(self):
        src = TATTOOS_C.read_text(encoding="utf-8")
        m_va = re.search(r"#define\s+VA_TATTOO_MENU_GATE\s+0x([0-9a-fA-F]+)ULL", src)
        self.assertIsNotNone(m_va)
        gate_start = int(m_va.group(1), 16)
        gate_end = gate_start + 6

        for entry in currency_patch.PATCHES:
            c_start = entry.va
            c_end = entry.va + len(entry.orig_bytes)
            overlaps = max(gate_start, c_start) < min(gate_end, c_end)
            self.assertFalse(
                overlaps,
                f"VA_TATTOO_MENU_GATE [0x{gate_start:x}, 0x{gate_end:x}) overlaps "
                f"{entry.name} [0x{c_start:x}, 0x{c_end:x})",
            )

    def test_rebuild_tattoo_offline_orig_bytes_and_zero_currency_overlap(self):
        src = TATTOOS_C.read_text(encoding="utf-8")
        m_va = re.search(r"#define\s+VA_REBUILD_TATTOO_OFFLINE\s+0x([0-9a-fA-F]+)ULL", src)
        self.assertIsNotNone(m_va)
        va = int(m_va.group(1), 16)
        self.assertEqual(va, 0x1409A8B69)

        m_bytes = re.search(r"kRebuildTattooOfflineOrig\[\d+\]\s*=\s*\{([^}]+)\}", src)
        self.assertIsNotNone(m_bytes)
        orig = bytes(int(x.strip(), 16) for x in m_bytes.group(1).split(","))
        self.assertEqual(orig, bytes.fromhex("75 18"))

        secs = _parse_pe_sections(EXE_BAK)
        off = _va_to_off(secs, va)
        with EXE_BAK.open("rb") as f:
            f.seek(off)
            self.assertEqual(f.read(len(orig)), orig)

        p_start = va
        p_end = va + len(orig)
        for entry in currency_patch.PATCHES:
            c_start = entry.va
            c_end = entry.va + len(entry.orig_bytes)
            self.assertFalse(
                max(p_start, c_start) < min(p_end, c_end),
                f"VA_REBUILD_TATTOO_OFFLINE [0x{p_start:x}, 0x{p_end:x}) overlaps "
                f"{entry.name} [0x{c_start:x}, 0x{c_end:x})",
            )

    def test_3d_tattoo_compositor_patches_rts_and_staging_match_exe_bak(self):
        src = TATTOOS_C.read_text(encoding="utf-8")
        patch_specs = (
            ("VA_EDIT_MP_UNLOAD_PLAYERCREATE", 0x140D0FC93, "kEditMpUnloadPlayercreateOrig", "e8 d8 c3 a0 ff"),
            ("VA_EDIT_MP_LOAD_PLAYERCREATE_CALL", 0x140D2E1FB, "kEditMpLoadPlayercreateCallOrig", "e8 e0 54 9e ff"),
            ("VA_EDIT_MP_TATTOO_INIT", 0x140D2E0E0, "kEditMpTattooInitPrologue", "48 89 5c 24 08"),
            ("VA_EDIT_MP_TATTOO_CLOSE", 0x140D0FC50, "kEditMpTattooClosePrologue", "40 56 48 81 ec 90 00 00 00"),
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

                f.seek(_va_to_off(secs, va))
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

            # Verify RT + archive helper VAs and RIP-relative globals against NBA2K17.exe.bak
            fn_prologues = {
                "VA_ENGINE_ALLOC": (0x14126A470, "48 89 5c 24 08 48 89 74 24 18"),
                "VA_RT_CREATE": (0x1412FB450, "48 89 5c 24 08 48 89 6c 24 10"),
                "VA_RT_RELEASE_GPU": (0x1412F9CC0, "48 89 5c 24 08 57 48 83 ec 20"),
                "VA_LOAD_RESOURCE_ARCHIVE": (0x1407136E0, "48 89 5c 24 08 48 89 6c 24 10"),
                "VA_UNLOAD_RESOURCE_ARCHIVE": (0x14071C070, "48 89 5c 24 18 89 54 24 10 57"),
                "VA_FIND_ARCHIVE_BY_HASH": (0x14130BEE0, "48 8b 41 08 45 33 c0 48 83 c1"),
                "VA_FLUSH_TATTOO_COMPOSITOR_CACHE": (0x140A3E240, "48 8d 0d d1 b0 90 01 e9 64 39 02 00"),
                "VA_FLUSH_RENDER_UPDATES": (0x140BD2440, "48 83 ec 28 83 3d 55 40 7e 01 00"),
            }
            for fn_name, (expected_va, prefix_hex) in fn_prologues.items():
                m_va = re.search(rf"#define\s+{fn_name}\s+0x([0-9a-fA-F]+)ULL", src)
                self.assertIsNotNone(m_va, f"Missing {fn_name}")
                va = int(m_va.group(1), 16)
                self.assertEqual(va, expected_va)
                f.seek(_va_to_off(secs, va))
                prefix = bytes.fromhex(prefix_hex)
                self.assertEqual(f.read(len(prefix)), prefix)

            rip_refs = (
                ("VA_UI_TATTOO_STAGING", 0x140D29354, 7, 3, 0x14956A178),
                ("VA_GFX_CONFIG_PTR", 0x140D2E28A, 7, 3, 0x1496CF330),
                ("VA_RT_VTABLE", 0x140D2E2C9, 7, 3, 0x1415B8EC0),
                ("VA_TATTOO_RT_ARMS", 0x140D2E33E, 7, 3, 0x1495893B0),
                ("VA_TATTOO_RT_CHEST", 0x140D2E3EF, 7, 3, 0x1495893A0),
                ("VA_TATTOO_RT_NECK", 0x140D2E4A0, 7, 3, 0x1495893C0),
                ("VA_TATTOO_RT_LEGS", 0x140D2E551, 7, 3, 0x1495893D0),
                ("VA_TATTOO_RT_ACTIVE_FLAG", 0x140D2E579, 10, 2, 0x14958939C),
                ("VA_RESOURCE_MGR", 0x140D2E1E4, 7, 3, 0x142202C90),
                ("VA_PLAYERCREATE_ARCHIVE_HANDLE", 0x140D2E1DD, 7, 3, 0x149566AE0),
                ("VA_PLAYERCREATE_IFF_WSTR", 0x140D2E1D6, 7, 3, 0x141C1CCD8),
                ("VA_ARCHIVE_REGISTRY", 0x14071C084, 7, 3, 0x1496CDE38),
            )
            for sym_name, insn_va, insn_len, disp_off, expected_target in rip_refs:
                m_va = re.search(rf"#define\s+{sym_name}\s+0x([0-9a-fA-F]+)ULL", src)
                self.assertIsNotNone(m_va, f"Missing {sym_name}")
                self.assertEqual(int(m_va.group(1), 16), expected_target)
                f.seek(_va_to_off(secs, insn_va))
                insn = f.read(insn_len)
                disp = struct.unpack_from("<i", insn, disp_off)[0]
                self.assertEqual(insn_va + insn_len + disp, expected_target)

            m_hash = re.search(r"#define\s+HASH_PLAYERCREATE_IFF\s+0x([0-9a-fA-F]+)u", src)
            self.assertIsNotNone(m_hash, "Missing HASH_PLAYERCREATE_IFF")
            self.assertEqual(int(m_hash.group(1), 16), 0x2FAE3E31)
            f.seek(_va_to_off(secs, 0x141C1CCD8))
            expected_wstr = "playercreate.iff\x00".encode("utf-16-le")
            self.assertEqual(f.read(len(expected_wstr)), expected_wstr)

        # Must never invoke GameModePictureTaker_TakePictures (0x1409a8a50) from PeekMessageA/hooks,
        # must gate live RTs on MyPLAYER + playercreate.iff loaded, and must keep playercreate.iff
        # resident when entering Edit MyPLAYER rather than unloading it in hook_edit_mp_tattoo_init.
        self.assertNotIn("VA_BAKE_TATTOO_ONLINE_CALL", src)
        self.assertNotIn("kBakeTattooOnline", src)
        self.assertNotIn("VA_REBUILD_TATTOO_TEXTURE", src)
        self.assertNotIn("RebuildTattooTextureFn", src)
        self.assertIn("if (!game_api_get_myplayer())", src)
        self.assertIn("if (!tattoo_ensure_playercreate_archive(", src)
        m_init = re.search(r"static void hook_edit_mp_tattoo_init\(void \*self\)\s*\{([^}]+)\}", src)
        self.assertIsNotNone(m_init)
        self.assertNotIn("tattoo_release_own_playercreate_archive", m_init.group(1))


if __name__ == "__main__":
    unittest.main()
