#!/usr/bin/env python3
"""Safe, reversible offline currency & upgrade maximizer for NBA 2K17 (PC/CrossOver)."""

from __future__ import annotations

import argparse
import array
import hashlib
import os
import shutil
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_EXE_PATH = Path(
    "/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle"
    "/drive_c/Games/NBA.2K17-SteamRIP.com/NBA 2K17/NBA2K17.exe"
)
ORIG_SHA256 = "26c318a652aab89d7c8ac8607707d030fa56471f90dcd3b8d819c6203bdd4f42"
ORIG_SIZE = 65101904
MAX_OFFLINE_POINTS = 999_999_999
MAX_UPGRADES_AVAILABLE = 150


@dataclass(frozen=True)
class PatchEntry:
    name: str
    va: int
    ra: int
    orig_bytes: bytes
    new_bytes: bytes
    description: str


PATCHES: list[PatchEntry] = [
    PatchEntry(
        name="get_offline_currency",
        va=0x140BD3256,
        ra=0xBD2656,
        orig_bytes=bytes.fromhex("488b05cb2f94088b80449e4f00"),
        new_bytes=bytes.fromhex("b8ffc99a3b9090909090909090"),
        description="Return 999,999,999 in GetOfflineCurrency (HUD, Store, MyCAREER, MyGM)",
    ),
    PatchEntry(
        name="attr_purchase_load",
        va=0x1402E0C96,
        ra=0x2E0096,
        orig_bytes=bytes.fromhex("8b98449e4f00"),
        new_bytes=bytes.fromhex("bbffc99a3b90"),
        description="Load 999,999,999 in CAREERUPGRADES_ATTRIBUTES_MENU::BeginPurchase",
    ),
    PatchEntry(
        name="attr_purchase_no_deduct",
        va=0x1402E0CA0,
        ra=0x2E00A0,
        orig_bytes=bytes.fromhex("2bde"),
        new_bytes=bytes.fromhex("9090"),
        description="Skip sub ebx, esi in BeginPurchase so 999,999,999 is written back",
    ),
    PatchEntry(
        name="store_purchase_load",
        va=0x140C0FE9C,
        ra=0xC0F29C,
        orig_bytes=bytes.fromhex("8ba8449e4f00"),
        new_bytes=bytes.fromhex("bdffc99a3b90"),
        description="Load 999,999,999 in Generic Offline Store / MyGM Upgrades / Buy Franchise",
    ),
    PatchEntry(
        name="store_purchase_no_deduct",
        va=0x140C0FFAF,
        ra=0xC0F3AF,
        orig_bytes=bytes.fromhex("2b6b04"),
        new_bytes=bytes.fromhex("909090"),
        description="Skip sub ebp, [rbx+4] in Generic Offline Store",
    ),
    PatchEntry(
        name="spend_offline_load",
        va=0x140BD168A,
        ra=0xBD0A8A,
        orig_bytes=bytes.fromhex("8b98449e4f00"),
        new_bytes=bytes.fromhex("bbffc99a3b90"),
        description="Load 999,999,999 in SpendOfflineCurrency",
    ),
    PatchEntry(
        name="spend_offline_no_deduct",
        va=0x140BD1695,
        ra=0xBD0A95,
        orig_bytes=bytes.fromhex("482bda480f48d8"),
        new_bytes=bytes.fromhex("90909090909090"),
        description="Skip both sub rbx, rdx and cmovs rbx, rax in SpendOfflineCurrency",
    ),
    PatchEntry(
        name="ui_direct_balance_read",
        va=0x14081BD24,
        ra=0x81B124,
        orig_bytes=bytes.fromhex("8b88449e4f00"),
        new_bytes=bytes.fromhex("b9ffc99a3b90"),
        description="Load 999,999,999 in direct UI balance read",
    ),
    PatchEntry(
        name="recap_balance_read",
        va=0x140972E57,
        ra=0x972257,
        orig_bytes=bytes.fromhex("448b88449e4f00"),
        new_bytes=bytes.fromhex("41b9ffc99a3b90"),
        description="Load 999,999,999 in post-game recap balance read",
    ),
    PatchEntry(
        name="fine_check_balance_read",
        va=0x140BC6E27,
        ra=0xBC6227,
        orig_bytes=bytes.fromhex("8b88449e4f00"),
        new_bytes=bytes.fromhex("b9ffc99a3b90"),
        description="Load 999,999,999 in fine check balance read",
    ),
    PatchEntry(
        name="new_save_init_1",
        va=0x14041E451,
        ra=0x41D851,
        orig_bytes=bytes.fromhex("c780449e4f0000000000"),
        new_bytes=bytes.fromhex("c780449e4f00ffc99a3b"),
        description="Initialize new save offline points to 999,999,999 (path 1)",
    ),
    PatchEntry(
        name="new_save_init_2",
        va=0x14047705E,
        ra=0x47645E,
        orig_bytes=bytes.fromhex("c780449e4f0000000000"),
        new_bytes=bytes.fromhex("c780449e4f00ffc99a3b"),
        description="Initialize new save offline points to 999,999,999 (path 2)",
    ),
    PatchEntry(
        name="career_upgrades_avail_150",
        va=0x1402E7404,
        ra=0x2E6804,
        orig_bytes=bytes.fromhex("8b888ca00600"),
        new_bytes=bytes.fromhex("b99600000090"),
        description="Load 150 into TotalAvailableUpgrades UI/purchase global (matches original archetype cap sum)",
    ),
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def pe_checksum_offset(data: bytes | bytearray) -> int:
    if len(data) < 0x100 or data[:2] != b"MZ":
        raise ValueError("Invalid PE file: missing MZ header")
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_off + 24 + 68 > len(data) or data[pe_off : pe_off + 4] != b"PE\x00\x00":
        raise ValueError("Invalid PE file: missing PE signature")
    return pe_off + 24 + 64


def calc_pe_checksum(data: bytes | bytearray) -> int:
    cs_off = pe_checksum_offset(data)
    words = array.array("H")
    buf = bytes(data)
    if len(buf) % 2:
        buf += b"\x00"
    words.frombytes(buf)
    w_skip = cs_off // 2
    words[w_skip] = 0
    words[w_skip + 1] = 0
    total = sum(words)
    while total > 0xFFFF:
        total = (total & 0xFFFF) + (total >> 16)
    return (total + len(data)) & 0xFFFFFFFF


def check_game_not_running() -> None:
    res = subprocess.run(["ps", "aux"], capture_output=True, text=True, check=True)
    for line in res.stdout.splitlines():
        if "NBA2K17.exe" in line:
            raise RuntimeError("NBA2K17.exe is currently running. Please close the game first.")


def inspect_bytes(data: bytes | bytearray) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    for p in PATCHES:
        assert len(p.orig_bytes) == len(p.new_bytes), f"Length mismatch in {p.name}"
        end = p.ra + len(p.orig_bytes)
        if end > len(data):
            results.append((p.name, "unexpected"))
            continue
        actual = bytes(data[p.ra : end])
        if actual == p.orig_bytes:
            results.append((p.name, "original"))
        elif actual == p.new_bytes:
            results.append((p.name, "patched"))
        else:
            results.append((p.name, "unexpected"))
    return results


def apply_patches(
    exe_path: Path,
    backup_path: Path,
    *,
    expected_orig_sha256: str | None = ORIG_SHA256,
    check_process: bool = True,
) -> dict:
    if check_process:
        check_game_not_running()

    data = exe_path.read_bytes()
    states = inspect_bytes(data)

    if all(s == "patched" for _, s in states):
        if not backup_path.exists():
            raise FileNotFoundError(
                f"Target is already patched, but backup is missing: {backup_path}"
            )
        return {
            "status": "already_patched",
            "exe_path": str(exe_path),
            "backup_path": str(backup_path),
            "size": len(data),
            "sha256": sha256_bytes(data),
        }

    bad = [(n, s) for n, s in states if s != "original"]
    if bad:
        raise ValueError(f"Refusing to patch: unexpected or mixed states: {bad}")

    orig_sha = sha256_bytes(data)
    if expected_orig_sha256 is not None and orig_sha != expected_orig_sha256:
        raise ValueError(
            f"Original SHA-256 mismatch: got {orig_sha}, expected {expected_orig_sha256}"
        )

    if not backup_path.exists():
        tmp_bak = backup_path.with_suffix(backup_path.suffix + ".tmp")
        shutil.copy2(exe_path, tmp_bak)
        os.replace(tmp_bak, backup_path)
    elif expected_orig_sha256 is not None:
        bak_sha = sha256_file(backup_path)
        if bak_sha != expected_orig_sha256:
            raise ValueError(
                f"Existing backup SHA-256 mismatch: got {bak_sha}, expected {expected_orig_sha256}"
            )

    buf = bytearray(data)
    for p in PATCHES:
        buf[p.ra : p.ra + len(p.new_bytes)] = p.new_bytes

    cs_off = pe_checksum_offset(buf)
    new_cs = calc_pe_checksum(buf)
    struct.pack_into("<I", buf, cs_off, new_cs)

    if len(buf) != len(data):
        raise AssertionError("Patched size mismatch")
    if not all(s == "patched" for _, s in inspect_bytes(buf)):
        raise AssertionError("In-memory patch verification failed")

    tmp_exe = exe_path.with_suffix(exe_path.suffix + ".tmp")
    tmp_exe.write_bytes(buf)
    os.replace(tmp_exe, exe_path)

    disk_data = exe_path.read_bytes()
    if not all(s == "patched" for _, s in inspect_bytes(disk_data)):
        raise AssertionError("On-disk patch verification failed")
    stored_cs = struct.unpack_from("<I", disk_data, cs_off)[0]
    if stored_cs != calc_pe_checksum(disk_data):
        raise AssertionError("On-disk PE checksum verification failed")

    return {
        "status": "patched",
        "exe_path": str(exe_path),
        "backup_path": str(backup_path),
        "size": len(disk_data),
        "sha256": sha256_bytes(disk_data),
        "pe_checksum": f"0x{stored_cs:08x}",
    }


def restore_backup(
    exe_path: Path,
    backup_path: Path,
    *,
    expected_orig_sha256: str | None = ORIG_SHA256,
    check_process: bool = True,
) -> dict:
    if check_process:
        check_game_not_running()
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")

    bak_sha = sha256_file(backup_path)
    if expected_orig_sha256 is not None and bak_sha != expected_orig_sha256:
        raise ValueError(
            f"Backup SHA-256 mismatch: got {bak_sha}, expected {expected_orig_sha256}"
        )

    tmp_exe = exe_path.with_suffix(exe_path.suffix + ".tmp")
    shutil.copy2(backup_path, tmp_exe)
    os.replace(tmp_exe, exe_path)

    restored = exe_path.read_bytes()
    if sha256_bytes(restored) != bak_sha:
        raise AssertionError("Restored file SHA-256 does not match backup")
    if not all(s == "original" for _, s in inspect_bytes(restored)):
        raise AssertionError("Restored file does not match original patch states")

    return {
        "status": "restored",
        "exe_path": str(exe_path),
        "backup_path": str(backup_path),
        "size": len(restored),
        "sha256": bak_sha,
    }


def print_status(exe_path: Path, backup_path: Path) -> int:
    data = exe_path.read_bytes()
    states = inspect_bytes(data)
    cs_off = pe_checksum_offset(data)
    stored_cs = struct.unpack_from("<I", data, cs_off)[0]
    calc_cs = calc_pe_checksum(data)
    print(f"Target:  {exe_path}")
    print(f"Size:    {len(data)} bytes")
    print(f"SHA-256: {sha256_bytes(data)}")
    print(f"Backup:  {backup_path} (exists={backup_path.exists()})")
    print(
        f"PE CheckSum: stored=0x{stored_cs:08x}, calc=0x{calc_cs:08x} "
        f"({'VALID' if stored_cs == calc_cs else 'MISMATCH'})"
    )
    print("Patches:")
    for name, state in states:
        print(f"  - {name:28s}: {state}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NBA 2K17 Offline Currency Maximizer")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true", help="Inspect current binary state")
    group.add_argument("--apply", action="store_true", help="Backup and apply all offline currency patches")
    group.add_argument("--restore", action="store_true", help="Restore original binary from .bak")
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE_PATH, help="Path to NBA2K17.exe")
    parser.add_argument("--backup", type=Path, default=None, help="Path to backup .bak file")
    args = parser.parse_args(argv)

    exe_path: Path = args.exe
    backup_path: Path = args.backup or exe_path.with_suffix(exe_path.suffix + ".bak")

    if args.status:
        return print_status(exe_path, backup_path)
    if args.apply:
        res = apply_patches(exe_path, backup_path)
        print(res)
        return 0
    if args.restore:
        res = restore_backup(exe_path, backup_path)
        print(res)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
