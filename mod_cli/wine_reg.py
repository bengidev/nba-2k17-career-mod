"""CrossOver user.reg DllOverrides manager with atomic backup and restore."""

from __future__ import annotations

import os
import re
from pathlib import Path

_DLL_OVERRIDES_RE = re.compile(
    r"^\[Software\\\\Wine\\\\DllOverrides\](?:\s+\d+)?$", re.IGNORECASE
)
_SECTION_HEADER_RE = re.compile(r"^\[.+\](?:\s+\d+)?$")
_DINPUT8_KEY_RE = re.compile(r'^"dinput8"\s*=\s*"([^"]*)"$', re.IGNORECASE)


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    """Write bytes to target atomically via a temporary sibling file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    try:
        with tmp_path.open("wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def _detect_newline(text: str) -> str:
    """Return the dominant newline sequence in text (CRLF if present, else LF)."""
    return "\r\n" if "\r\n" in text else "\n"


def _line_ending(line: str, fallback: str) -> str:
    """Return the line ending of a single line, or fallback if it has none."""
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith("\n"):
        return "\n"
    return fallback


def install_dinput8_override(reg_path: Path, backup_path: Path) -> str:
    """Back up user.reg once and ensure "dinput8"="native,builtin" is set.

    Preserves the Wine registry header, existing line endings (CRLF/LF),
    and all unrelated sections and DllOverrides entries (such as "nvapi64").
    """
    reg_path = Path(reg_path)
    backup_path = Path(backup_path)
    if not reg_path.is_file():
        raise FileNotFoundError(f"Registry file not found: {reg_path}")

    original_bytes = reg_path.read_bytes()
    if not backup_path.exists():
        _atomic_write_bytes(backup_path, original_bytes)

    text = original_bytes.decode("utf-8", errors="surrogateescape")
    newline = _detect_newline(text)
    lines = text.splitlines(keepends=True)

    section_idx: int | None = None
    for idx, line in enumerate(lines):
        if _DLL_OVERRIDES_RE.match(line.rstrip("\r\n")):
            section_idx = idx
            break

    status: str
    if section_idx is None:
        if lines:
            if not lines[-1].endswith(("\n", "\r")):
                lines[-1] += newline
            if lines[-1].strip() != "":
                lines.append(newline)
        lines.append(f"[Software\\\\Wine\\\\DllOverrides]{newline}")
        lines.append(f'"dinput8"="native,builtin"{newline}')
        status = "installed"
    else:
        end_idx = len(lines)
        for idx in range(section_idx + 1, len(lines)):
            if _SECTION_HEADER_RE.match(lines[idx].rstrip("\r\n")):
                end_idx = idx
                break

        found_idx: int | None = None
        for idx in range(section_idx + 1, end_idx):
            m = _DINPUT8_KEY_RE.match(lines[idx].rstrip("\r\n"))
            if m is not None:
                if m.group(1) == "native,builtin":
                    return "already_installed"
                ending = _line_ending(lines[idx], newline)
                lines[idx] = f'"dinput8"="native,builtin"{ending}'
                found_idx = idx
                break

        if found_idx is not None:
            status = "updated"
        else:
            insert_idx = end_idx
            while insert_idx > section_idx + 1 and lines[insert_idx - 1].strip() == "":
                insert_idx -= 1
            if not lines[insert_idx - 1].endswith(("\n", "\r")):
                lines[insert_idx - 1] += newline
            lines.insert(insert_idx, f'"dinput8"="native,builtin"{newline}')
            status = "installed"

    updated_bytes = "".join(lines).encode("utf-8", errors="surrogateescape")
    _atomic_write_bytes(reg_path, updated_bytes)
    return status


def restore_user_reg(reg_path: Path, backup_path: Path) -> str:
    """Restore user.reg byte-for-byte from backup_path via atomic replacement."""
    reg_path = Path(reg_path)
    backup_path = Path(backup_path)
    if not backup_path.is_file():
        raise FileNotFoundError(f"Registry backup not found: {backup_path}")

    _atomic_write_bytes(reg_path, backup_path.read_bytes())
    return "restored"
