"""Atomic file-based IPC client, config manager, and preset storage for NBA 2K17 mod."""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
from typing import Any
import uuid

DEFAULT_CONFIG: dict[str, bool] = {
    "bypass_accessory_restrictions": True,
    "bypass_shoe_restrictions": True,
    "unlock_tattoos_menu": True,
    "unlock_career_menus": True,
    "unlock_animations": True,
    "enable_park_anims_in_nba": False,
}

DEFAULT_POLL_INTERVAL_SEC = 0.05


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON data to path atomically via a sibling *.tmp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def _read_json_dict(path: Path) -> dict[str, Any]:
    """Read a JSON object from path and verify it is a dict."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}, got {type(data).__name__}")
    return data


class IPCClient:
    """Client for atomic command/response file IPC with the in-process dinput8.dll proxy."""

    def __init__(
        self,
        ipc_dir: Path | str,
        timeout_sec: float = 5.0,
        poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC,
    ) -> None:
        if timeout_sec <= 0:
            raise ValueError(f"timeout_sec must be positive, got {timeout_sec}")
        if poll_interval_sec <= 0:
            raise ValueError(f"poll_interval_sec must be positive, got {poll_interval_sec}")

        self.ipc_dir = Path(ipc_dir)
        self.timeout_sec = float(timeout_sec)
        self.poll_interval_sec = float(poll_interval_sec)

    @property
    def command_path(self) -> Path:
        return self.ipc_dir / "command.json"

    @property
    def response_path(self) -> Path:
        return self.ipc_dir / "response.json"

    @property
    def status_path(self) -> Path:
        return self.ipc_dir / "status.json"

    @property
    def config_path(self) -> Path:
        return self.ipc_dir / "config.json"

    @property
    def presets_dir(self) -> Path:
        return self.ipc_dir / "presets"

    def _preset_path(self, name: str) -> Path:
        if not isinstance(name, str) or not name:
            raise ValueError(f"Invalid preset name: {name!r}")
        if "/" in name or "\\" in name or "\x00" in name:
            raise ValueError(f"Invalid preset name: {name!r}")
        stem = name[:-5] if name.endswith(".json") else name
        if not stem or stem in {".", ".."} or stem.startswith("."):
            raise ValueError(f"Invalid preset name: {name!r}")
        return self.presets_dir / f"{stem}.json"

    def send_command(self, cmd: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Write command.json atomically and poll response.json until req_id matches."""
        if not isinstance(cmd, str) or not cmd.strip():
            raise ValueError(f"cmd must be a non-empty string, got {cmd!r}")
        if payload is not None and not isinstance(payload, dict):
            raise TypeError(f"payload must be a dict or None, got {type(payload).__name__}")

        req_id = f"{time.time_ns()}-{uuid.uuid4().hex[:12]}"
        request = {
            "req_id": req_id,
            "cmd": cmd,
            "payload": dict(payload) if payload is not None else {},
        }
        _atomic_write_json(self.command_path, request)

        deadline = time.monotonic() + self.timeout_sec
        while True:
            if self.response_path.exists():
                try:
                    response = _read_json_dict(self.response_path)
                except (OSError, json.JSONDecodeError, ValueError):
                    response = None
                if response is not None and response.get("req_id") == req_id:
                    return response

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"Timed out after {self.timeout_sec:.2f}s waiting for response to "
                    f"command '{cmd}' (req_id={req_id}). Ensure NBA 2K17 is running with dinput8.dll loaded."
                )
            time.sleep(min(self.poll_interval_sec, remaining))

    def read_status(self) -> dict[str, Any] | None:
        """Read status.json if present, or return None if not yet written."""
        try:
            return _read_json_dict(self.status_path)
        except FileNotFoundError:
            return None

    def load_config(self) -> dict[str, Any]:
        """Load config.json merged over DEFAULT_CONFIG, or return defaults if missing."""
        merged: dict[str, Any] = dict(DEFAULT_CONFIG)
        try:
            loaded = _read_json_dict(self.config_path)
        except FileNotFoundError:
            return merged
        merged.update(loaded)
        return merged

    def save_config(self, cfg: dict[str, Any]) -> None:
        """Persist cfg atomically to config.json."""
        if not isinstance(cfg, dict):
            raise TypeError(f"cfg must be a dict, got {type(cfg).__name__}")
        _atomic_write_json(self.config_path, dict(cfg))

    def save_preset(self, name: str, data: dict[str, Any]) -> Path:
        """Save preset data atomically under presets/<name>.json and return its path."""
        if not isinstance(data, dict):
            raise TypeError(f"Preset data must be a dict, got {type(data).__name__}")
        preset_path = self._preset_path(name)
        _atomic_write_json(preset_path, dict(data))
        return preset_path

    def load_preset(self, name: str) -> dict[str, Any]:
        """Load preset data from presets/<name>.json."""
        preset_path = self._preset_path(name)
        return _read_json_dict(preset_path)

    def list_presets(self) -> list[str]:
        """Return sorted preset names (without .json suffix) in presets/."""
        if not self.presets_dir.is_dir():
            return []
        return sorted(
            entry.stem for entry in self.presets_dir.glob("*.json") if entry.is_file()
        )
