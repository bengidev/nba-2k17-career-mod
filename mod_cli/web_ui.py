"""Local HTTP REST API and single-page web dashboard for NBA 2K17 offline mod."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import threading
from typing import Any
from urllib.parse import parse_qs, urlparse
import webbrowser

from mod_cli.catalog import (
    ACCESSORY_CATEGORIES,
    ACCESSORY_SLOT_LABELS,
    ANIMATION_CATEGORIES,
    ANIMATION_SLOT_LABELS,
    TATTOO_ZONE_LABELS,
    TATTOO_ZONES,
    format_tattoo_display_name,
    get_accessory_slot,
    list_accessory_slots,
    list_animation_slots,
    list_presets,
    list_shoes,
    list_tattoos,
    load_preset,
    load_slot_option_labels,
    resolve_shoe_id,
    resolve_tattoo_id,
    resolve_tattoo_zone,
    save_preset,
    validate_accessory_slot_value,
    validate_animation_slot_value,
    validate_preset_name,
    validate_shoe_id,
    validate_tattoo_id,
)
from mod_cli.ipc_client import IPCClient
from mod_cli.save_backup import backup_saves
from mod_cli.superstars import get_superstar_pack, list_superstar_packs
from mod_cli.tattoo_presets import (
    TATTOO_PRESET_SCOPES,
    apply_tattoo_preset,
    get_tattoo_preset,
    list_tattoo_presets,
    resolve_tattoo_preset_scope,
)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_TATTOO_SLOT_COUNT = 100
MAX_REQUEST_BODY_BYTES = 2 * 1024 * 1024

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GAME_DIR = REPO_ROOT / "NBA 2K17"
DEFAULT_IPC_DIR = DEFAULT_GAME_DIR / "mod_ipc"
DEFAULT_EXE_BAK_PATH = DEFAULT_GAME_DIR / "NBA2K17.exe.bak"
DEFAULT_REMOTE_SAVES = Path(
    "/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle/drive_c/users/Public/Documents/Steam/CODEX/385760/remote"
)
DEFAULT_BACKUP_ROOT = REPO_ROOT / "save_backups"

UNLOCK_FEATURE_MAP: dict[str, tuple[str, str]] = {
    "accessories": ("bypass_accessory_restrictions", "acc_unlock"),
    "shoes": ("bypass_shoe_restrictions", "shoe_unlock"),
    "tattoos": ("unlock_tattoos_menu", "tattoo_unlock"),
    "menus": ("unlock_career_menus", "menus_unlock"),
    "animations": ("unlock_animations", "anim_unlock"),
    "park_anims_in_nba": ("enable_park_anims_in_nba", "park_anims_in_nba"),
}


class _HTTPError(Exception):
    """Structured HTTP error carrying status code and message."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _parse_int_strict(value: Any, label: str) -> int:
    """Parse an integer while rejecting booleans, floats, and empty values."""
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"Invalid {label} {value!r}: expected integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        token = value.strip()
        if not token:
            raise ValueError(f"Invalid {label} {value!r}: expected integer")
        try:
            return int(token, 0)
        except ValueError as exc:
            raise ValueError(f"Invalid {label} {value!r}: expected integer") from exc
    raise ValueError(f"Invalid {label} {value!r}: expected integer")


def _parse_finite_float(value: Any, label: str) -> float:
    """Parse a finite float while rejecting booleans and NaN/Inf."""
    if isinstance(value, bool):
        raise ValueError(f"Invalid {label} {value!r}: expected finite number")
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {label} {value!r}: expected finite number") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Invalid {label} {value!r}: expected finite number")
    return parsed


def _parse_shoe_id_input(raw_value: Any, cache_path: Path) -> int:
    """Validate numeric shoe_id or resolve shoe name from catalog cache."""
    if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
        raise ValueError("Missing required field 'shoe_id'")
    if isinstance(raw_value, (bool, float)):
        raise ValueError(f"Invalid shoe ID {raw_value!r}: expected integer")
    if isinstance(raw_value, int):
        return validate_shoe_id(raw_value)
    if isinstance(raw_value, str):
        token = raw_value.strip()
        try:
            num = int(token, 0)
        except ValueError:
            return validate_shoe_id(resolve_shoe_id(token, cache_path))
        return validate_shoe_id(num)
    raise ValueError(f"Invalid shoe ID {raw_value!r}: expected integer or name")


def _parse_tattoo_id_input(raw_value: Any, cache_path: Path, exe_bak_path: Path) -> int:
    """Validate numeric tattoo_id or resolve tattoo name from catalog/rdata."""
    if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
        raise ValueError("Missing required field 'tattoo_id'")
    if isinstance(raw_value, (bool, float)):
        raise ValueError(f"Invalid tattoo ID {raw_value!r}: expected integer")
    if isinstance(raw_value, int):
        return validate_tattoo_id(raw_value)
    if isinstance(raw_value, str):
        token = raw_value.strip()
        try:
            num = int(token, 0)
        except ValueError:
            return validate_tattoo_id(
                resolve_tattoo_id(token, cache_path=cache_path, exe_bak_path=exe_bak_path)
            )
        return validate_tattoo_id(num)
    raise ValueError(f"Invalid tattoo ID {raw_value!r}: expected integer or name")


def _load_roster_players(client: IPCClient, ipc_dir: Path, refresh: bool = True) -> list[dict[str, Any]]:
    """Fetch roster via IPC (when refresh=True) and parse roster_dump.json."""
    if refresh:
        resp = client.send_command("roster")
        if not resp.get("ok"):
            raise _HTTPError(409, str(resp.get("error", "roster_failed")))
    dump_path = ipc_dir / "roster_dump.json"
    if not dump_path.exists():
        raise _HTTPError(404, f"Expected roster dump at {dump_path}, but file was not found.")
    data = json.loads(dump_path.read_text(encoding="utf-8"))
    players = data.get("players", [])
    if not isinstance(players, list):
        return []
    result: list[dict[str, Any]] = []
    for player in players:
        if not isinstance(player, dict):
            continue
        first = str(player.get("first_name", "")).strip()
        last = str(player.get("last_name", "")).strip()
        full_name = f"{first} {last}".strip() or f"Player #{player.get('index', '?')}"
        entry = dict(player)
        entry["name"] = full_name
        result.append(entry)
    return result


def _resolve_from_index(body: dict[str, Any], client: IPCClient, ipc_dir: Path) -> int:
    """Resolve `from_index` or `from_player` from a JSON copy request body."""
    if "from_index" in body and body["from_index"] is not None:
        idx = _parse_int_strict(body["from_index"], "from_index")
        if idx < 0:
            raise ValueError(f"from_index must be non-negative, got {idx}")
        return idx

    if "from_player" in body and body["from_player"] is not None:
        token = str(body["from_player"]).strip()
        if not token:
            raise ValueError("from_player cannot be empty")
        try:
            idx = int(token, 10)
        except ValueError:
            idx = None
        if idx is not None:
            if idx < 0:
                raise ValueError(f"Player index must be non-negative, got {idx}")
            return idx

        players = _load_roster_players(client, ipc_dir, refresh=True)
        needle = token.lower()
        exact = [p for p in players if p["name"].lower() == needle]
        partial = [p for p in players if needle in p["name"].lower()]
        if len(exact) == 1:
            return int(exact[0]["index"])
        if len(exact) > 1:
            names = ", ".join(f"[{p['index']}] {p['name']}" for p in exact[:10])
            raise ValueError(f"Ambiguous player {token!r}; exact matches: {names}")
        if len(partial) == 1:
            return int(partial[0]["index"])
        if len(partial) > 1:
            names = ", ".join(f"[{p['index']}] {p['name']}" for p in partial[:10])
            raise ValueError(f"Ambiguous player {token!r}; matches: {names}")
        raise ValueError(f"No player matching {token!r} found in roster.")

    raise ValueError("Missing required field 'from_index' or 'from_player'")


def _ipc_error_status(error_code: str) -> int:
    """Map DLL IPC error codes to HTTP status codes."""
    if error_code in {"invalid_value", "invalid_slot", "missing_arguments", "out_of_range"}:
        return 400
    return 409


class WebUIHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying mod IPC and backup directory configuration."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[BaseHTTPRequestHandler],
        *,
        ipc_dir: Path | str = DEFAULT_IPC_DIR,
        remote_dir: Path | str = DEFAULT_REMOTE_SAVES,
        backup_root: Path | str = DEFAULT_BACKUP_ROOT,
        exe_bak_path: Path | str = DEFAULT_EXE_BAK_PATH,
        game_dir: Path | str | None = None,
    ) -> None:
        self.ipc_dir = Path(ipc_dir)
        self.remote_dir = Path(remote_dir)
        self.backup_root = Path(backup_root)
        self.exe_bak_path = Path(exe_bak_path)
        self.game_dir = Path(game_dir) if game_dir is not None else self.exe_bak_path.parent
        super().__init__(server_address, RequestHandlerClass)


class WebUIRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the NBA 2K17 offline mod dashboard and REST API."""

    server: WebUIHTTPServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:
        """Silence default BaseHTTPRequestHandler stderr logging."""
        return

    def _client(self) -> IPCClient:
        return IPCClient(self.server.ipc_dir)

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def _send_html(self, status_code: int, html: str) -> None:
        encoded = html.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def _read_json_body(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None or not raw_len.strip():
            return {}
        try:
            length = int(raw_len.strip())
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header") from exc
        if length < 0 or length > MAX_REQUEST_BODY_BYTES:
            raise ValueError("Request body size out of range")
        if length == 0:
            return {}
        raw_bytes = self.rfile.read(length)
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid JSON request body: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Request JSON body must be an object")
        return parsed

    def _run_safely(self, fn: Any) -> None:
        try:
            status_code, payload = fn()
        except _HTTPError as exc:
            self._send_json(exc.status_code, {"ok": False, "error": exc.message})
        except TimeoutError as exc:
            self._send_json(503, {"ok": False, "error": str(exc)})
        except FileNotFoundError as exc:
            self._send_json(404, {"ok": False, "error": str(exc)})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})
        else:
            self._send_json(status_code, payload)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query, keep_blank_values=True)

        if path == "/":
            self._send_html(200, DASHBOARD_HTML)
            return

        routes = {
            "/api/status": lambda: self._handle_get_status(),
            "/api/roster": lambda: self._handle_get_roster(query),
            "/api/animations": lambda: self._handle_get_animations(query),
            "/api/presets": lambda: self._handle_get_presets(),
            "/api/accessories": lambda: self._handle_get_accessories(query),
            "/api/shoes": lambda: self._handle_get_shoes(query),
            "/api/tattoos": lambda: self._handle_get_tattoos(query),
            "/api/tattoos/presets": lambda: self._handle_get_tattoo_presets(query),
            "/api/superstars": lambda: self._handle_get_superstars(),
        }
        handler = routes.get(path)
        if handler is None:
            self._send_json(404, {"ok": False, "error": f"Unknown endpoint: {path}"})
            return
        self._run_safely(handler)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        routes = {
            "/api/catalog/refresh": self._handle_post_catalog_refresh,
            "/api/backup-saves": self._handle_post_backup_saves,
            "/api/unlock": self._handle_post_unlock,
            "/api/animations/set": self._handle_post_animations_set,
            "/api/animations/copy": self._handle_post_animations_copy,
            "/api/presets/save": self._handle_post_presets_save,
            "/api/presets/apply": self._handle_post_presets_apply,
            "/api/accessories/set": self._handle_post_accessories_set,
            "/api/accessories/copy": self._handle_post_accessories_copy,
            "/api/shoes/set": self._handle_post_shoes_set,
            "/api/shoes/copy": self._handle_post_shoes_copy,
            "/api/tattoos/inject": self._handle_post_tattoos_inject,
            "/api/tattoos/remove": self._handle_post_tattoos_remove,
            "/api/tattoos/clear": self._handle_post_tattoos_clear,
            "/api/tattoos/presets/apply": self._handle_post_tattoos_presets_apply,
            "/api/superstars/apply": self._handle_post_superstars_apply,
        }
        handler = routes.get(path)
        if handler is None:
            self._send_json(404, {"ok": False, "error": f"Unknown endpoint: {path}"})
            return

        def invoke() -> tuple[int, dict[str, Any]]:
            body = self._read_json_body()
            return handler(body)

        self._run_safely(invoke)

    # --- GET handlers ---

    def _handle_get_status(self) -> tuple[int, dict[str, Any]]:
        client = self._client()
        status = client.read_status()
        config = client.load_config()
        active = isinstance(status, dict) and bool(status.get("active", False))
        state = str(status.get("state", "offline")) if isinstance(status, dict) else "offline"
        myplayer_loaded = isinstance(status, dict) and bool(status.get("myplayer_loaded", False))
        player_count = int(status.get("player_count", 0)) if isinstance(status, dict) else 0
        return 200, {
            "ok": True,
            "active": active,
            "state": state,
            "myplayer_loaded": myplayer_loaded,
            "player_count": player_count,
            "status": status,
            "config": config,
        }

    def _handle_get_roster(self, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        client = self._client()
        players = _load_roster_players(client, self.server.ipc_dir, refresh=True)
        needle = (query.get("search", [""])[0] or "").strip().lower()
        if needle:
            players = [p for p in players if needle in p["name"].lower()]
        return 200, {"ok": True, "players": players, "count": len(players)}

    def _handle_get_animations(self, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        category = (query.get("category", [""])[0] or "").strip()
        payload: dict[str, Any] = {}
        if category:
            list_animation_slots(category)
            payload["category"] = category.lower()

        client = self._client()
        resp = client.send_command("anim_get", payload)
        if not resp.get("ok"):
            err = str(resp.get("error", "anim_get_failed"))
            return _ipc_error_status(err), {
                "ok": False,
                "error": err,
                "categories": list(ANIMATION_CATEGORIES),
                "slots": list_animation_slots(category or None),
            }

        option_map = load_slot_option_labels(
            ipc_dir=self.server.ipc_dir,
            exe_bak_path=self.server.exe_bak_path,
            game_dir=self.server.game_dir,
        )
        enriched_slots: list[dict[str, Any]] = []
        ram_labels_pending = False
        for raw_slot in resp.get("slots", []):
            if not isinstance(raw_slot, dict):
                continue
            entry = dict(raw_slot)
            name = str(entry.get("name", ""))
            max_val = int(entry.get("max", 0))
            entry["label"] = ANIMATION_SLOT_LABELS.get(name, name)
            slot_opts = option_map.get(name, {})
            resolved = len(slot_opts) > 0
            if not resolved:
                ram_labels_pending = True
            entry["options_resolved"] = resolved
            entry["options"] = [
                {"value": i, "label": slot_opts.get(i, f"Option #{i}")}
                for i in range(max_val + 1)
            ]
            enriched_slots.append(entry)

        return 200, {
            "ok": True,
            "categories": list(ANIMATION_CATEGORIES),
            "ram_labels_pending": ram_labels_pending,
            "slots": enriched_slots,
        }

    def _handle_get_presets(self) -> tuple[int, dict[str, Any]]:
        presets_dir = self.server.ipc_dir / "presets"
        names = list_presets(presets_dir=presets_dir)
        details: list[dict[str, Any]] = []
        for name in names:
            try:
                data = load_preset(name, presets_dir=presets_dir)
                anims = data.get("animations", {}) if isinstance(data, dict) else {}
                slot_count = len(anims) if isinstance(anims, dict) else 0
            except (ValueError, OSError, json.JSONDecodeError):
                slot_count = 0
            details.append({"name": name, "slot_count": slot_count})
        return 200, {"ok": True, "presets": names, "details": details}

    def _handle_get_accessories(self, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        slot_arg = (query.get("slot", [""])[0] or "").strip()
        category = (query.get("category", [""])[0] or "").strip()
        payload: dict[str, Any] = {}
        if slot_arg:
            slot_def = get_accessory_slot(slot_arg)
            payload["slot"] = slot_def["name"]
        if category:
            list_accessory_slots(category)

        client = self._client()
        resp = client.send_command("acc_get", payload)
        if not resp.get("ok"):
            err = str(resp.get("error", "acc_get_failed"))
            return _ipc_error_status(err), {
                "ok": False,
                "error": err,
                "categories": list(ACCESSORY_CATEGORIES),
                "slots": list_accessory_slots(category or None),
            }

        acc_values = resp.get("accessories", {})
        color_values = resp.get("colors", {})
        if not isinstance(acc_values, dict):
            acc_values = {}
        if not isinstance(color_values, dict):
            color_values = {}

        option_map = load_slot_option_labels(
            ipc_dir=self.server.ipc_dir,
            exe_bak_path=self.server.exe_bak_path,
            game_dir=self.server.game_dir,
        )
        slot_defs = [get_accessory_slot(slot_arg)] if slot_arg else list_accessory_slots(category or None)
        merged_slots: list[dict[str, Any]] = []
        for slot_def in slot_defs:
            name = slot_def["name"]
            cat = slot_def["category"]
            max_val = int(slot_def.get("max", 0))
            val_map = acc_values if cat == "accessory" else color_values
            entry = dict(slot_def)
            entry["label"] = ACCESSORY_SLOT_LABELS.get(name, name)
            slot_opts = option_map.get(name, {})
            entry["options"] = [
                {"value": i, "label": slot_opts.get(i, f"Option #{i}")}
                for i in range(max_val + 1)
            ]
            if name in val_map:
                entry["value"] = val_map[name]
            merged_slots.append(entry)

        return 200, {
            "ok": True,
            "categories": list(ACCESSORY_CATEGORIES),
            "accessories": acc_values,
            "colors": color_values,
            "slots": merged_slots,
        }

    def _handle_get_shoes(self, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        search = (query.get("search", [""])[0] or "").strip()
        client = self._client()
        resp = client.send_command("shoe_get")
        if not resp.get("ok"):
            err = str(resp.get("error", "shoe_get_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}

        cache_path = self.server.ipc_dir / "catalog_cache.json"
        catalog_available = True
        catalog_message = ""
        try:
            shoes = list_shoes(cache_path, search=search)
        except (ValueError, json.JSONDecodeError) as exc:
            shoes = []
            catalog_available = False
            catalog_message = str(exc)

        home_id = int(resp.get("home_shoe_id", 0) or 0)
        away_id = int(resp.get("away_shoe_id", 0) or 0)
        shoe_name_by_id = {int(s["shoe_id"]): f"{s.get('brand', '')} {s.get('name', '')}".strip() for s in shoes if "shoe_id" in s}

        return 200, {
            "ok": True,
            "home_shoe_id": home_id,
            "home_shoe_custom_id": resp.get("home_shoe_custom_id", 0),
            "home_shoe_name": shoe_name_by_id.get(home_id, ""),
            "away_shoe_id": away_id,
            "away_shoe_custom_id": resp.get("away_shoe_custom_id", 0),
            "away_shoe_name": shoe_name_by_id.get(away_id, ""),
            "shoes": shoes,
            "catalog_available": catalog_available,
            "catalog_message": catalog_message,
        }

    def _handle_get_tattoos(self, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        search = (query.get("search", [""])[0] or "").strip()
        client = self._client()
        resp = client.send_command("tattoo_slots")
        if not resp.get("ok"):
            err = str(resp.get("error", "tattoo_slots_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}

        raw_slots = resp.get("slots", [])
        enriched_slots: list[dict[str, Any]] = []
        if isinstance(raw_slots, list):
            for item in raw_slots:
                if not isinstance(item, dict):
                    continue
                entry = dict(item)
                zone_id = int(entry.get("zone", -1))
                entry["zone_name"] = TATTOO_ZONES.get(zone_id, f"zone_{zone_id}")
                entry["zone_label"] = TATTOO_ZONE_LABELS.get(zone_id, entry["zone_name"])
                enriched_slots.append(entry)

        cache_path = self.server.ipc_dir / "catalog_cache.json"
        catalog_available = True
        catalog_message = ""
        try:
            catalog = list_tattoos(
                search=search,
                cache_path=cache_path,
                exe_bak_path=self.server.exe_bak_path,
            )
            for item in catalog:
                item["display_name"] = format_tattoo_display_name(str(item.get("name", "")))
        except (ValueError, json.JSONDecodeError) as exc:
            catalog = []
            catalog_available = False
            catalog_message = str(exc)

        return 200, {
            "ok": True,
            "count": int(resp.get("count", len(enriched_slots))),
            "max_slots": int(resp.get("max_slots", DEFAULT_TATTOO_SLOT_COUNT)),
            "slots": enriched_slots,
            "zones": [
                {"id": zid, "name": zname, "label": TATTOO_ZONE_LABELS.get(zid, zname)}
                for zid, zname in TATTOO_ZONES.items()
            ],
            "catalog": catalog,
            "catalog_available": catalog_available,
            "catalog_message": catalog_message,
        }

    # --- POST handlers ---

    def _handle_post_catalog_refresh(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        del body
        client = self._client()
        commands = (
            ("catalog_refresh", "animations"),
            ("shoe_catalog_refresh", "shoes"),
            ("tattoo_catalog_refresh", "tattoos"),
        )
        results: dict[str, Any] = {}
        failures: list[str] = []
        for cmd, key in commands:
            resp = client.send_command(cmd)
            results[key] = resp
            if not resp.get("ok"):
                failures.append(f"{cmd}: {resp.get('error', 'unknown_error')}")
        if failures:
            return 409, {"ok": False, "error": "; ".join(failures), "results": results}
        return 200, {"ok": True, "results": results}

    def _handle_post_backup_saves(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        del body
        dest = backup_saves(self.server.remote_dir, self.server.backup_root)
        return 200, {"ok": True, "backup_dir": str(dest)}

    def _handle_post_unlock(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        feature = str(body.get("feature", "")).strip().lower()
        if feature not in UNLOCK_FEATURE_MAP:
            valid = ", ".join(UNLOCK_FEATURE_MAP)
            raise ValueError(f"Unknown unlock feature {body.get('feature')!r}. Valid: {valid}")
        enable = body.get("enable")
        if not isinstance(enable, bool):
            raise ValueError(f"Invalid 'enable' value {enable!r}: expected boolean")

        config_key, ipc_cmd = UNLOCK_FEATURE_MAP[feature]
        client = self._client()
        cfg = client.load_config()
        cfg[config_key] = enable
        client.save_config(cfg)

        status = client.read_status()
        if isinstance(status, dict) and bool(status.get("active", False)):
            resp = client.send_command(ipc_cmd, {"enable": enable})
            if not resp.get("ok"):
                err = str(resp.get("error", "unlock_failed"))
                return _ipc_error_status(err), {
                    "ok": False,
                    "error": err,
                    "feature": feature,
                    "enable": enable,
                    "config": cfg,
                }
            return 200, {
                "ok": True,
                "feature": feature,
                "enable": enable,
                "applied_live": True,
                "config": cfg,
                "response": resp,
            }

        return 200, {
            "ok": True,
            "feature": feature,
            "enable": enable,
            "applied_live": False,
            "config": cfg,
        }

    def _handle_post_animations_set(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if "slot" not in body or "value" not in body:
            raise ValueError("Missing required fields 'slot' and 'value'")
        raw_value = body["value"]
        if isinstance(raw_value, float):
            raise ValueError(f"Invalid value {raw_value!r}: expected integer")
        slot_name, int_val = validate_animation_slot_value(str(body["slot"]), raw_value)

        client = self._client()
        resp = client.send_command("anim_set", {"slot": slot_name, "value": int_val})
        if not resp.get("ok"):
            err = str(resp.get("error", "anim_set_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}
        return 200, {"ok": True, "slot": slot_name, "value": int_val, "response": resp}

    def _handle_post_animations_copy(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        client = self._client()
        from_index = _resolve_from_index(body, client, self.server.ipc_dir)
        payload: dict[str, Any] = {"from_index": from_index}
        category = str(body.get("category") or "").strip()
        if category:
            list_animation_slots(category)
            payload["category"] = category.lower()

        resp = client.send_command("anim_copy", payload)
        if not resp.get("ok"):
            err = str(resp.get("error", "anim_copy_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}
        return 200, {
            "ok": True,
            "from_index": from_index,
            "copied": int(resp.get("copied", 0)),
        }

    def _handle_post_presets_save(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        stem = validate_preset_name(body.get("name", ""))
        client = self._client()

        if "animations" in body and body["animations"] is not None:
            raw_anims = body["animations"]
            if not isinstance(raw_anims, dict) or not raw_anims:
                raise ValueError("'animations' must be a non-empty object")
            animations: dict[str, int] = {}
            for slot_name, val in raw_anims.items():
                if isinstance(val, float):
                    raise ValueError(f"Invalid value {val!r} for slot {slot_name!r}: expected integer")
                validated_slot, validated_val = validate_animation_slot_value(str(slot_name), val)
                animations[validated_slot] = validated_val
        else:
            resp = client.send_command("anim_get")
            if not resp.get("ok"):
                err = str(resp.get("error", "anim_get_failed"))
                return _ipc_error_status(err), {"ok": False, "error": err}
            animations = {}
            for entry in resp.get("slots", []):
                if isinstance(entry, dict) and "name" in entry and "value" in entry:
                    animations[str(entry["name"])] = int(entry["value"])

        preset_data = {"name": stem, "animations": animations}
        saved_path = save_preset(stem, preset_data, presets_dir=self.server.ipc_dir / "presets")
        return 200, {
            "ok": True,
            "name": stem,
            "slot_count": len(animations),
            "path": str(saved_path),
        }

    def _handle_post_presets_apply(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        stem = validate_preset_name(body.get("name", ""))
        presets_dir = self.server.ipc_dir / "presets"
        data = load_preset(stem, presets_dir=presets_dir)
        if "animations" in data:
            raw_anims = data["animations"]
        else:
            raw_anims = {k: v for k, v in data.items() if k != "name"}
        if not isinstance(raw_anims, dict) or not raw_anims:
            raise ValueError(f"Preset {stem!r} contains no animation slots")

        validated: list[tuple[str, int]] = []
        for slot_name, val in raw_anims.items():
            if isinstance(val, float):
                raise ValueError(f"Invalid value {val!r} for slot {slot_name!r}: expected integer")
            validated.append(validate_animation_slot_value(str(slot_name), val))

        client = self._client()
        for slot_name, int_val in validated:
            resp = client.send_command("anim_set", {"slot": slot_name, "value": int_val})
            if not resp.get("ok"):
                err = str(resp.get("error", "anim_set_failed"))
                return _ipc_error_status(err), {
                    "ok": False,
                    "error": f"Failed setting {slot_name}={int_val}: {err}",
                }

        return 200, {"ok": True, "name": stem, "applied": len(validated)}

    def _handle_post_accessories_set(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if "slot" not in body or "value" not in body:
            raise ValueError("Missing required fields 'slot' and 'value'")
        raw_value = body["value"]
        if isinstance(raw_value, float):
            raise ValueError(f"Invalid value {raw_value!r}: expected integer")
        slot_name, int_val = validate_accessory_slot_value(str(body["slot"]), raw_value)

        client = self._client()
        resp = client.send_command("acc_set", {"slot": slot_name, "value": int_val})
        if not resp.get("ok"):
            err = str(resp.get("error", "acc_set_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}
        return 200, {"ok": True, "slot": slot_name, "value": int_val, "response": resp}

    def _handle_post_accessories_copy(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        client = self._client()
        from_index = _resolve_from_index(body, client, self.server.ipc_dir)
        resp = client.send_command("acc_copy", {"from_index": from_index})
        if not resp.get("ok"):
            err = str(resp.get("error", "acc_copy_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}
        return 200, {
            "ok": True,
            "from_index": from_index,
            "copied": int(resp.get("copied", 0)),
        }

    def _handle_post_shoes_set(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        slot = str(body.get("slot", body.get("side", ""))).strip().lower()
        if slot not in {"home", "away", "both"}:
            raise ValueError(f"Invalid shoe slot {slot!r}; expected 'home', 'away', or 'both'")

        raw_shoe = body.get("shoe_id", body.get("shoe"))
        shoe_id = _parse_shoe_id_input(raw_shoe, self.server.ipc_dir / "catalog_cache.json")

        custom_id: int | None = None
        if "custom_id" in body and body["custom_id"] is not None and body["custom_id"] != "":
            custom_id = _parse_int_strict(body["custom_id"], "custom_id")
            if custom_id < 0 or custom_id > 0xFFFFFFFF:
                raise ValueError(f"custom_id {custom_id} out of range (valid: 0..{0xFFFFFFFF})")

        sides = ["home", "away"] if slot == "both" else [slot]
        client = self._client()
        for side in sides:
            payload: dict[str, Any] = {"side": side, "shoe_id": shoe_id}
            if custom_id is not None:
                payload["custom_id"] = custom_id
            resp = client.send_command("shoe_set", payload)
            if not resp.get("ok"):
                err = str(resp.get("error", "shoe_set_failed"))
                return _ipc_error_status(err), {"ok": False, "error": err, "side": side}

        result: dict[str, Any] = {
            "ok": True,
            "slot": slot,
            "sides": sides,
            "shoe_id": shoe_id,
        }
        if custom_id is not None:
            result["custom_id"] = custom_id
        return 200, result

    def _handle_post_shoes_copy(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        client = self._client()
        from_index = _resolve_from_index(body, client, self.server.ipc_dir)
        resp = client.send_command("shoe_copy", {"from_index": from_index})
        if not resp.get("ok"):
            err = str(resp.get("error", "shoe_copy_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}
        return 200, {
            "ok": True,
            "from_index": from_index,
            "copied": int(resp.get("copied", 0)),
        }

    def _handle_post_tattoos_inject(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if "zone" not in body or body["zone"] is None or body["zone"] == "":
            raise ValueError("Missing required field 'zone'")
        zone = resolve_tattoo_zone(body["zone"])

        raw_tid = body.get("tattoo_id", body.get("id"))
        tattoo_id = _parse_tattoo_id_input(
            raw_tid,
            cache_path=self.server.ipc_dir / "catalog_cache.json",
            exe_bak_path=self.server.exe_bak_path,
        )

        payload: dict[str, Any] = {"zone": zone, "tattoo_id": tattoo_id}

        if "slot" in body and body["slot"] is not None and body["slot"] != "":
            slot_idx = _parse_int_strict(body["slot"], "slot")
            if slot_idx < 0 or slot_idx >= DEFAULT_TATTOO_SLOT_COUNT:
                raise ValueError(
                    f"Tattoo slot {slot_idx} out of range (valid: 0..{DEFAULT_TATTOO_SLOT_COUNT - 1})"
                )
            payload["slot"] = slot_idx

        for field_name in ("x", "y", "scale", "rotation"):
            if field_name in body and body[field_name] is not None and body[field_name] != "":
                payload[field_name] = _parse_finite_float(body[field_name], field_name)

        client = self._client()
        resp = client.send_command("tattoo_inject", payload)
        if not resp.get("ok"):
            err = str(resp.get("error", "tattoo_inject_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}

        return 200, {
            "ok": True,
            "slot": resp.get("slot", payload.get("slot")),
            "zone": resp.get("zone", zone),
            "tattoo_id": resp.get("tattoo_id", tattoo_id),
            "count": resp.get("count"),
        }

    def _handle_post_tattoos_remove(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if "slot" not in body or body["slot"] is None or body["slot"] == "":
            raise ValueError("Missing required field 'slot'")
        slot_idx = _parse_int_strict(body["slot"], "slot")
        if slot_idx < 0 or slot_idx >= DEFAULT_TATTOO_SLOT_COUNT:
            raise ValueError(
                f"Tattoo slot {slot_idx} out of range (valid: 0..{DEFAULT_TATTOO_SLOT_COUNT - 1})"
            )

        client = self._client()
        resp = client.send_command("tattoo_remove", {"slot": slot_idx})
        if not resp.get("ok"):
            err = str(resp.get("error", "tattoo_remove_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}

        return 200, {
            "ok": True,
            "removed_slot": resp.get("removed_slot", slot_idx),
            "count": resp.get("count", 0),
        }

    def _handle_post_tattoos_clear(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        del body
        client = self._client()
        resp = client.send_command("tattoo_clear")
        if not resp.get("ok"):
            err = str(resp.get("error", "tattoo_clear_failed"))
            return _ipc_error_status(err), {"ok": False, "error": err}
        return 200, {"ok": True, "cleared": resp.get("cleared", 0)}

    def _handle_get_tattoo_presets(self, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        raw_scope = (query.get("scope", [""])[0] or "").strip()
        resolved_scope = resolve_tattoo_preset_scope(raw_scope or "upper_body")
        return 200, {
            "ok": True,
            "scope": resolved_scope,
            "scopes": TATTOO_PRESET_SCOPES,
            "presets": list_tattoo_presets(scope=resolved_scope),
        }

    def _handle_post_tattoos_presets_apply(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        preset_id = str(body.get("id", "")).strip()
        raw_scope = body.get("scope", "upper_body")
        resolved_scope = (
            "upper_body"
            if raw_scope is None or raw_scope == ""
            else resolve_tattoo_preset_scope(str(raw_scope))
        )
        get_tattoo_preset(preset_id, scope=resolved_scope)

        clear_existing: bool | None
        if "clear_existing" in body and body["clear_existing"] is not None:
            if not isinstance(body["clear_existing"], bool):
                raise ValueError(
                    f"Invalid 'clear_existing' value {body['clear_existing']!r}: expected boolean"
                )
            clear_existing = body["clear_existing"]
        else:
            clear_existing = None

        res = apply_tattoo_preset(
            self._client(),
            preset_id,
            clear_existing=clear_existing,
            scope=resolved_scope,
        )
        if not res.get("ok"):
            err = str(res.get("error", "tattoo_inject_failed"))
            return _ipc_error_status(err), res
        return 200, res

    def _handle_get_superstars(self) -> tuple[int, dict[str, Any]]:
        return 200, {"ok": True, "packs": list_superstar_packs()}

    def _handle_post_superstars_apply(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        pack_id = str(body.get("id", "")).strip()
        if not pack_id:
            raise ValueError("Missing required field 'id'")
        pack = get_superstar_pack(pack_id)

        include_animations = body.get("include_animations", True)
        include_accessories = body.get("include_accessories", True)
        include_shoes = body.get("include_shoes", True)
        include_tattoos = body.get("include_tattoos", False)
        for flag_name, flag_val in (
            ("include_animations", include_animations),
            ("include_accessories", include_accessories),
            ("include_shoes", include_shoes),
            ("include_tattoos", include_tattoos),
        ):
            if not isinstance(flag_val, bool):
                raise ValueError(f"Invalid {flag_name!r}: expected boolean")
        if not (include_animations or include_accessories or include_shoes or include_tattoos):
            raise ValueError(
                "At least one of include_animations, include_accessories, include_shoes, include_tattoos must be true"
            )

        client = self._client()
        n_anim = 0
        n_acc = 0
        n_shoe = 0
        n_tat = 0

        if include_animations:
            for slot, val in pack["animations"].items():
                resp = client.send_command("anim_set", {"slot": slot, "value": int(val)})
                if not resp.get("ok"):
                    err = str(resp.get("error", "anim_set_failed"))
                    return _ipc_error_status(err), {"ok": False, "error": f"{slot}: {err}"}
                n_anim += 1

        if include_accessories:
            for slot, val in pack["accessories"].items():
                resp = client.send_command("acc_set", {"slot": slot, "value": int(val)})
                if not resp.get("ok"):
                    err = str(resp.get("error", "acc_set_failed"))
                    return _ipc_error_status(err), {"ok": False, "error": f"{slot}: {err}"}
                n_acc += 1

        if include_shoes:
            shoe_id = int(pack["shoe"]["shoe_id"])
            for side in ("home", "away"):
                resp = client.send_command("shoe_set", {"side": side, "shoe_id": shoe_id})
                if not resp.get("ok"):
                    err = str(resp.get("error", "shoe_set_failed"))
                    return _ipc_error_status(err), {"ok": False, "error": f"shoe_{side}: {err}"}
                n_shoe += 1

        pack_tattoos = pack.get("tattoos", ())
        if include_tattoos and pack_tattoos:
            resp = client.send_command("tattoo_clear")
            if not resp.get("ok"):
                err = str(resp.get("error", "tattoo_clear_failed"))
                return _ipc_error_status(err), {"ok": False, "error": f"tattoo_clear: {err}"}
            for tat in pack_tattoos:
                payload = {
                    "zone": resolve_tattoo_zone(tat["zone"]),
                    "tattoo_id": int(tat["tattoo_id"]),
                    "x": float(tat["x"]),
                    "y": float(tat["y"]),
                    "scale": float(tat["scale"]),
                    "rotation": float(tat["rotation"]),
                }
                resp = client.send_command("tattoo_inject", payload)
                if not resp.get("ok"):
                    err = str(resp.get("error", "tattoo_inject_failed"))
                    return _ipc_error_status(err), {"ok": False, "error": f"tattoo_inject: {err}"}
                n_tat += 1

        return 200, {
            "ok": True,
            "id": pack["id"],
            "name": pack["name"],
            "applied_animations": n_anim,
            "applied_accessories": n_acc,
            "applied_shoes": n_shoe,
            "applied_tattoos": n_tat,
            "shoe_name": pack["shoe"]["name"],
        }


def create_web_ui_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    ipc_dir: Path | str = DEFAULT_IPC_DIR,
    remote_dir: Path | str = DEFAULT_REMOTE_SAVES,
    backup_root: Path | str = DEFAULT_BACKUP_ROOT,
    exe_bak_path: Path | str = DEFAULT_EXE_BAK_PATH,
) -> WebUIHTTPServer:
    """Create a configured WebUIHTTPServer instance."""
    return WebUIHTTPServer(
        (host, port),
        WebUIRequestHandler,
        ipc_dir=ipc_dir,
        remote_dir=remote_dir,
        backup_root=backup_root,
        exe_bak_path=exe_bak_path,
    )


def run_web_ui(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    ipc_dir: Path | str = DEFAULT_IPC_DIR,
    open_browser: bool = True,
    remote_dir: Path | str = DEFAULT_REMOTE_SAVES,
    backup_root: Path | str = DEFAULT_BACKUP_ROOT,
    exe_bak_path: Path | str = DEFAULT_EXE_BAK_PATH,
) -> None:
    """Start the local web dashboard server and block until interrupted."""
    server = create_web_ui_server(
        host=host,
        port=port,
        ipc_dir=ipc_dir,
        remote_dir=remote_dir,
        backup_root=backup_root,
        exe_bak_path=exe_bak_path,
    )
    bound_host, bound_port = server.server_address[:2]
    url = f"http://{bound_host}:{bound_port}"
    print(f"NBA 2K17 Mod Studio listening at {url} (ipc_dir={server.ipc_dir})")
    if open_browser:
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NBA 2K17 Mod Studio.")
    finally:
        server.server_close()


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>NBA 2K17 Offline Mod Studio</title>
<style>
  :root {
    --bg: #0b0f17;
    --panel: #131a26;
    --panel-2: #192233;
    --border: #273349;
    --text: #e6edf7;
    --muted: #93a4be;
    --accent: #f97316;
    --accent-2: #38bdf8;
    --ok: #22c55e;
    --warn: #eab308;
    --err: #ef4444;
    --radius: 10px;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    line-height: 1.45;
  }
  header {
    position: sticky;
    top: 0;
    z-index: 20;
    background: rgba(11, 15, 23, 0.94);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .brand-mark {
    width: 34px;
    height: 34px;
    border-radius: 8px;
    background: linear-gradient(135deg, var(--accent), #ea580c);
    display: grid;
    place-items: center;
    font-weight: 800;
    color: #fff;
    font-size: 14px;
    letter-spacing: 0.5px;
  }
  .brand h1 {
    margin: 0;
    font-size: 17px;
    font-weight: 700;
  }
  .brand .sub {
    font-size: 12px;
    color: var(--muted);
  }
  .status-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid var(--border);
    background: var(--panel);
  }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--muted);
  }
  .dot.ok { background: var(--ok); box-shadow: 0 0 8px var(--ok); }
  .dot.warn { background: var(--warn); }
  .dot.err { background: var(--err); }
  nav.tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    padding: 12px 24px 0;
    border-bottom: 1px solid var(--border);
    background: var(--bg);
  }
  nav.tabs button {
    border: 1px solid transparent;
    border-bottom: none;
    background: transparent;
    color: var(--muted);
    padding: 10px 16px;
    font-size: 14px;
    font-weight: 600;
    border-radius: 8px 8px 0 0;
    cursor: pointer;
  }
  nav.tabs button:hover { color: var(--text); background: var(--panel); }
  nav.tabs button.active {
    color: var(--text);
    background: var(--panel);
    border-color: var(--border);
    box-shadow: inset 0 2px 0 var(--accent);
  }
  main {
    max-width: 1280px;
    margin: 0 auto;
    padding: 20px 24px 48px;
  }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }
  .grid-2 {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    gap: 16px;
  }
  .grid-4 {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 12px;
    margin-bottom: 16px;
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
    margin-bottom: 16px;
  }
  .card h2, .card h3 {
    margin: 0 0 10px;
    font-size: 15px;
    font-weight: 700;
  }
  .stat-label { font-size: 12px; color: var(--muted); }
  .stat-value { font-size: 20px; font-weight: 700; margin-top: 4px; }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  .between {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .toggle-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 12px 0;
    border-top: 1px solid var(--border);
  }
  .toggle-row:first-of-type { border-top: none; padding-top: 4px; }
  .toggle-title { font-weight: 600; font-size: 14px; }
  .toggle-desc { font-size: 12px; color: var(--muted); }
  .switch {
    position: relative;
    display: inline-block;
    width: 46px;
    height: 26px;
    flex-shrink: 0;
  }
  .switch input { opacity: 0; width: 0; height: 0; }
  .slider {
    position: absolute;
    inset: 0;
    cursor: pointer;
    background: #334155;
    border-radius: 999px;
    transition: 0.2s;
  }
  .slider::before {
    content: "";
    position: absolute;
    height: 20px;
    width: 20px;
    left: 3px;
    top: 3px;
    background: #fff;
    border-radius: 50%;
    transition: 0.2s;
  }
  .switch input:checked + .slider { background: var(--ok); }
  .switch input:checked + .slider::before { transform: translateX(20px); }
  button.btn {
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 7px 12px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  button.btn:hover { border-color: var(--accent-2); }
  button.btn.primary {
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
  }
  button.btn.primary:hover { filter: brightness(1.08); }
  button.btn.secondary {
    background: #0ea5e9;
    border-color: #0ea5e9;
    color: #07121d;
  }
  button.btn.danger {
    background: rgba(239, 68, 68, 0.16);
    border-color: rgba(239, 68, 68, 0.5);
    color: #fca5a5;
  }
  button.btn.sm { padding: 5px 9px; font-size: 12px; }
  input, select {
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 7px 10px;
    font-size: 13px;
  }
  input[type="number"] { width: 92px; }
  .pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 12px;
  }
  .pill {
    background: var(--panel-2);
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .pill.active {
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }
  th, td {
    text-align: left;
    padding: 9px 10px;
    border-bottom: 1px solid var(--border);
    vertical-align: middle;
  }
  th {
    color: var(--muted);
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .table-wrap {
    max-height: 480px;
    overflow: auto;
    border: 1px solid var(--border);
    border-radius: 8px;
  }
  .muted { color: var(--muted); font-size: 12px; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .slot-title { font-weight: 600; font-size: 13px; color: var(--text); }
  .slot-key { font-size: 11px; color: var(--muted); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .slot-select { min-width: 240px; max-width: 340px; width: 100%; }
  .slot-select.dirty { border-color: var(--accent); box-shadow: 0 0 0 1px rgba(249, 115, 22, 0.35); }
  .opt-wrap { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .opt-filter { width: 130px; font-size: 12px; padding: 5px 8px; }
  .info-banner {
    background: rgba(56, 189, 248, 0.1);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #bae6fd;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 12px;
    margin-bottom: 12px;
    display: none;
  }
  .info-banner.visible { display: block; }
  .superstar-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 16px;
  }
  .superstar-card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
    border-top: 3px solid var(--accent);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 12px;
  }
  .superstar-card h3 { margin: 0 0 2px; font-size: 16px; }
  .superstar-sub { font-size: 12px; color: var(--muted); margin-bottom: 8px; }
  .superstar-list { margin: 0; padding-left: 18px; font-size: 12px; color: var(--text); }
  .superstar-list li { margin-bottom: 4px; }
  #toast-area {
    position: fixed;
    right: 18px;
    bottom: 18px;
    z-index: 50;
    display: flex;
    flex-direction: column;
    gap: 8px;
    max-width: 380px;
  }
  .toast {
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-left: 4px solid var(--accent-2);
    color: var(--text);
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 13px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
  }
  .toast.ok { border-left-color: var(--ok); }
  .toast.err { border-left-color: var(--err); }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="brand-mark">2K17</div>
    <div>
      <h1>NBA 2K17 Offline Mod Studio</h1>
      <div class="sub">Local RAM &amp; Config Controller</div>
    </div>
  </div>
  <div class="status-bar">
    <span class="badge"><span id="status-dot" class="dot"></span><span id="status-text">Checking...</span></span>
    <span class="badge" id="myplayer-badge">MyPLAYER: --</span>
    <span class="badge" id="roster-badge">Roster: --</span>
    <button class="btn sm" id="btn-refresh-all">Refresh</button>
  </div>
</header>

<nav class="tabs" id="main-tabs">
  <button class="active" data-tab="overview">Overview &amp; Unlocks</button>
  <button data-tab="superstars">Superstar Packs</button>
  <button data-tab="animations">Animations &amp; Presets</button>
  <button data-tab="accessories">Accessories &amp; Colors</button>
  <button data-tab="shoes">Shoes</button>
  <button data-tab="tattoos">Tattoos</button>
</nav>

<main>
  <!-- TAB 1: OVERVIEW & UNLOCKS -->
  <section id="tab-overview" class="tab-panel active">
    <div class="grid-4">
      <div class="card">
        <div class="stat-label">Game Hook</div>
        <div class="stat-value" id="ov-active">Offline</div>
      </div>
      <div class="card">
        <div class="stat-label">Game State</div>
        <div class="stat-value" id="ov-state">offline</div>
      </div>
      <div class="card">
        <div class="stat-label">MyPLAYER</div>
        <div class="stat-value" id="ov-myplayer">Not Loaded</div>
      </div>
      <div class="card">
        <div class="stat-label">Roster Count</div>
        <div class="stat-value" id="ov-players">0</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Runtime &amp; Startup Unlocks</h2>
        <div class="toggle-row">
          <div>
            <div class="toggle-title">Accessories Unlock</div>
            <div class="toggle-desc">Bypass accessory restrictions &amp; VC gating (`bypass_accessory_restrictions`)</div>
          </div>
          <label class="switch"><input type="checkbox" data-unlock="accessories" /><span class="slider"></span></label>
        </div>
        <div class="toggle-row">
          <div>
            <div class="toggle-title">Shoes Unlock</div>
            <div class="toggle-desc">Bypass shoe restrictions &amp; unlock retail catalog (`bypass_shoe_restrictions`)</div>
          </div>
          <label class="switch"><input type="checkbox" data-unlock="shoes" /><span class="slider"></span></label>
        </div>
        <div class="toggle-row">
          <div>
            <div class="toggle-title">Tattoos Menu Unlock</div>
            <div class="toggle-desc">Unlock offline tattoos menu &amp; inventory (`unlock_tattoos_menu`)</div>
          </div>
          <label class="switch"><input type="checkbox" data-unlock="tattoos" /><span class="slider"></span></label>
        </div>
        <div class="toggle-row">
          <div>
            <div class="toggle-title">MyCAREER Menus Unlock</div>
            <div class="toggle-desc">Unlock offline MyPLAYER appearance/store nav menus (`unlock_career_menus`)</div>
          </div>
          <label class="switch"><input type="checkbox" data-unlock="menus" /><span class="slider"></span></label>
        </div>
        <div class="toggle-row">
          <div>
            <div class="toggle-title">Animations Ownership Unlock</div>
            <div class="toggle-desc">Unlock all animations in MyPLAYER Inventory &amp; Store (`unlock_animations`)</div>
          </div>
          <label class="switch"><input type="checkbox" data-unlock="animations" /><span class="slider"></span></label>
        </div>
        <div class="toggle-row">
          <div>
            <div class="toggle-title">MyCourt / Park Animations in NBA Games (Experimental)</div>
            <div class="toggle-desc">Enable Jumpshot Landings, Park Dunks (park_dunk_1..7 with 100x weight), Park anim bank, and Park jog in NBA matches (`enable_park_anims_in_nba`)</div>
          </div>
          <label class="switch"><input type="checkbox" data-unlock="park_anims_in_nba" /><span class="slider"></span></label>
        </div>
      </div>

      <div class="card">
        <h2>Catalogs &amp; Save Backups</h2>
        <p class="muted">Dump live RAM animation, shoe, and tattoo catalogs into <code>mod_ipc</code>, or create a timestamped snapshot of your CODEX 385760 saves.</p>
        <div class="row" style="margin-top: 12px;">
          <button class="btn primary" id="btn-catalog-refresh">Refresh RAM Catalogs</button>
          <button class="btn secondary" id="btn-backup-saves">Backup Saves</button>
        </div>
        <div id="utility-result" class="muted mono" style="margin-top: 14px;"></div>
      </div>
    </div>
  </section>

  <!-- TAB 1B: SUPERSTAR PACKS -->
  <section id="tab-superstars" class="tab-panel">
    <div class="card">
      <div class="between">
        <div>
          <h2>NBA Superstar Preset Packs (1-Click Build)</h2>
          <div class="muted">Apply full animations (79 slots), signature gear/colors, flagship shoes, and optional tattoos in one click. Remember to save MyCAREER in-game afterward.</div>
        </div>
        <div class="row" style="gap: 14px;">
          <label class="row" style="font-size: 12px; color: var(--muted); cursor: pointer;">
            <input id="superstar-include-tattoos" type="checkbox" />
            Apply signature tattoos (when pack includes tattoos)
          </label>
          <input id="superstar-search" type="text" placeholder="Filter superstar, role, or shoe..." style="min-width: 240px;" />
        </div>
      </div>
    </div>
    <div id="superstar-grid" class="superstar-grid">
      <div class="card muted">Open this tab to load Superstar Packs...</div>
    </div>
  </section>

  <!-- TAB 2: ANIMATIONS & PRESETS -->
  <section id="tab-animations" class="tab-panel">
    <div class="grid-2">
      <div class="card">
        <h3>Copy Animations from NBA Player</h3>
        <div class="row">
          <button class="btn sm" id="btn-load-roster-anim">Load Roster</button>
          <select id="anim-copy-player" style="min-width: 220px;"><option value="">-- Select Player --</option></select>
          <input id="anim-copy-index" type="number" min="0" placeholder="Index" />
          <button class="btn primary sm" id="btn-anim-copy">Copy</button>
        </div>
      </div>
      <div class="card">
        <h3>Animation Presets</h3>
        <div class="row" style="margin-bottom: 8px;">
          <input id="preset-save-name" type="text" placeholder="Preset name (e.g. steph_curry)" style="flex:1; min-width:160px;" />
          <button class="btn primary sm" id="btn-preset-save">Save Preset</button>
        </div>
        <div class="row">
          <select id="preset-select" style="flex:1; min-width:160px;"><option value="">-- Saved Presets --</option></select>
          <button class="btn secondary sm" id="btn-preset-apply">Apply Preset</button>
        </div>
      </div>
    </div>

    <div class="card">
      <div id="anim-ram-banner" class="info-banner">
        Some Jump Shot / Free Throw / Post slots pull player names from live game RAM. Restart NBA 2K17 once (or click <strong>Refresh RAM Catalogs</strong> on the Overview tab) to load all player names.
      </div>
      <div class="between" style="margin-bottom: 10px;">
        <div class="pills" id="anim-category-pills"></div>
        <div class="row">
          <input id="anim-search" type="text" placeholder="Filter slots or options..." />
          <button class="btn sm" id="btn-anim-reload">Reload Live Values</button>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Slot</th><th>Category</th><th>Option</th><th>Action</th></tr></thead>
          <tbody id="anim-tbody"><tr><td colspan="4" class="muted">Open this tab or click Reload Live Values when MyPLAYER is loaded.</td></tr></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 3: ACCESSORIES & COLORS -->
  <section id="tab-accessories" class="tab-panel">
    <div class="card">
      <div class="between">
        <div class="row">
          <button class="btn sm" id="btn-load-roster-acc">Load Roster</button>
          <select id="acc-copy-player" style="min-width: 220px;"><option value="">-- Select Player --</option></select>
          <input id="acc-copy-index" type="number" min="0" placeholder="Index" />
          <button class="btn primary sm" id="btn-acc-copy">Copy Accessories &amp; Colors</button>
        </div>
        <div class="row">
          <select id="acc-category-filter">
            <option value="">All (51 slots)</option>
            <option value="accessory">Accessories (19)</option>
            <option value="color">Colors (32)</option>
          </select>
          <input id="acc-search" type="text" placeholder="Filter slot..." />
          <button class="btn sm" id="btn-acc-reload">Reload</button>
        </div>
      </div>
    </div>
    <div class="card">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Slot</th><th>Category</th><th>Option</th><th>Action</th></tr></thead>
          <tbody id="acc-tbody"><tr><td colspan="4" class="muted">Click Reload when MyPLAYER is loaded.</td></tr></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 4: SHOES -->
  <section id="tab-shoes" class="tab-panel">
    <div class="grid-2">
      <div class="card">
        <h3>Equipped MyPLAYER Shoes</h3>
        <div class="row" style="gap: 20px; margin-bottom: 12px;">
          <div><div class="stat-label">Home Shoe</div><div class="stat-value mono" id="shoe-home-val">--</div></div>
          <div><div class="stat-label">Away Shoe</div><div class="stat-value mono" id="shoe-away-val">--</div></div>
        </div>
        <div class="row" style="margin-bottom: 8px;">
          <select id="shoe-quick-select" style="flex:1; min-width:220px;" onchange="if(this.value){document.getElementById('shoe-id-input').value=this.value;}">
            <option value="">-- Quick-pick Shoe from Catalog --</option>
          </select>
        </div>
        <div class="row">
          <input id="shoe-id-input" type="number" min="0" max="16383" placeholder="Shoe ID" />
          <input id="shoe-custom-input" type="number" min="0" placeholder="Custom ID (opt)" style="width:130px;" />
          <button class="btn sm" onclick="equipShoe('home')">Equip Home</button>
          <button class="btn sm" onclick="equipShoe('away')">Equip Away</button>
          <button class="btn primary sm" onclick="equipShoe('both')">Equip Both</button>
        </div>
      </div>
      <div class="card">
        <h3>Copy Shoes from NBA Player</h3>
        <div class="row">
          <button class="btn sm" id="btn-load-roster-shoe">Load Roster</button>
          <select id="shoe-copy-player" style="min-width: 220px;"><option value="">-- Select Player --</option></select>
          <input id="shoe-copy-index" type="number" min="0" placeholder="Index" />
          <button class="btn primary sm" id="btn-shoe-copy">Copy Shoes</button>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="between" style="margin-bottom: 10px;">
        <h3>Shoe Catalog <span id="shoe-count" class="muted"></span></h3>
        <div class="row">
          <input id="shoe-search" type="text" placeholder="Search brand, name, or ID..." style="min-width:240px;" />
          <button class="btn sm" id="btn-shoe-reload">Reload</button>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Brand</th><th>Name</th><th>Custom UID</th><th>Equip</th></tr></thead>
          <tbody id="shoe-tbody"><tr><td colspan="5" class="muted">Click Reload when MyPLAYER is loaded.</td></tr></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 5: TATTOOS -->
  <section id="tab-tattoos" class="tab-panel">
    <div class="card">
      <div class="between" style="margin-bottom: 12px;">
        <div>
          <h3>Tattoo Presets (8 Themes × 4 Body Scopes)</h3>
          <div class="muted">Pre-calibrated dense tattoo layouts using NBA 2K17 UV bounds. Save MyCAREER in-game afterward to persist.</div>
        </div>
        <div class="row" style="gap: 12px;">
          <label class="row" style="font-size: 12px; color: var(--muted); cursor: pointer;">
            <input id="tattoo-preset-clear" type="checkbox" checked />
            Replace existing tattoos (for Upper Body &amp; Sleeves; Full Body always replaces; + Add Legs keeps existing)
          </label>
          <input id="tattoo-preset-search" type="text" placeholder="Filter theme, motif, or style..." style="min-width: 220px;" />
        </div>
      </div>
      <div id="tattoo-style-pills" class="pills">
        <button class="pill active" data-tat-style="">All Themes</button>
        <button class="pill" data-tat-style="greyscale">Greyscale</button>
        <button class="pill" data-tat-style="color">Full Color</button>
        <button class="pill" data-tat-style="blackwork">Blackwork</button>
      </div>
      <div id="tattoo-presets-grid" class="superstar-grid">
        <div class="card muted">Open this tab to load Tattoo Presets...</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="between" style="margin-bottom: 10px;">
          <h3>Placed Tattoos <span id="tattoo-slot-count" class="muted">0/100</span></h3>
          <div class="row">
            <button class="btn sm" id="btn-tattoo-reload">Reload</button>
            <button class="btn danger sm" id="btn-tattoo-clear">Clear All</button>
          </div>
        </div>
        <div class="table-wrap" style="max-height: 360px;">
          <table>
            <thead><tr><th>Slot</th><th>ID</th><th>Zone</th><th>Pos / Scale / Rot</th><th>Action</th></tr></thead>
            <tbody id="tattoo-slots-tbody"><tr><td colspan="5" class="muted">Click Reload when MyPLAYER is loaded.</td></tr></tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3>Inject Tattoo</h3>
        <div class="row" style="margin-bottom: 10px;">
          <label class="muted">Tattoo ID <input id="tat-id" type="number" min="1" max="1163" placeholder="1..1163" /></label>
          <label class="muted">Zone
            <select id="tat-zone">
              <option value="0">Left Arm</option>
              <option value="1">Right Arm</option>
              <option value="2">Chest</option>
              <option value="3">Back</option>
              <option value="6">Neck</option>
              <option value="4">Left Leg</option>
              <option value="5">Right Leg</option>
            </select>
          </label>
          <label class="muted">Slot (opt) <input id="tat-slot" type="number" min="0" max="99" placeholder="Auto" /></label>
        </div>
        <div class="row" style="margin-bottom: 12px;">
          <label class="muted">X <input id="tat-x" type="number" step="0.05" placeholder="Auto" /></label>
          <label class="muted">Y <input id="tat-y" type="number" step="0.05" placeholder="Auto" /></label>
          <label class="muted">Scale <input id="tat-scale" type="number" step="0.05" placeholder="Auto" /></label>
          <label class="muted">Rotation <input id="tat-rotation" type="number" step="1" placeholder="0" /></label>
        </div>
        <button class="btn primary" id="btn-tattoo-inject">Inject Tattoo</button>
      </div>
    </div>

    <div class="card">
      <div class="between" style="margin-bottom: 10px;">
        <h3>Tattoo Catalog Picker <span id="tattoo-catalog-count" class="muted"></span></h3>
        <input id="tattoo-search" type="text" placeholder="Search 1,163 tattoos (e.g. dragon, sleeve, skull)..." style="min-width:280px;" />
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Name / IFF</th><th>Action</th></tr></thead>
          <tbody id="tattoo-catalog-tbody"><tr><td colspan="3" class="muted">Loading catalog...</td></tr></tbody>
        </table>
      </div>
    </div>
  </section>
</main>

<div id="toast-area"></div>

<script>
const state = {
  animCategory: '',
  animations: [],
  accessories: [],
  shoes: [],
  tattooCatalog: [],
  tattooPresets: [],
  tattooPresetStyle: '',
  roster: [],
  superstars: [],
};

function toast(msg, type = 'info') {
  const area = document.getElementById('toast-area');
  const el = document.createElement('div');
  el.className = 'toast ' + (type === 'ok' ? 'ok' : type === 'err' ? 'err' : '');
  el.textContent = msg;
  area.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

async function api(url, method = 'GET', body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok || data.ok === false) {
    throw new Error(data.error || ('HTTP ' + res.status));
  }
  return data;
}

function esc(val) {
  return String(val ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

async function loadStatus() {
  try {
    const data = await api('/api/status');
    const dot = document.getElementById('status-dot');
    const stText = document.getElementById('status-text');
    dot.className = 'dot ' + (data.active ? 'ok' : 'warn');
    stText.textContent = data.active ? ('Connected (' + data.state + ')') : 'Offline (config mode)';
    document.getElementById('myplayer-badge').textContent = 'MyPLAYER: ' + (data.myplayer_loaded ? 'Loaded' : 'Not Loaded');
    document.getElementById('roster-badge').textContent = 'Roster: ' + data.player_count;

    document.getElementById('ov-active').textContent = data.active ? 'Active' : 'Offline';
    document.getElementById('ov-state').textContent = data.state;
    document.getElementById('ov-myplayer').textContent = data.myplayer_loaded ? 'Loaded' : 'Not Loaded';
    document.getElementById('ov-players').textContent = String(data.player_count || 0);

    const cfg = data.config || {};
    const map = {
      accessories: 'bypass_accessory_restrictions',
      shoes: 'bypass_shoe_restrictions',
      tattoos: 'unlock_tattoos_menu',
      menus: 'unlock_career_menus',
      animations: 'unlock_animations',
      park_anims_in_nba: 'enable_park_anims_in_nba',
    };
    document.querySelectorAll('input[data-unlock]').forEach(cb => {
      const key = map[cb.dataset.unlock];
      if (key in cfg) cb.checked = Boolean(cfg[key]);
    });
  } catch (err) {
    document.getElementById('status-dot').className = 'dot err';
    document.getElementById('status-text').textContent = 'Error';
  }
}

document.querySelectorAll('#main-tabs button').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('#main-tabs button').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
    if (btn.dataset.tab === 'superstars') loadSuperstars();
    if (btn.dataset.tab === 'animations') { loadAnimations(); loadPresets(); }
    if (btn.dataset.tab === 'accessories') loadAccessories();
    if (btn.dataset.tab === 'shoes') loadShoes();
    if (btn.dataset.tab === 'tattoos') { loadTattoos(); loadTattooPresets(); }
  });
});

document.querySelectorAll('input[data-unlock]').forEach(cb => {
  cb.addEventListener('change', async () => {
    const feature = cb.dataset.unlock;
    const enable = cb.checked;
    try {
      const res = await api('/api/unlock', 'POST', { feature, enable });
      toast(feature + ' unlock -> ' + (enable ? 'ON' : 'OFF') + (res.applied_live ? ' (live)' : ' (saved)'), 'ok');
    } catch (err) {
      cb.checked = !enable;
      toast('Unlock failed: ' + err.message, 'err');
    }
  });
});

document.getElementById('btn-refresh-all').addEventListener('click', loadStatus);

document.getElementById('btn-catalog-refresh').addEventListener('click', async () => {
  try {
    await api('/api/catalog/refresh', 'POST', {});
    document.getElementById('utility-result').textContent = 'RAM catalogs refreshed.';
    toast('Refreshed animation, shoe, and tattoo catalogs', 'ok');
  } catch (err) {
    document.getElementById('utility-result').textContent = 'Error: ' + err.message;
    toast('Catalog refresh failed: ' + err.message, 'err');
  }
});

document.getElementById('btn-backup-saves').addEventListener('click', async () => {
  try {
    const res = await api('/api/backup-saves', 'POST', {});
    document.getElementById('utility-result').textContent = 'Backup created: ' + res.backup_dir;
    toast('Saves backed up!', 'ok');
  } catch (err) {
    document.getElementById('utility-result').textContent = 'Backup failed: ' + err.message;
    toast('Backup failed: ' + err.message, 'err');
  }
});

async function loadRosterIntoSelects() {
  try {
    const res = await api('/api/roster');
    state.roster = res.players || [];
    const options = '<option value="">-- Select Player (' + state.roster.length + ') --</option>' +
      state.roster.map(p => `<option value="${esc(p.index)}">[${esc(p.index)}] ${esc(p.name)}</option>`).join('');
    ['anim-copy-player', 'acc-copy-player', 'shoe-copy-player'].forEach(id => {
      document.getElementById(id).innerHTML = options;
    });
    toast('Loaded ' + state.roster.length + ' roster players', 'ok');
  } catch (err) {
    toast('Roster load failed: ' + err.message, 'err');
  }
}

['btn-load-roster-anim', 'btn-load-roster-acc', 'btn-load-roster-shoe'].forEach(id => {
  document.getElementById(id).addEventListener('click', loadRosterIntoSelects);
});

function resolveCopyIndex(selectId, inputId) {
  const inputVal = document.getElementById(inputId).value.trim();
  if (inputVal !== '') return Number(inputVal);
  const selVal = document.getElementById(selectId).value;
  if (selVal !== '') return Number(selVal);
  throw new Error('Select a player or enter a player index');
}

function buildOptionSelectHtml(prefix, slotDef) {
  const curVal = Number(slotDef.value ?? 0);
  const opts = Array.isArray(slotDef.options) && slotDef.options.length
    ? slotDef.options
    : Array.from({length: Number(slotDef.max ?? 0) + 1}, (_, i) => ({value: i, label: 'Option #' + i}));
  const selectId = `${prefix}-val-${slotDef.name}`;
  const optionsHtml = opts.map(o =>
    `<option value="${esc(o.value)}" ${Number(o.value) === curVal ? 'selected' : ''}>${esc(o.label)} (#${esc(o.value)})</option>`
  ).join('');
  const filterHtml = opts.length > 20
    ? `<input class="opt-filter" type="text" placeholder="Search option..." oninput="filterSelectOptions('${esc(selectId)}', this.value)" />`
    : '';
  return `<div class="opt-wrap">${filterHtml}<select class="slot-select" id="${esc(selectId)}" data-live-val="${esc(curVal)}" onchange="this.classList.toggle('dirty', this.value !== this.dataset.liveVal)">${optionsHtml}</select></div>`;
}

function filterSelectOptions(selectId, query) {
  const sel = document.getElementById(selectId);
  if (!sel) return;
  const q = String(query || '').trim().toLowerCase();
  const cur = sel.value;
  const isAnim = selectId.startsWith('anim-val-');
  const slotName = selectId.replace(/^(anim|acc)-val-/, '');
  const list = isAnim ? state.animations : state.accessories;
  const slotDef = list.find(s => s.name === slotName);
  if (!slotDef || !Array.isArray(slotDef.options)) return;
  const filtered = slotDef.options.filter(o =>
    !q || String(o.label).toLowerCase().includes(q) || String(o.value) === cur
  );
  sel.innerHTML = filtered.map(o =>
    `<option value="${esc(o.value)}" ${String(o.value) === cur ? 'selected' : ''}>${esc(o.label)} (#${esc(o.value)})</option>`
  ).join('');
  sel.classList.toggle('dirty', sel.value !== sel.dataset.liveVal);
}

async function loadAnimations() {
  try {
    const data = await api('/api/animations');
    state.animations = data.slots || [];
    const banner = document.getElementById('anim-ram-banner');
    if (banner) banner.classList.toggle('visible', Boolean(data.ram_labels_pending));
    const cats = [''].concat(data.categories || []);
    document.getElementById('anim-category-pills').innerHTML = cats.map(c =>
      `<button class="pill ${state.animCategory === c ? 'active' : ''}" data-cat="${esc(c)}">${c ? esc(c.replace(/_/g, ' ')) : 'All'}</button>`
    ).join('');
    document.querySelectorAll('#anim-category-pills .pill').forEach(p => {
      p.addEventListener('click', () => {
        state.animCategory = p.dataset.cat;
        document.querySelectorAll('#anim-category-pills .pill').forEach(x => x.classList.toggle('active', x === p));
        renderAnimations();
      });
    });
    renderAnimations();
  } catch (err) {
    document.getElementById('anim-tbody').innerHTML = `<tr><td colspan="4" class="muted">${esc(err.message)}</td></tr>`;
  }
}

function renderAnimations() {
  const needle = document.getElementById('anim-search').value.trim().toLowerCase();
  const rows = state.animations.filter(s => {
    if (state.animCategory && s.category !== state.animCategory) return false;
    if (!needle) return true;
    const label = String(s.label || s.name || '').toLowerCase();
    const key = String(s.name || '').toLowerCase();
    const curOpt = (s.options || []).find(o => Number(o.value) === Number(s.value ?? 0));
    const curLabel = curOpt ? String(curOpt.label || '').toLowerCase() : '';
    return label.includes(needle) || key.includes(needle) || curLabel.includes(needle);
  });
  if (!rows.length) {
    document.getElementById('anim-tbody').innerHTML = '<tr><td colspan="4" class="muted">No matching slots.</td></tr>';
    return;
  }
  document.getElementById('anim-tbody').innerHTML = rows.map(s => `
    <tr>
      <td><div class="slot-title">${esc(s.label || s.name)}</div><div class="slot-key">${esc(s.name)}</div></td>
      <td>${esc(s.category)}</td>
      <td>${buildOptionSelectHtml('anim', s)}</td>
      <td><button class="btn primary sm" onclick="setAnim('${esc(s.name)}')">Apply</button></td>
    </tr>
  `).join('');
}

async function setAnim(slot) {
  const sel = document.getElementById('anim-val-' + slot);
  const raw = sel ? sel.value.trim() : '';
  if (raw === '') { toast('Select a value for ' + slot, 'err'); return; }
  const val = Number(raw);
  try {
    await api('/api/animations/set', 'POST', { slot, value: val });
    const item = state.animations.find(s => s.name === slot);
    if (item) item.value = val;
    if (sel) {
      sel.dataset.liveVal = String(val);
      sel.classList.remove('dirty');
    }
    toast('Set ' + slot + ' = ' + val, 'ok');
  } catch (err) {
    toast(err.message, 'err');
  }
}

document.getElementById('anim-search').addEventListener('input', renderAnimations);
document.getElementById('btn-anim-reload').addEventListener('click', loadAnimations);

document.getElementById('btn-anim-copy').addEventListener('click', async () => {
  try {
    const from_index = resolveCopyIndex('anim-copy-player', 'anim-copy-index');
    const body = { from_index };
    if (state.animCategory) body.category = state.animCategory;
    const res = await api('/api/animations/copy', 'POST', body);
    toast('Copied ' + res.copied + ' animation slot(s) from #' + from_index, 'ok');
    loadAnimations();
  } catch (err) {
    toast(err.message, 'err');
  }
});

async function loadPresets() {
  try {
    const res = await api('/api/presets');
    const list = res.presets || [];
    document.getElementById('preset-select').innerHTML = '<option value="">-- Saved Presets (' + list.length + ') --</option>' +
      list.map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join('');
  } catch (err) {
    toast('Preset list error: ' + err.message, 'err');
  }
}

document.getElementById('btn-preset-save').addEventListener('click', async () => {
  const name = document.getElementById('preset-save-name').value.trim();
  try {
    const res = await api('/api/presets/save', 'POST', { name });
    toast('Saved preset "' + res.name + '" (' + res.slot_count + ' slots)', 'ok');
    loadPresets();
  } catch (err) {
    toast(err.message, 'err');
  }
});

document.getElementById('btn-preset-apply').addEventListener('click', async () => {
  const name = document.getElementById('preset-select').value;
  try {
    const res = await api('/api/presets/apply', 'POST', { name });
    toast('Applied preset "' + res.name + '" (' + res.applied + ' slots)', 'ok');
    loadAnimations();
  } catch (err) {
    toast(err.message, 'err');
  }
});

async function loadAccessories() {
  try {
    const data = await api('/api/accessories');
    state.accessories = data.slots || [];
    renderAccessories();
  } catch (err) {
    document.getElementById('acc-tbody').innerHTML = `<tr><td colspan="4" class="muted">${esc(err.message)}</td></tr>`;
  }
}

function renderAccessories() {
  const cat = document.getElementById('acc-category-filter').value;
  const needle = document.getElementById('acc-search').value.trim().toLowerCase();
  const rows = state.accessories.filter(s => {
    if (cat && s.category !== cat) return false;
    if (!needle) return true;
    const label = String(s.label || s.name || '').toLowerCase();
    const key = String(s.name || '').toLowerCase();
    const curOpt = (s.options || []).find(o => Number(o.value) === Number(s.value ?? 0));
    const curLabel = curOpt ? String(curOpt.label || '').toLowerCase() : '';
    return label.includes(needle) || key.includes(needle) || curLabel.includes(needle);
  });
  if (!rows.length) {
    document.getElementById('acc-tbody').innerHTML = '<tr><td colspan="4" class="muted">No matching slots.</td></tr>';
    return;
  }
  document.getElementById('acc-tbody').innerHTML = rows.map(s => `
    <tr>
      <td><div class="slot-title">${esc(s.label || s.name)}</div><div class="slot-key">${esc(s.name)}</div></td>
      <td>${esc(s.category)}</td>
      <td>${buildOptionSelectHtml('acc', s)}</td>
      <td><button class="btn primary sm" onclick="setAcc('${esc(s.name)}')">Apply</button></td>
    </tr>
  `).join('');
}

async function setAcc(slot) {
  const sel = document.getElementById('acc-val-' + slot);
  const raw = sel ? sel.value.trim() : '';
  if (raw === '') { toast('Select a value for ' + slot, 'err'); return; }
  const val = Number(raw);
  try {
    await api('/api/accessories/set', 'POST', { slot, value: val });
    const item = state.accessories.find(s => s.name === slot);
    if (item) item.value = val;
    if (sel) {
      sel.dataset.liveVal = String(val);
      sel.classList.remove('dirty');
    }
    toast('Set ' + slot + ' = ' + val, 'ok');
  } catch (err) {
    toast(err.message, 'err');
  }
}

document.getElementById('acc-category-filter').addEventListener('change', renderAccessories);
document.getElementById('acc-search').addEventListener('input', renderAccessories);
document.getElementById('btn-acc-reload').addEventListener('click', loadAccessories);
document.getElementById('btn-acc-copy').addEventListener('click', async () => {
  try {
    const from_index = resolveCopyIndex('acc-copy-player', 'acc-copy-index');
    const res = await api('/api/accessories/copy', 'POST', { from_index });
    toast('Copied ' + res.copied + ' accessory slots from #' + from_index, 'ok');
    loadAccessories();
  } catch (err) {
    toast(err.message, 'err');
  }
});

async function loadShoes() {
  try {
    const q = encodeURIComponent(document.getElementById('shoe-search').value.trim());
    const data = await api('/api/shoes?search=' + q);
    const homeName = data.home_shoe_name ? `${data.home_shoe_name} (#${data.home_shoe_id})` : `${data.home_shoe_id} (uid:${data.home_shoe_custom_id})`;
    const awayName = data.away_shoe_name ? `${data.away_shoe_name} (#${data.away_shoe_id})` : `${data.away_shoe_id} (uid:${data.away_shoe_custom_id})`;
    document.getElementById('shoe-home-val').textContent = homeName;
    document.getElementById('shoe-away-val').textContent = awayName;
    state.shoes = data.shoes || [];
    document.getElementById('shoe-count').textContent = `(${state.shoes.length})`;
    const quickSel = document.getElementById('shoe-quick-select');
    if (quickSel) {
      quickSel.innerHTML = '<option value="">-- Quick-pick Shoe from Catalog --</option>' +
        state.shoes.slice(0, 300).map(s => `<option value="${esc(s.shoe_id)}">${esc(s.brand || '')} ${esc(s.name)} (#${esc(s.shoe_id)})</option>`).join('');
    }
    renderShoes(data.catalog_message);
  } catch (err) {
    document.getElementById('shoe-tbody').innerHTML = `<tr><td colspan="5" class="muted">${esc(err.message)}</td></tr>`;
  }
}

function renderShoes(catalogMsg = '') {
  const rows = state.shoes.slice(0, 200);
  if (!rows.length) {
    document.getElementById('shoe-tbody').innerHTML = `<tr><td colspan="5" class="muted">${esc(catalogMsg || 'No shoes found.')}</td></tr>`;
    return;
  }
  document.getElementById('shoe-tbody').innerHTML = rows.map(s => `
    <tr>
      <td class="mono">${esc(s.shoe_id)}</td>
      <td>${esc(s.brand || '')}</td>
      <td>${esc(s.name)}</td>
      <td class="mono muted">${esc(s.custom_uid)}</td>
      <td>
        <button class="btn sm" onclick="equipShoe('home', ${Number(s.shoe_id)}, ${Number(s.custom_uid || 0)})">Home</button>
        <button class="btn sm" onclick="equipShoe('away', ${Number(s.shoe_id)}, ${Number(s.custom_uid || 0)})">Away</button>
        <button class="btn primary sm" onclick="equipShoe('both', ${Number(s.shoe_id)}, ${Number(s.custom_uid || 0)})">Both</button>
      </td>
    </tr>
  `).join('');
}

async function equipShoe(slot, shoeIdArg = null, customIdArg = null) {
  try {
    const rawShoeId = document.getElementById('shoe-id-input').value.trim();
    if (shoeIdArg === null && rawShoeId === '') {
      throw new Error('Enter a Shoe ID');
    }
    const shoe_id = shoeIdArg !== null ? shoeIdArg : Number(rawShoeId);
    const body = { slot, shoe_id };
    const rawCustom = customIdArg !== null ? customIdArg : document.getElementById('shoe-custom-input').value.trim();
    if (rawCustom !== '' && rawCustom !== 0) body.custom_id = Number(rawCustom);
    await api('/api/shoes/set', 'POST', body);
    toast('Equipped shoe ' + shoe_id + ' (' + slot + ')', 'ok');
    loadShoes();
  } catch (err) {
    toast(err.message, 'err');
  }
}

document.getElementById('shoe-search').addEventListener('input', loadShoes);
document.getElementById('btn-shoe-reload').addEventListener('click', loadShoes);
document.getElementById('btn-shoe-copy').addEventListener('click', async () => {
  try {
    const from_index = resolveCopyIndex('shoe-copy-player', 'shoe-copy-index');
    await api('/api/shoes/copy', 'POST', { from_index });
    toast('Copied shoes from #' + from_index, 'ok');
    loadShoes();
  } catch (err) {
    toast(err.message, 'err');
  }
});

async function loadTattoos() {
  try {
    const q = encodeURIComponent(document.getElementById('tattoo-search').value.trim());
    const data = await api('/api/tattoos?search=' + q);
    document.getElementById('tattoo-slot-count').textContent = `${data.count}/${data.max_slots}`;
    const slots = data.slots || [];
    document.getElementById('tattoo-slots-tbody').innerHTML = slots.length ? slots.map(s => `
      <tr>
        <td class="mono">${esc(s.slot)}</td>
        <td class="mono">${esc(s.tattoo_id)}</td>
        <td>${esc(s.zone_label || s.zone_name)} (${esc(s.zone)})</td>
        <td class="mono muted">(${s.x}, ${s.y}) s=${s.scale_x} r=${s.rotation}</td>
        <td><button class="btn danger sm" onclick="removeTattoo(${Number(s.slot)})">Remove</button></td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="muted">No tattoos equipped.</td></tr>';

    state.tattooCatalog = data.catalog || [];
    document.getElementById('tattoo-catalog-count').textContent = `(${state.tattooCatalog.length})`;
    const catRows = state.tattooCatalog.slice(0, 200);
    document.getElementById('tattoo-catalog-tbody').innerHTML = catRows.length ? catRows.map(t => `
      <tr>
        <td class="mono">${esc(t.id)}</td>
        <td><div>${esc(t.display_name || t.name)}</div><div class="slot-key">${esc(t.name)}</div></td>
        <td><button class="btn sm" onclick="selectTattoo(${Number(t.id)})">Select</button></td>
      </tr>
    `).join('') : `<tr><td colspan="3" class="muted">${esc(data.catalog_message || 'No matching tattoos.')}</td></tr>`;
  } catch (err) {
    document.getElementById('tattoo-slots-tbody').innerHTML = `<tr><td colspan="5" class="muted">${esc(err.message)}</td></tr>`;
  }
}

function selectTattoo(id) {
  document.getElementById('tat-id').value = String(id);
}

async function removeTattoo(slot) {
  try {
    await api('/api/tattoos/remove', 'POST', { slot });
    toast('Removed tattoo slot ' + slot, 'ok');
    loadTattoos();
  } catch (err) {
    toast(err.message, 'err');
  }
}

document.getElementById('btn-tattoo-inject').addEventListener('click', async () => {
  try {
    const body = {
      tattoo_id: document.getElementById('tat-id').value.trim(),
      zone: document.getElementById('tat-zone').value,
    };
    const slotVal = document.getElementById('tat-slot').value.trim();
    if (slotVal !== '') body.slot = Number(slotVal);
    for (const [elId, key] of [['tat-x','x'], ['tat-y','y'], ['tat-scale','scale'], ['tat-rotation','rotation']]) {
      const v = document.getElementById(elId).value.trim();
      if (v !== '') body[key] = Number(v);
    }
    const res = await api('/api/tattoos/inject', 'POST', body);
    toast('Injected tattoo #' + res.tattoo_id + ' into slot ' + res.slot, 'ok');
    loadTattoos();
  } catch (err) {
    toast(err.message, 'err');
  }
});

document.getElementById('btn-tattoo-clear').addEventListener('click', async () => {
  try {
    const res = await api('/api/tattoos/clear', 'POST', {});
    toast('Cleared ' + res.cleared + ' tattoo slot(s)', 'ok');
    loadTattoos();
  } catch (err) {
    toast(err.message, 'err');
  }
});

document.getElementById('tattoo-search').addEventListener('input', loadTattoos);
document.getElementById('btn-tattoo-reload').addEventListener('click', loadTattoos);

const TATTOO_STYLE_LABELS = {
  greyscale: 'Greyscale',
  color: 'Full Color',
  blackwork: 'Blackwork',
};

async function loadTattooPresets() {
  try {
    const data = await api('/api/tattoos/presets');
    state.tattooPresets = data.presets || [];
    renderTattooPresets();
  } catch (err) {
    const grid = document.getElementById('tattoo-presets-grid');
    if (grid) grid.innerHTML = `<div class="card muted">${esc(err.message)}</div>`;
  }
}

function renderTattooPresets() {
  const grid = document.getElementById('tattoo-presets-grid');
  if (!grid) return;
  const needle = (document.getElementById('tattoo-preset-search')?.value || '').trim().toLowerCase();
  const filtered = state.tattooPresets.filter(p => {
    if (state.tattooPresetStyle && p.style !== state.tattooPresetStyle) return false;
    if (!needle) return true;
    const hay = `${p.name} ${p.subtitle} ${p.style || ''} ${(p.highlights || []).join(' ')}`.toLowerCase();
    return hay.includes(needle);
  });
  if (!filtered.length) {
    grid.innerHTML = '<div class="card muted">No matching tattoo presets.</div>';
    return;
  }
  grid.innerHTML = filtered.map(p => {
    const scopes = p.scopes || {};
    const styleLabel = TATTOO_STYLE_LABELS[p.style] || p.style || 'Preset';
    return `
    <div class="superstar-card" style="border-top-color: ${esc(p.accent || '#64748b')};">
      <div>
        <div class="between">
          <h3>${esc(p.name)}</h3>
          <span class="badge">${esc(styleLabel)}</span>
        </div>
        <div class="superstar-sub">${esc(p.subtitle)}</div>
        <ul class="superstar-list">
          ${(p.highlights || []).map(h => `<li>${esc(h)}</li>`).join('')}
        </ul>
      </div>
      <div class="row" style="flex-wrap: wrap;">
        <button class="btn primary sm" data-tat-preset-id="${esc(p.id)}" data-tat-scope="upper_body">Upper Body (${esc(scopes.upper_body ?? p.slot_count)})</button>
        <button class="btn sm" data-tat-preset-id="${esc(p.id)}" data-tat-scope="full_body">Full Body (${esc(scopes.full_body ?? 95)})</button>
        <button class="btn sm" data-tat-preset-id="${esc(p.id)}" data-tat-scope="sleeves_only">Sleeves (${esc(scopes.sleeves_only ?? 30)})</button>
        <button class="btn sm" data-tat-preset-id="${esc(p.id)}" data-tat-scope="legs_addon">+ Add Legs (${esc(scopes.legs_addon ?? 30)})</button>
      </div>
    </div>`;
  }).join('');
}

document.getElementById('tattoo-preset-search')?.addEventListener('input', renderTattooPresets);
document.getElementById('tattoo-style-pills')?.addEventListener('click', (ev) => {
  const pill = ev.target.closest('button[data-tat-style]');
  if (!pill) return;
  state.tattooPresetStyle = pill.dataset.tatStyle || '';
  document.querySelectorAll('#tattoo-style-pills button[data-tat-style]').forEach(b => {
    b.classList.toggle('active', b === pill);
  });
  renderTattooPresets();
});

document.getElementById('tattoo-presets-grid')?.addEventListener('click', async (ev) => {
  const btn = ev.target.closest('button[data-tat-preset-id]');
  if (!btn) return;
  const presetId = btn.dataset.tatPresetId;
  const scope = btn.dataset.tatScope || 'upper_body';
  const card = btn.closest('.superstar-card');
  const buttons = card ? Array.from(card.querySelectorAll('button')) : [btn];
  const origText = btn.textContent;
  buttons.forEach(b => { b.disabled = true; });
  btn.textContent = 'Applying...';
  try {
    let clearExisting;
    if (scope === 'full_body') clearExisting = true;
    else if (scope === 'legs_addon') clearExisting = false;
    else clearExisting = Boolean(document.getElementById('tattoo-preset-clear')?.checked);
    const res = await api('/api/tattoos/presets/apply', 'POST', { id: presetId, scope, clear_existing: clearExisting });
    toast(`Applied ${res.name} (${res.scope_label || scope}: ${res.applied_tattoos} tattoos)`, 'ok');
    loadTattoos();
  } catch (err) {
    toast('Preset failed: ' + err.message, 'err');
  } finally {
    buttons.forEach(b => { b.disabled = false; });
    btn.textContent = origText;
  }
});

loadStatus();
setInterval(loadStatus, 5000);

async function loadSuperstars() {
  try {
    const data = await api('/api/superstars');
    state.superstars = data.packs || [];
    renderSuperstars();
  } catch (err) {
    document.getElementById('superstar-grid').innerHTML = `<div class="card muted">${esc(err.message)}</div>`;
  }
}

function renderSuperstars() {
  const needle = (document.getElementById('superstar-search')?.value || '').trim().toLowerCase();
  const packs = state.superstars.filter(p => {
    if (!needle) return true;
    const hay = `${p.name} ${p.subtitle} ${(p.highlights || []).join(' ')}`.toLowerCase();
    return hay.includes(needle);
  });
  const grid = document.getElementById('superstar-grid');
  if (!packs.length) {
    grid.innerHTML = '<div class="card muted">No matching superstar packs.</div>';
    return;
  }
  grid.innerHTML = packs.map(p => `
    <div class="superstar-card" style="border-top-color: ${esc(p.accent || '#f97316')};">
      <div>
        <h3>${esc(p.name)}</h3>
        <div class="superstar-sub">${esc(p.subtitle)}</div>
        <ul class="superstar-list">
          ${(p.highlights || []).map(h => `<li>${esc(h)}</li>`).join('')}
        </ul>
      </div>
      <div class="row">
        <button class="btn primary sm" data-ss-apply="full" data-pack-id="${esc(p.id)}">Apply Full Pack</button>
        <button class="btn secondary sm" data-ss-apply="anim" data-pack-id="${esc(p.id)}">Animations Only</button>
      </div>
    </div>
  `).join('');
}

document.getElementById('superstar-search')?.addEventListener('input', renderSuperstars);
document.getElementById('superstar-grid')?.addEventListener('click', async (ev) => {
  const btn = ev.target.closest('button[data-ss-apply]');
  if (!btn) return;
  const packId = btn.dataset.packId;
  const mode = btn.dataset.ssApply;
  const card = btn.closest('.superstar-card');
  const buttons = card ? Array.from(card.querySelectorAll('button')) : [btn];
  const origText = btn.textContent;
  buttons.forEach(b => { b.disabled = true; });
  btn.textContent = 'Applying...';
  try {
    const includeTattoos = Boolean(document.getElementById('superstar-include-tattoos')?.checked);
    const body = mode === 'anim'
      ? { id: packId, include_animations: true, include_accessories: false, include_shoes: false, include_tattoos: false }
      : { id: packId, include_animations: true, include_accessories: true, include_shoes: true, include_tattoos: includeTattoos };
    const res = await api('/api/superstars/apply', 'POST', body);
    const parts = [`${res.applied_animations} anims`];
    if (res.applied_accessories) parts.push(`${res.applied_accessories} gear`);
    if (res.applied_shoes) parts.push(`${res.shoe_name}`);
    if (res.applied_tattoos) parts.push(`${res.applied_tattoos} tattoos`);
    toast(`Applied ${res.name} (${parts.join(', ')})`, 'ok');
    if (state.animations.length) loadAnimations();
    if (state.accessories.length) loadAccessories();
    if (state.shoes.length) loadShoes();
    if (state.tattooCatalog.length || body.include_tattoos) loadTattoos();
  } catch (err) {
    toast('Apply failed: ' + err.message, 'err');
  } finally {
    buttons.forEach(b => { b.disabled = false; });
    btn.textContent = origText;
  }
});
</script>
</body>
</html>
"""
