#!/usr/bin/env python3
"""CLI for NBA 2K17 offline customization mod."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Sequence

from mod_cli.build_dll import build_dinput8_dll
from mod_cli.catalog import (
    TATTOO_ZONES,
    get_accessory_slot,
    list_accessory_slots,
    list_animation_slots,
    list_presets,
    list_shoes,
    list_tattoos,
    load_preset,
    resolve_shoe_id,
    resolve_tattoo_id,
    resolve_tattoo_zone,
    save_preset,
    validate_accessory_slot_value,
    validate_animation_slot_value,
    validate_preset_name,
)
from mod_cli.ipc_client import IPCClient
from mod_cli.save_backup import backup_saves, restore_saves
from mod_cli.tattoo_presets import (
    apply_tattoo_preset,
    list_tattoo_presets,
    resolve_tattoo_preset_scope,
)
from mod_cli.web_ui import run_web_ui
from mod_cli.wine_reg import install_dinput8_override, restore_user_reg

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_GAME_DIR = REPO_ROOT / "NBA 2K17"
DEFAULT_IPC_DIR = DEFAULT_GAME_DIR / "mod_ipc"
DEFAULT_SRC_DIR = REPO_ROOT / "mod_src"
DEFAULT_USER_REG = Path(
    "/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle/user.reg"
)
DEFAULT_REMOTE_SAVES = Path(
    "/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle/drive_c/users/Public/Documents/Steam/CODEX/385760/remote"
)
DEFAULT_BACKUP_ROOT = REPO_ROOT / "save_backups"


def _cmd_setup(args: argparse.Namespace) -> int:
    game_dir = Path(args.game_dir)
    out_dll = game_dir / "dinput8.dll"
    build_dinput8_dll(Path(args.src_dir), out_dll)
    reg_path = Path(args.user_reg)
    backup_path = reg_path.with_name(f"{reg_path.name}.nba2k17mod.bak")
    status = install_dinput8_override(reg_path, backup_path)
    print(f"Built {out_dll} and updated {reg_path} ({status}).")
    return 0


def _cmd_build_dll(args: argparse.Namespace) -> int:
    out_dll = build_dinput8_dll(Path(args.src_dir), Path(args.game_dir) / "dinput8.dll")
    print(f"Built {out_dll} ({out_dll.stat().st_size} bytes)")
    return 0


def _cmd_uninstall(args: argparse.Namespace) -> int:
    game_dir = Path(args.game_dir)
    dll_path = game_dir / "dinput8.dll"
    if dll_path.exists():
        dll_path.unlink()
        print(f"Removed {dll_path}.")
    reg_path = Path(args.user_reg)
    backup_path = reg_path.with_name(f"{reg_path.name}.nba2k17mod.bak")
    if backup_path.exists():
        status = restore_user_reg(reg_path, backup_path)
        print(f"Restored {reg_path} ({status}).")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    client = IPCClient(Path(args.ipc_dir))
    status = client.read_status()
    if status is None:
        print("Mod status: inactive (status.json not found).")
        return 1
    active = bool(status.get("active", False))
    state = status.get("state", "unknown")
    myplayer_loaded = bool(status.get("myplayer_loaded", False))
    player_count = int(status.get("player_count", 0))
    print(
        f"Mod status: {'active' if active else 'inactive'} "
        f"(state={state}, myplayer_loaded={myplayer_loaded}, player_count={player_count})"
    )
    print(json.dumps(status, indent=2))
    return 0


def _cmd_backup_saves(args: argparse.Namespace) -> int:
    dest = backup_saves(Path(args.remote_dir), Path(args.backup_root))
    print(f"Backed up saves to {dest}")
    return 0


def _cmd_restore_saves(args: argparse.Namespace) -> int:
    restored = restore_saves(Path(args.backup_dir), Path(args.remote_dir))
    print(f"Restored {len(restored)} file(s) to {args.remote_dir}")
    return 0


def _cmd_roster(args: argparse.Namespace) -> int:
    ipc_dir = Path(args.ipc_dir)
    client = IPCClient(ipc_dir)
    resp = client.send_command("roster")
    if not resp.get("ok"):
        print(f"Roster command failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    dump_path = ipc_dir / "roster_dump.json"
    if not dump_path.exists():
        print(f"Expected roster dump at {dump_path}, but file was not found.", file=sys.stderr)
        return 1

    data = json.loads(dump_path.read_text(encoding="utf-8"))
    players = data.get("players", [])
    needle = (args.search or "").strip().lower()
    matched = 0
    for player in players:
        first = str(player.get("first_name", "")).strip()
        last = str(player.get("last_name", "")).strip()
        full_name = f"{first} {last}".strip() or f"Player #{player.get('index', '?')}"
        if needle and needle not in full_name.lower():
            continue
        print(f"[{player.get('index')}] {full_name} ({player.get('ptr', '')})")
        matched += 1

    print(f"Total matched: {matched}")
    return 0


def _cmd_catalog_refresh(args: argparse.Namespace) -> int:
    client = IPCClient(Path(args.ipc_dir))
    commands = (
        ("catalog_refresh", "Animation catalog"),
        ("shoe_catalog_refresh", "Shoe catalog"),
        ("tattoo_catalog_refresh", "Tattoo catalog"),
    )
    failures: list[str] = []
    for cmd, label in commands:
        resp = client.send_command(cmd)
        if not resp.get("ok"):
            err = resp.get("error", "unknown_error")
            print(f"{label} refresh failed ({cmd}): {err}", file=sys.stderr)
            failures.append(cmd)
        else:
            print(f"{label} refresh succeeded ({cmd}).")
    if failures:
        return 1
    print("Catalog refresh succeeded.")
    return 0


def _resolve_player_index(client: IPCClient, ipc_dir: Path, name_or_index: str) -> int:
    token = name_or_index.strip()
    if not token:
        raise ValueError("Player name or index cannot be empty.")
    try:
        idx = int(token, 10)
    except ValueError:
        idx = None
    if idx is not None:
        if idx < 0:
            raise ValueError(f"Player index must be non-negative, got {idx}.")
        return idx

    resp = client.send_command("roster")
    if not resp.get("ok"):
        raise RuntimeError(f"Roster command failed: {resp.get('error', 'unknown_error')}")

    dump_path = ipc_dir / "roster_dump.json"
    if not dump_path.exists():
        raise FileNotFoundError(f"Expected roster dump at {dump_path}, but file was not found.")

    data = json.loads(dump_path.read_text(encoding="utf-8"))
    players = data.get("players", [])
    needle = token.lower()

    exact_matches: list[tuple[int, str]] = []
    partial_matches: list[tuple[int, str]] = []
    for player in players:
        first = str(player.get("first_name", "")).strip()
        last = str(player.get("last_name", "")).strip()
        full_name = f"{first} {last}".strip()
        if not full_name:
            continue
        lowered = full_name.lower()
        index = int(player["index"])
        if lowered == needle:
            exact_matches.append((index, full_name))
        elif needle in lowered:
            partial_matches.append((index, full_name))

    if len(exact_matches) == 1:
        return exact_matches[0][0]
    if len(exact_matches) > 1:
        names = ", ".join(f"[{idx}] {name}" for idx, name in exact_matches)
        raise ValueError(f"Ambiguous player {name_or_index!r}; exact matches: {names}")
    if len(partial_matches) == 1:
        return partial_matches[0][0]
    if len(partial_matches) > 1:
        names = ", ".join(f"[{idx}] {name}" for idx, name in partial_matches[:10])
        raise ValueError(f"Ambiguous player {name_or_index!r}; matches: {names}")
    raise ValueError(f"No player matching {name_or_index!r} found in roster.")


def _cmd_animations_list(args: argparse.Namespace) -> int:
    try:
        slots = list_animation_slots(args.category)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for slot in slots:
        print(f"{slot['name']} ({slot['category']}): max={slot['max']}")
    print(f"Total slots: {len(slots)}")
    return 0


def _cmd_animations_get(args: argparse.Namespace) -> int:
    payload: dict[str, object] = {}
    if args.category:
        try:
            list_animation_slots(args.category)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        payload["category"] = args.category.strip().lower()

    client = IPCClient(Path(args.ipc_dir))
    resp = client.send_command("anim_get", payload)
    if not resp.get("ok"):
        print(f"Animation get failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    slots = resp.get("slots", [])
    for entry in slots:
        print(
            f"{entry.get('name')} ({entry.get('category')}): "
            f"{entry.get('value')} (max={entry.get('max')})"
        )
    print(f"Total slots: {len(slots)}")
    return 0


def _cmd_animations_set(args: argparse.Namespace) -> int:
    try:
        slot_name, int_val = validate_animation_slot_value(args.slot, args.value)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    client = IPCClient(Path(args.ipc_dir))
    resp = client.send_command("anim_set", {"slot": slot_name, "value": int_val})
    if not resp.get("ok"):
        print(f"Animation set failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    print(f"Set {slot_name} = {int_val}")
    return 0


def _cmd_animations_copy(args: argparse.Namespace) -> int:
    payload: dict[str, object] = {}
    if args.category:
        try:
            list_animation_slots(args.category)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        payload["category"] = args.category.strip().lower()

    ipc_dir = Path(args.ipc_dir)
    client = IPCClient(ipc_dir)
    try:
        from_index = _resolve_player_index(client, ipc_dir, args.from_player)
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    payload["from_index"] = from_index
    resp = client.send_command("anim_copy", payload)
    if not resp.get("ok"):
        print(f"Animation copy failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    print(f"Copied {resp.get('copied', 0)} animation slot(s) from player #{from_index}.")
    return 0


def _cmd_preset_save(args: argparse.Namespace) -> int:
    try:
        stem = validate_preset_name(args.name)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    ipc_dir = Path(args.ipc_dir)
    client = IPCClient(ipc_dir)
    resp = client.send_command("anim_get")
    if not resp.get("ok"):
        print(f"Preset save failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    animations: dict[str, int] = {}
    for entry in resp.get("slots", []):
        if "name" in entry and "value" in entry:
            animations[str(entry["name"])] = int(entry["value"])

    preset_data = {
        "name": stem,
        "animations": animations,
    }
    saved_path = save_preset(stem, preset_data, presets_dir=ipc_dir / "presets")
    print(f"Saved preset '{stem}' ({len(animations)} slot(s)) to {saved_path}")
    return 0


def _cmd_preset_apply(args: argparse.Namespace) -> int:
    ipc_dir = Path(args.ipc_dir)
    presets_dir = ipc_dir / "presets"
    try:
        data = load_preset(args.name, presets_dir=presets_dir)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"Preset load failed: {exc}", file=sys.stderr)
        return 1

    if "animations" in data:
        raw_anims = data["animations"]
    else:
        raw_anims = {k: v for k, v in data.items() if k != "name"}

    if not isinstance(raw_anims, dict) or not raw_anims:
        print(f"Preset '{args.name}' contains no animation slots.", file=sys.stderr)
        return 1

    validated: list[tuple[str, int]] = []
    try:
        for slot_name, val in raw_anims.items():
            validated.append(validate_animation_slot_value(str(slot_name), val))
    except ValueError as exc:
        print(f"Invalid preset '{args.name}': {exc}", file=sys.stderr)
        return 1

    client = IPCClient(ipc_dir)
    for slot_name, int_val in validated:
        resp = client.send_command("anim_set", {"slot": slot_name, "value": int_val})
        if not resp.get("ok"):
            print(
                f"Failed setting {slot_name}={int_val}: {resp.get('error', 'unknown_error')}",
                file=sys.stderr,
            )
            return 1

    print(f"Applied preset '{args.name}' ({len(validated)} slot(s)).")
    return 0


def _cmd_preset_list(args: argparse.Namespace) -> int:
    presets_dir = Path(args.ipc_dir) / "presets"
    names = list_presets(presets_dir=presets_dir)
    if not names:
        print("No presets saved.")
        return 0
    for name in names:
        print(name)
    return 0


def _toggle_unlock_flag(
    ipc_dir: Path,
    config_key: str,
    ipc_cmd: str,
    label: str,
    state: str,
) -> int:
    normalized = state.strip().lower()
    if normalized not in {"on", "off"}:
        print(f"Invalid unlock state {state!r}; expected 'on' or 'off'.", file=sys.stderr)
        return 1
    enable = normalized == "on"

    client = IPCClient(ipc_dir)
    cfg = client.load_config()
    cfg[config_key] = enable
    client.save_config(cfg)

    status = client.read_status()
    if isinstance(status, dict) and bool(status.get("active", False)):
        try:
            resp = client.send_command(ipc_cmd, {"enable": enable})
        except TimeoutError:
            print(
                f"{label} unlock set to {normalized} in config.json "
                "(live game did not respond; will apply on next launch)."
            )
            return 0
        if not resp.get("ok"):
            print(
                f"{label} unlock failed: {resp.get('error', 'unknown_error')}",
                file=sys.stderr,
            )
            return 1
        print(f"{label} unlock set to {normalized} (config.json updated and live patch applied).")
        return 0

    print(f"{label} unlock set to {normalized} in config.json (offline).")
    return 0


def _cmd_accessories_list(args: argparse.Namespace) -> int:
    try:
        slots = list_accessory_slots(args.category)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for slot in slots:
        print(f"{slot['name']} ({slot['category']}): max={slot['max']}")
    print(f"Total slots: {len(slots)}")
    return 0


def _cmd_accessories_get(args: argparse.Namespace) -> int:
    payload: dict[str, object] = {}
    if args.slot:
        try:
            slot_def = get_accessory_slot(args.slot)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        payload["slot"] = slot_def["name"]

    client = IPCClient(Path(args.ipc_dir))
    resp = client.send_command("acc_get", payload)
    if not resp.get("ok"):
        print(f"Accessory get failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    count = 0
    for key, category in (("accessories", "accessory"), ("colors", "color")):
        entries = resp.get(key)
        if not isinstance(entries, dict):
            continue
        for name, val in entries.items():
            try:
                max_val = get_accessory_slot(str(name))["max"]
                print(f"{name} ({category}): {val} (max={max_val})")
            except ValueError:
                print(f"{name} ({category}): {val}")
            count += 1
    print(f"Total slots: {count}")
    return 0


def _cmd_accessories_set(args: argparse.Namespace) -> int:
    try:
        slot_name, int_val = validate_accessory_slot_value(args.slot, args.value)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    client = IPCClient(Path(args.ipc_dir))
    resp = client.send_command("acc_set", {"slot": slot_name, "value": int_val})
    if not resp.get("ok"):
        print(f"Accessory set failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    print(f"Set {slot_name} = {int_val}")
    return 0


def _cmd_accessories_copy(args: argparse.Namespace) -> int:
    ipc_dir = Path(args.ipc_dir)
    client = IPCClient(ipc_dir)
    try:
        from_index = _resolve_player_index(client, ipc_dir, args.from_player)
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    resp = client.send_command("acc_copy", {"from_index": from_index})
    if not resp.get("ok"):
        print(f"Accessory copy failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    print(f"Copied {resp.get('copied', 0)} accessory slot(s) from player #{from_index}.")
    return 0


def _cmd_accessories_unlock(args: argparse.Namespace) -> int:
    return _toggle_unlock_flag(
        ipc_dir=Path(args.ipc_dir),
        config_key="bypass_accessory_restrictions",
        ipc_cmd="acc_unlock",
        label="Accessory",
        state=args.state,
    )


def _cmd_shoes_list(args: argparse.Namespace) -> int:
    cache_path = Path(args.ipc_dir) / "catalog_cache.json"
    try:
        shoes = list_shoes(cache_path, search=args.search)
    except (ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for shoe in shoes:
        brand = shoe.get("brand", "")
        label = f"{brand} {shoe['name']}".strip() if brand else shoe["name"]
        print(f"[{shoe['shoe_id']}] {label} (custom_uid={shoe['custom_uid']})")
    print(f"Total shoes: {len(shoes)}")
    return 0


def _cmd_shoes_get(args: argparse.Namespace) -> int:
    client = IPCClient(Path(args.ipc_dir))
    resp = client.send_command("shoe_get")
    if not resp.get("ok"):
        print(f"Shoe get failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    print(
        f"home: shoe_id={resp.get('home_shoe_id')} "
        f"(custom_id={resp.get('home_shoe_custom_id', 0)})"
    )
    print(
        f"away: shoe_id={resp.get('away_shoe_id')} "
        f"(custom_id={resp.get('away_shoe_custom_id', 0)})"
    )
    return 0


def _cmd_shoes_set(args: argparse.Namespace) -> int:
    ipc_dir = Path(args.ipc_dir)
    cache_path = ipc_dir / "catalog_cache.json"
    try:
        shoe_id = resolve_shoe_id(args.shoe, cache_path)
    except (ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    custom_id: int | None = None
    if args.custom_id is not None:
        try:
            custom_id = int(str(args.custom_id).strip(), 0)
        except ValueError:
            print(f"Invalid --custom-id {args.custom_id!r}: expected integer", file=sys.stderr)
            return 1
        if custom_id < 0 or custom_id > 0xFFFFFFFF:
            print(
                f"custom_id {custom_id} out of range (valid: 0..{0xFFFFFFFF})",
                file=sys.stderr,
            )
            return 1

    sides = ["home", "away"] if args.slot == "both" else [args.slot]
    client = IPCClient(ipc_dir)
    for side in sides:
        payload: dict[str, object] = {"side": side, "shoe_id": shoe_id}
        if custom_id is not None:
            payload["custom_id"] = custom_id
        resp = client.send_command("shoe_set", payload)
        if not resp.get("ok"):
            print(
                f"Shoe set ({side}) failed: {resp.get('error', 'unknown_error')}",
                file=sys.stderr,
            )
            return 1

    suffix = f" (custom_id={custom_id})" if custom_id is not None else ""
    print(f"Set {args.slot} shoe_id = {shoe_id}{suffix}")
    return 0


def _cmd_shoes_copy(args: argparse.Namespace) -> int:
    ipc_dir = Path(args.ipc_dir)
    client = IPCClient(ipc_dir)
    try:
        from_index = _resolve_player_index(client, ipc_dir, args.from_player)
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    resp = client.send_command("shoe_copy", {"from_index": from_index})
    if not resp.get("ok"):
        print(f"Shoe copy failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    print(f"Copied shoes from player #{from_index}.")
    return 0


def _cmd_shoes_unlock(args: argparse.Namespace) -> int:
    return _toggle_unlock_flag(
        ipc_dir=Path(args.ipc_dir),
        config_key="bypass_shoe_restrictions",
        ipc_cmd="shoe_unlock",
        label="Shoe",
        state=args.state,
    )


DEFAULT_TATTOO_SLOT_COUNT = 100


def _cmd_tattoos_unlock(args: argparse.Namespace) -> int:
    return _toggle_unlock_flag(
        ipc_dir=Path(args.ipc_dir),
        config_key="unlock_tattoos_menu",
        ipc_cmd="tattoo_unlock",
        label="Tattoos",
        state=args.state,
    )


def _cmd_tattoos_list(args: argparse.Namespace) -> int:
    ipc_dir = Path(args.ipc_dir)
    cache_path = ipc_dir / "catalog_cache.json"
    exe_bak_path = DEFAULT_GAME_DIR / "NBA2K17.exe.bak"
    try:
        tattoos = list_tattoos(
            search=args.search,
            cache_path=cache_path,
            exe_bak_path=exe_bak_path,
        )
    except (ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for entry in tattoos:
        name = entry["name"]
        path = entry.get("path", "")
        if path and path != name:
            print(f"[{entry['id']}] {name} ({path})")
        else:
            print(f"[{entry['id']}] {name}")
    print(f"Total tattoos: {len(tattoos)}")
    return 0


def _cmd_tattoos_slots(args: argparse.Namespace) -> int:
    client = IPCClient(Path(args.ipc_dir))
    resp = client.send_command("tattoo_slots")
    if not resp.get("ok"):
        print(f"Tattoo slots failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    slots = resp.get("slots", [])
    for entry in slots:
        zone_id = int(entry.get("zone", -1))
        zone_name = TATTOO_ZONES.get(zone_id, f"zone_{zone_id}")
        iff = entry.get("iff", "")
        iff_part = f" iff={iff}" if iff else ""
        print(
            f"slot {entry.get('slot')}: id={entry.get('tattoo_id')} zone={zone_name}({zone_id}) "
            f"pos=({entry.get('x')}, {entry.get('y')}) "
            f"scale=({entry.get('scale_x')}, {entry.get('scale_y')}) "
            f"rot={entry.get('rotation')}{iff_part}"
        )
    count = int(resp.get("count", len(slots)))
    max_slots = int(resp.get("max_slots", DEFAULT_TATTOO_SLOT_COUNT))
    print(f"Occupied slots: {count}/{max_slots}")
    return 0


def _cmd_tattoos_inject(args: argparse.Namespace) -> int:
    ipc_dir = Path(args.ipc_dir)
    cache_path = ipc_dir / "catalog_cache.json"
    exe_bak_path = DEFAULT_GAME_DIR / "NBA2K17.exe.bak"

    try:
        zone = resolve_tattoo_zone(args.zone)
        tattoo_id = resolve_tattoo_id(
            args.tattoo_id,
            cache_path=cache_path,
            exe_bak_path=exe_bak_path,
        )
    except (ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    payload: dict[str, object] = {"zone": zone, "tattoo_id": tattoo_id}

    if args.slot is not None:
        if args.slot < 0 or args.slot >= DEFAULT_TATTOO_SLOT_COUNT:
            print(
                f"Tattoo slot {args.slot} out of range (valid: 0..{DEFAULT_TATTOO_SLOT_COUNT - 1})",
                file=sys.stderr,
            )
            return 1
        payload["slot"] = args.slot

    for field_name in ("x", "y", "scale", "rotation"):
        val = getattr(args, field_name)
        if val is not None:
            if not math.isfinite(val):
                print(f"Invalid --{field_name} {val!r}: expected finite float", file=sys.stderr)
                return 1
            payload[field_name] = float(val)

    client = IPCClient(ipc_dir)
    resp = client.send_command("tattoo_inject", payload)
    if not resp.get("ok"):
        print(f"Tattoo inject failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    zone_name = TATTOO_ZONES.get(zone, str(zone))
    print(
        f"Injected tattoo id={resp.get('tattoo_id', tattoo_id)} "
        f"into zone={zone_name}({zone}) slot={resp.get('slot')} "
        f"(occupied={resp.get('count')})."
    )
    return 0


def _cmd_tattoos_remove(args: argparse.Namespace) -> int:
    try:
        slot_idx = int(str(args.slot).strip(), 0)
    except ValueError:
        print(f"Invalid slot {args.slot!r}: expected integer", file=sys.stderr)
        return 1
    if slot_idx < 0 or slot_idx >= DEFAULT_TATTOO_SLOT_COUNT:
        print(
            f"Tattoo slot {slot_idx} out of range (valid: 0..{DEFAULT_TATTOO_SLOT_COUNT - 1})",
            file=sys.stderr,
        )
        return 1

    client = IPCClient(Path(args.ipc_dir))
    resp = client.send_command("tattoo_remove", {"slot": slot_idx})
    if not resp.get("ok"):
        print(f"Tattoo remove failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    print(
        f"Removed tattoo slot {resp.get('removed_slot', slot_idx)} "
        f"(remaining={resp.get('count', 0)})."
    )
    return 0


def _cmd_tattoos_clear(args: argparse.Namespace) -> int:
    client = IPCClient(Path(args.ipc_dir))
    resp = client.send_command("tattoo_clear")
    if not resp.get("ok"):
        print(f"Tattoo clear failed: {resp.get('error', 'unknown_error')}", file=sys.stderr)
        return 1

    print(f"Cleared {resp.get('cleared', 0)} tattoo slot(s).")
    return 0


def _cmd_tattoos_preset_list(args: argparse.Namespace) -> int:
    try:
        resolved_scope = resolve_tattoo_preset_scope(args.scope)
        presets = list_tattoo_presets(scope=resolved_scope)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for preset in presets:
        scope_summary = ", ".join(f"{k}={v}" for k, v in preset["scopes"].items())
        print(
            f"[{preset['id']}] {preset['name']} — {preset['subtitle']} "
            f"({preset['slot_count']} slots | scopes: {scope_summary})"
        )
    print(f"Total tattoo presets: {len(presets)} (scope={resolved_scope})")
    return 0


def _cmd_tattoos_preset_apply(args: argparse.Namespace) -> int:
    if args.keep_existing:
        clear_existing: bool | None = False
    elif args.replace_existing:
        clear_existing = True
    else:
        clear_existing = None

    client = IPCClient(Path(args.ipc_dir))
    try:
        res = apply_tattoo_preset(
            client,
            args.preset_id,
            clear_existing=clear_existing,
            scope=args.scope,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if not res.get("ok"):
        err = res.get("error", "unknown_error")
        stage = res.get("stage", "tattoo_inject")
        applied = int(res.get("applied_tattoos", 0))
        print(
            f"Tattoo preset apply failed during {stage} (applied={applied}): {err}",
            file=sys.stderr,
        )
        return 1

    print(
        f"Applied tattoo preset '{res['id']}' [{res['scope']}] ({res['applied_tattoos']} tattoo(s), "
        f"cleared={res['cleared']})."
    )
    return 0


def _cmd_menus_unlock(args: argparse.Namespace) -> int:
    return _toggle_unlock_flag(
        ipc_dir=Path(args.ipc_dir),
        config_key="unlock_career_menus",
        ipc_cmd="menus_unlock",
        label="Menus",
        state=args.state,
    )


def _cmd_animations_unlock(args: argparse.Namespace) -> int:
    return _toggle_unlock_flag(
        ipc_dir=Path(args.ipc_dir),
        config_key="unlock_animations",
        ipc_cmd="anim_unlock",
        label="Animations",
        state=args.state,
    )


def _cmd_animations_park_in_nba(args: argparse.Namespace) -> int:
    return _toggle_unlock_flag(
        ipc_dir=Path(args.ipc_dir),
        config_key="enable_park_anims_in_nba",
        ipc_cmd="park_anims_in_nba",
        label="Park animations in NBA",
        state=args.state,
    )


def _cmd_ui(args: argparse.Namespace) -> int:
    run_web_ui(
        host=args.host,
        port=args.port,
        ipc_dir=Path(args.ipc_dir),
        open_browser=not args.no_browser,
        remote_dir=DEFAULT_REMOTE_SAVES,
        backup_root=DEFAULT_BACKUP_ROOT,
        exe_bak_path=DEFAULT_GAME_DIR / "NBA2K17.exe.bak",
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nba2k17_mod.py", description="NBA 2K17 Offline Mod CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser("setup", help="Build dinput8.dll and configure Wine DLL override")
    p_setup.add_argument("--game-dir", default=str(DEFAULT_GAME_DIR))
    p_setup.add_argument("--src-dir", default=str(DEFAULT_SRC_DIR))
    p_setup.add_argument("--user-reg", default=str(DEFAULT_USER_REG))
    p_setup.set_defaults(func=_cmd_setup)

    p_build = sub.add_parser("build-dll", help="Compile dinput8.dll without modifying Wine registry")
    p_build.add_argument("--game-dir", default=str(DEFAULT_GAME_DIR))
    p_build.add_argument("--src-dir", default=str(DEFAULT_SRC_DIR))
    p_build.set_defaults(func=_cmd_build_dll)

    p_uninstall = sub.add_parser("uninstall", help="Remove dinput8.dll and restore user.reg")
    p_uninstall.add_argument("--game-dir", default=str(DEFAULT_GAME_DIR))
    p_uninstall.add_argument("--user-reg", default=str(DEFAULT_USER_REG))
    p_uninstall.set_defaults(func=_cmd_uninstall)

    p_status = sub.add_parser("status", help="Read mod status.json")
    p_status.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_status.set_defaults(func=_cmd_status)

    p_backup = sub.add_parser("backup-saves", help="Back up OfflineStorage saves")
    p_backup.add_argument("--remote-dir", default=str(DEFAULT_REMOTE_SAVES))
    p_backup.add_argument("--backup-root", default=str(DEFAULT_BACKUP_ROOT))
    p_backup.set_defaults(func=_cmd_backup_saves)

    p_restore = sub.add_parser("restore-saves", help="Restore OfflineStorage saves from backup")
    p_restore.add_argument("backup_dir", help="Path to backup directory")
    p_restore.add_argument("--remote-dir", default=str(DEFAULT_REMOTE_SAVES))
    p_restore.set_defaults(func=_cmd_restore_saves)

    p_roster = sub.add_parser("roster", help="Dump and search live roster")
    p_roster.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_roster.add_argument("--search", default="", help="Filter players by name")
    p_roster.set_defaults(func=_cmd_roster)

    p_catalog = sub.add_parser("catalog", help="Manage item catalog")
    cat_sub = p_catalog.add_subparsers(dest="catalog_cmd", required=True)
    p_cat_refresh = cat_sub.add_parser("refresh", help="Refresh catalog cache from live game")
    p_cat_refresh.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_cat_refresh.set_defaults(func=_cmd_catalog_refresh)

    p_anim = sub.add_parser("animations", help="Inspect and edit MyPLAYER animations")
    anim_sub = p_anim.add_subparsers(dest="animations_cmd", required=True)

    p_anim_list = anim_sub.add_parser("list", help="List animation slots and max bounds")
    p_anim_list.add_argument("--category", default=None, help="Filter slots by category")
    p_anim_list.set_defaults(func=_cmd_animations_list)

    p_anim_get = anim_sub.add_parser("get", help="Read current MyPLAYER animation slots")
    p_anim_get.add_argument("--category", default=None, help="Filter slots by category")
    p_anim_get.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_anim_get.set_defaults(func=_cmd_animations_get)

    p_anim_set = anim_sub.add_parser("set", help="Set an animation slot value on MyPLAYER")
    p_anim_set.add_argument("slot", help="Animation slot name")
    p_anim_set.add_argument("value", help="Integer animation ID within [0, max]")
    p_anim_set.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_anim_set.set_defaults(func=_cmd_animations_set)

    p_anim_copy = anim_sub.add_parser("copy", help="Copy animations from another roster player")
    p_anim_copy.add_argument("--from", dest="from_player", required=True, help="Player name or index")
    p_anim_copy.add_argument("--category", default=None, help="Filter copied slots by category")
    p_anim_copy.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_anim_copy.set_defaults(func=_cmd_animations_copy)

    p_anim_unlock = anim_sub.add_parser("unlock", help="Enable or disable animation ownership unlock")
    p_anim_unlock.add_argument("state", choices=["on", "off"], help="Toggle animations unlock (on|off)")
    p_anim_unlock.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_anim_unlock.set_defaults(func=_cmd_animations_unlock)

    p_anim_park_nba = anim_sub.add_parser(
        "park-in-nba",
        help="Enable or disable MyCourt/Park animations in NBA matches (experimental)",
    )
    p_anim_park_nba.add_argument("state", choices=["on", "off"], help="Toggle Park animations in NBA (on|off)")
    p_anim_park_nba.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_anim_park_nba.set_defaults(func=_cmd_animations_park_in_nba)

    p_preset = sub.add_parser("preset", help="Save, apply, and list animation presets")
    preset_sub = p_preset.add_subparsers(dest="preset_cmd", required=True)

    p_preset_save = preset_sub.add_parser("save", help="Save current MyPLAYER animations as preset")
    p_preset_save.add_argument("name", help="Preset name")
    p_preset_save.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_preset_save.set_defaults(func=_cmd_preset_save)

    p_preset_apply = preset_sub.add_parser("apply", help="Apply a saved animation preset")
    p_preset_apply.add_argument("name", help="Preset name")
    p_preset_apply.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_preset_apply.set_defaults(func=_cmd_preset_apply)

    p_preset_list = preset_sub.add_parser("list", help="List saved animation presets")
    p_preset_list.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_preset_list.set_defaults(func=_cmd_preset_list)

    p_acc = sub.add_parser("accessories", help="Inspect and edit MyPLAYER accessories and colors")
    acc_sub = p_acc.add_subparsers(dest="accessories_cmd", required=True)

    p_acc_list = acc_sub.add_parser("list", help="List accessory and color slots with max bounds")
    p_acc_list.add_argument("--category", default=None, help="Filter slots by category (accessory|color)")
    p_acc_list.set_defaults(func=_cmd_accessories_list)

    p_acc_get = acc_sub.add_parser("get", help="Read current MyPLAYER accessory and color slots")
    p_acc_get.add_argument("--slot", default=None, help="Read a single accessory or color slot")
    p_acc_get.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_acc_get.set_defaults(func=_cmd_accessories_get)

    p_acc_set = acc_sub.add_parser("set", help="Set an accessory or color slot value on MyPLAYER")
    p_acc_set.add_argument("slot", help="Accessory or color slot name")
    p_acc_set.add_argument("value", help="Integer value within [0, max]")
    p_acc_set.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_acc_set.set_defaults(func=_cmd_accessories_set)

    p_acc_copy = acc_sub.add_parser("copy", help="Copy accessories and colors from another roster player")
    p_acc_copy.add_argument("--from", dest="from_player", required=True, help="Player name or index")
    p_acc_copy.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_acc_copy.set_defaults(func=_cmd_accessories_copy)

    p_acc_unlock = acc_sub.add_parser("unlock", help="Enable or disable accessory restriction bypass")
    p_acc_unlock.add_argument("state", choices=["on", "off"], help="Toggle accessory unlock (on|off)")
    p_acc_unlock.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_acc_unlock.set_defaults(func=_cmd_accessories_unlock)

    p_shoes = sub.add_parser("shoes", help="Inspect and edit MyPLAYER shoes")
    shoes_sub = p_shoes.add_subparsers(dest="shoes_cmd", required=True)

    p_shoes_list = shoes_sub.add_parser("list", help="List shoes from catalog cache")
    p_shoes_list.add_argument("--search", default="", help="Filter shoes by search query")
    p_shoes_list.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_shoes_list.set_defaults(func=_cmd_shoes_list)

    p_shoes_get = shoes_sub.add_parser("get", help="Read current MyPLAYER home/away shoes")
    p_shoes_get.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_shoes_get.set_defaults(func=_cmd_shoes_get)

    p_shoes_set = shoes_sub.add_parser("set", help="Set MyPLAYER home/away shoe")
    p_shoes_set.add_argument(
        "--slot",
        required=True,
        choices=["home", "away", "both"],
        help="Target shoe slot (home|away|both)",
    )
    p_shoes_set.add_argument("shoe", help="Shoe ID or name from catalog cache")
    p_shoes_set.add_argument("--custom-id", dest="custom_id", default=None, help="Optional custom shoe UID")
    p_shoes_set.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_shoes_set.set_defaults(func=_cmd_shoes_set)

    p_shoes_copy = shoes_sub.add_parser("copy", help="Copy shoes from another roster player")
    p_shoes_copy.add_argument("--from", dest="from_player", required=True, help="Player name or index")
    p_shoes_copy.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_shoes_copy.set_defaults(func=_cmd_shoes_copy)

    p_shoes_unlock = shoes_sub.add_parser("unlock", help="Enable or disable shoe restriction bypass")
    p_shoes_unlock.add_argument("state", choices=["on", "off"], help="Toggle shoe unlock (on|off)")
    p_shoes_unlock.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_shoes_unlock.set_defaults(func=_cmd_shoes_unlock)

    p_tattoos = sub.add_parser("tattoos", help="Inspect, unlock, and edit MyPLAYER tattoos")
    tattoos_sub = p_tattoos.add_subparsers(dest="tattoos_cmd", required=True)

    p_tat_unlock = tattoos_sub.add_parser("unlock", help="Enable or disable offline tattoos menu unlock")
    p_tat_unlock.add_argument("state", choices=["on", "off"], help="Toggle tattoos unlock (on|off)")
    p_tat_unlock.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_tat_unlock.set_defaults(func=_cmd_tattoos_unlock)

    p_tat_list = tattoos_sub.add_parser("list", help="List available tattoos from catalog cache or .rdata")
    p_tat_list.add_argument("--search", default="", help="Filter tattoos by search query")
    p_tat_list.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_tat_list.set_defaults(func=_cmd_tattoos_list)

    p_tat_slots = tattoos_sub.add_parser("slots", help="List active MyPLAYER tattoo slots")
    p_tat_slots.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_tat_slots.set_defaults(func=_cmd_tattoos_slots)

    p_tat_inject = tattoos_sub.add_parser("inject", help="Inject or overwrite a tattoo in UserDataTattoos")
    p_tat_inject.add_argument("--id", dest="tattoo_id", required=True, help="Tattoo ID (1..1163) or name")
    p_tat_inject.add_argument(
        "--zone",
        required=True,
        help="Body zone (0..6 or chest|back|left_arm|right_arm|left_leg|right_leg|head_neck)",
    )
    p_tat_inject.add_argument("--x", type=float, default=None, help="Horizontal position offset")
    p_tat_inject.add_argument("--y", type=float, default=None, help="Vertical position offset")
    p_tat_inject.add_argument("--scale", type=float, default=None, help="Uniform tattoo scale")
    p_tat_inject.add_argument("--rotation", type=float, default=None, help="Rotation angle")
    p_tat_inject.add_argument("--slot", type=int, default=None, help="Optional target slot index (0..99)")
    p_tat_inject.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_tat_inject.set_defaults(func=_cmd_tattoos_inject)

    p_tat_remove = tattoos_sub.add_parser("remove", help="Remove a tattoo slot and compact remaining slots")
    p_tat_remove.add_argument("slot", help="Occupied tattoo slot index (0..99)")
    p_tat_remove.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_tat_remove.set_defaults(func=_cmd_tattoos_remove)

    p_tat_clear = tattoos_sub.add_parser("clear", help="Clear all MyPLAYER tattoo slots")
    p_tat_clear.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_tat_clear.set_defaults(func=_cmd_tattoos_clear)

    p_tat_preset = tattoos_sub.add_parser("preset", help="List or apply built-in tattoo presets")
    tat_preset_sub = p_tat_preset.add_subparsers(dest="tattoos_preset_cmd", required=True)

    p_tat_preset_list = tat_preset_sub.add_parser("list", help="List available built-in tattoo presets")
    p_tat_preset_list.add_argument(
        "--scope",
        default="upper_body",
        help="Body scope to preview slot counts for (upper_body|full_body|sleeves_only|legs_addon)",
    )
    p_tat_preset_list.set_defaults(func=_cmd_tattoos_preset_list)

    p_tat_preset_apply = tat_preset_sub.add_parser("apply", help="Apply a built-in tattoo preset")
    p_tat_preset_apply.add_argument("preset_id", help="Built-in tattoo preset ID")
    p_tat_preset_apply.add_argument(
        "--scope",
        default="upper_body",
        help="Body coverage scope (upper_body|full_body|sleeves_only|legs_addon; default: upper_body)",
    )
    clear_group = p_tat_preset_apply.add_mutually_exclusive_group()
    clear_group.add_argument(
        "--keep-existing",
        action="store_true",
        help="Append preset tattoos instead of clearing existing slots first",
    )
    clear_group.add_argument(
        "--replace-existing",
        action="store_true",
        help="Clear existing tattoos first (even when applying legs_addon)",
    )
    p_tat_preset_apply.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_tat_preset_apply.set_defaults(func=_cmd_tattoos_preset_apply)

    p_menus = sub.add_parser("menus", help="Unlock offline MyCAREER appearance menus")
    menus_sub = p_menus.add_subparsers(dest="menus_cmd", required=True)
    p_menus_unlock = menus_sub.add_parser("unlock", help="Enable or disable offline MyCAREER menus unlock")
    p_menus_unlock.add_argument("state", choices=["on", "off"], help="Toggle menus unlock (on|off)")
    p_menus_unlock.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_menus_unlock.set_defaults(func=_cmd_menus_unlock)

    p_ui = sub.add_parser("ui", help="Launch local interactive web dashboard")
    p_ui.add_argument("--host", default="127.0.0.1", help="Bind host address (default: 127.0.0.1)")
    p_ui.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    p_ui.add_argument("--no-browser", action="store_true", help="Do not open a web browser automatically")
    p_ui.add_argument("--ipc-dir", default=str(DEFAULT_IPC_DIR))
    p_ui.set_defaults(func=_cmd_ui)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
