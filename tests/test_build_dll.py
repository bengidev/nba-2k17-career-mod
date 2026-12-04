import struct
import tempfile
import unittest
from pathlib import Path

from mod_cli.build_dll import build_dinput8_dll


class TestBuildDll(unittest.TestCase):
    def test_build_dinput8_dll_produces_valid_pe64_with_directinput8create(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        src_dir = repo_root / "mod_src"

        with tempfile.TemporaryDirectory() as tmpdir:
            out_dll = Path(tmpdir) / "dinput8.dll"
            result = build_dinput8_dll(src_dir, out_dll)

            self.assertEqual(result, out_dll)
            self.assertTrue(out_dll.exists(), "Compiled dinput8.dll should exist")

            data = out_dll.read_bytes()
            self.assertGreater(len(data), 1024)
            self.assertEqual(data[:2], b"MZ", "Missing MZ DOS header")

            e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
            self.assertEqual(data[e_lfanew : e_lfanew + 4], b"PE\x00\x00", "Missing PE signature")

            machine = struct.unpack_from("<H", data, e_lfanew + 4)[0]
            self.assertEqual(machine, 0x8664, "Expected x86-64 PE machine type (0x8664)")

            num_sections = struct.unpack_from("<H", data, e_lfanew + 6)[0]
            opt_hdr_size = struct.unpack_from("<H", data, e_lfanew + 20)[0]
            characteristics = struct.unpack_from("<H", data, e_lfanew + 22)[0]
            self.assertTrue(characteristics & 0x2000, "Expected IMAGE_FILE_DLL (0x2000)")

            opt_offset = e_lfanew + 24
            opt_magic = struct.unpack_from("<H", data, opt_offset)[0]
            self.assertEqual(opt_magic, 0x020B, "Expected PE32+ optional header magic (0x020B)")

            # DataDirectory[0] (Export Table) in PE32+ is at optional_header + 112
            export_rva, export_size = struct.unpack_from("<II", data, opt_offset + 112)
            self.assertGreater(export_rva, 0, "Expected non-zero Export Directory RVA")
            self.assertGreater(export_size, 0, "Expected non-zero Export Directory size")

            sections_offset = opt_offset + opt_hdr_size
            sections = []
            for i in range(num_sections):
                sec_off = sections_offset + i * 40
                vsize, vaddr, raw_size, raw_ptr = struct.unpack_from("<IIII", data, sec_off + 8)
                sections.append((vaddr, max(vsize, raw_size), raw_ptr))

            def rva_to_offset(rva: int) -> int:
                for vaddr, span, raw_ptr in sections:
                    if vaddr <= rva < vaddr + span:
                        return raw_ptr + (rva - vaddr)
                raise AssertionError(f"RVA 0x{rva:x} not mapped to any section")

            exp_off = rva_to_offset(export_rva)
            num_names = struct.unpack_from("<I", data, exp_off + 24)[0]
            addr_of_names_rva = struct.unpack_from("<I", data, exp_off + 32)[0]
            names_off = rva_to_offset(addr_of_names_rva)

            exported_names = []
            for i in range(num_names):
                name_rva = struct.unpack_from("<I", data, names_off + i * 4)[0]
                name_off = rva_to_offset(name_rva)
                end = data.index(b"\x00", name_off)
                exported_names.append(data[name_off:end].decode("ascii", errors="replace"))

            self.assertIn("DirectInput8Create", exported_names, "Missing DirectInput8Create export")
            for marker in (b"IsAnimationOwned", b"rhythm_dribble", b"unlock_animations"):
                self.assertIn(marker, data, f"Missing {marker!r} in compiled dinput8.dll")
            for forbidden in (b"TattooMenuGate", b"EditMpTattooInit", b"EditMpUnloadPlayercreate", b"unlock_tattoos_menu"):
                self.assertNotIn(forbidden, data, f"Unexpected {forbidden!r} in compiled dinput8.dll")

            live_dll = repo_root / "NBA 2K17" / "dinput8.dll"
            if live_dll.exists():
                live_data = live_dll.read_bytes()
                for marker in (b"IsAnimationOwned", b"rhythm_dribble", b"unlock_animations"):
                    self.assertIn(marker, live_data, f"Live {live_dll} is stale: missing {marker!r}")
                for forbidden in (b"TattooMenuGate", b"EditMpTattooInit", b"EditMpUnloadPlayercreate", b"unlock_tattoos_menu"):
                    self.assertNotIn(forbidden, live_data, f"Live {live_dll} still contains {forbidden!r}")

    def test_nba2k17_exe_bak_playerdata_name_offsets(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        exe_bak = repo_root / "NBA 2K17" / "NBA2K17.exe.bak"
        self.assertTrue(exe_bak.exists(), f"Missing {exe_bak}")

        with exe_bak.open("rb") as f:
            dos = f.read(0x40)
            self.assertEqual(dos[:2], b"MZ")
            e_lfanew = struct.unpack_from("<I", dos, 0x3C)[0]

            f.seek(e_lfanew)
            pe_hdr = f.read(24)
            self.assertEqual(pe_hdr[:4], b"PE\x00\x00")
            num_sections = struct.unpack_from("<H", pe_hdr, 6)[0]
            opt_hdr_size = struct.unpack_from("<H", pe_hdr, 20)[0]

            opt_hdr = f.read(opt_hdr_size)
            self.assertEqual(struct.unpack_from("<H", opt_hdr, 0)[0], 0x020B)
            image_base = struct.unpack_from("<Q", opt_hdr, 24)[0]

            sections = []
            for _ in range(num_sections):
                sec = f.read(40)
                vsize, vaddr, raw_size, raw_ptr = struct.unpack_from("<IIII", sec, 8)
                sections.append((vaddr, max(vsize, raw_size), raw_ptr))

            def va_to_offset(va: int) -> int:
                rva = va - image_base
                for vaddr, span, raw_ptr in sections:
                    if vaddr <= rva < vaddr + span:
                        return raw_ptr + (rva - vaddr)
                raise AssertionError(f"VA 0x{va:x} not mapped to any section")

            f.seek(va_to_offset(0x140C72784))
            self.assertEqual(f.read(4), bytes.fromhex("4d 8d 4e 24"))

            f.seek(va_to_offset(0x140C727AD))
            self.assertEqual(f.read(3), bytes.fromhex("4d 8b ce"))

            # Verify real MyCAREER player, Roster player, Master DB, UserData, and +0x118 offset
            expected = {
                0x140970950: bytes.fromhex("4883ec28e857d60c000f"),
                0x1409F38A0: bytes.fromhex("40534883ec204863d9e8"),
                0x140BC84E0: bytes.fromhex("488b05d1dd9408c3"),
                0x1407964D0: bytes.fromhex("33c9833def199e05ff48"),
                0x140253A63: bytes.fromhex("488da818010000"),
            }
            for va, prefix in expected.items():
                f.seek(va_to_offset(va))
                self.assertEqual(f.read(len(prefix)), prefix, f"Mismatch at {hex(va)}")


if __name__ == "__main__":
    unittest.main()
