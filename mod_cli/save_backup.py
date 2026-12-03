"""Atomic timestamped backup and restore for CODEX 385760 remote saves."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import shutil


def _atomic_copy_file(src: Path, dst: Path) -> None:
    """Copy a file to dst atomically via a temporary sibling file."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst.with_name(f".{dst.name}.{os.getpid()}.tmp")
    try:
        shutil.copy2(src, tmp_path)
        os.replace(tmp_path, dst)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def _unique_backup_dir(backup_root: Path) -> Path:
    """Return a non-existent timestamped directory path under backup_root."""
    base_name = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    candidate = backup_root / base_name
    counter = 1
    while candidate.exists():
        candidate = backup_root / f"{base_name}-{counter}"
        counter += 1
    return candidate


def backup_saves(remote_dir: Path, backup_root: Path) -> Path:
    """Copy all save files from remote_dir into a timestamped backup directory atomically."""
    remote_dir = Path(remote_dir)
    backup_root = Path(backup_root)
    if not remote_dir.is_dir():
        raise FileNotFoundError(f"Save directory not found: {remote_dir}")

    backup_root.mkdir(parents=True, exist_ok=True)
    dest_dir = _unique_backup_dir(backup_root)
    staging_dir = backup_root / f".{dest_dir.name}.{os.getpid()}.tmp"
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=False)

    try:
        for entry in sorted(remote_dir.rglob("*")):
            if entry.is_file():
                rel = entry.relative_to(remote_dir)
                target = staging_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(entry, target)
        os.replace(staging_dir, dest_dir)
    except BaseException:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    return dest_dir


def restore_saves(backup_dir: Path, remote_dir: Path) -> list[str]:
    """Restore save files atomically from backup_dir into remote_dir."""
    backup_dir = Path(backup_dir)
    remote_dir = Path(remote_dir)
    if not backup_dir.is_dir():
        raise FileNotFoundError(f"Backup directory not found: {backup_dir}")

    remote_dir.mkdir(parents=True, exist_ok=True)
    restored: list[str] = []
    for entry in sorted(backup_dir.rglob("*")):
        if entry.is_file():
            rel = entry.relative_to(backup_dir)
            _atomic_copy_file(entry, remote_dir / rel)
            restored.append(rel.as_posix())
    return restored
