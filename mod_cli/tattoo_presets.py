"""Built-in full-body tattoo preset packs with UV footprint and non-overlap verification."""

from __future__ import annotations

from copy import deepcopy
import math
from typing import Any

from mod_cli.catalog import TATTOO_ZONES, resolve_tattoo_zone, validate_tattoo_id

# Verified DXT5 alpha bounding boxes (u0, u1, v0, v1) extracted from NBA 2K17/0C.
TATTOO_ALPHA_BBOXES: dict[int, tuple[float, float, float, float]] = {
    80: (0.02, 0.98, 0.02, 0.97),   # chrysanthemum_greyscale
    86: (0.01, 0.98, 0.02, 0.98),   # dragon_01_greyscale
    88: (0.01, 0.98, 0.01, 0.99),   # dragon_02_greyscale
    90: (0.22, 0.79, 0.04, 0.97),   # dragon_03_greyscale
    94: (0.21, 0.85, 0.01, 0.99),   # dragon_sleeve_01_greyscale
    126: (0.16, 0.89, 0.02, 0.99),  # hannya_01_greyscale
    128: (0.19, 0.82, 0.01, 0.98),  # hannya_02_greyscale
    130: (0.19, 0.79, 0.02, 0.98),  # hannya_03_greyscale
    145: (0.01, 0.97, 0.02, 0.99),  # japanese_demon_04_greyscale
    147: (0.03, 0.96, 0.02, 0.97),  # japanese_demon_05_greyscale
    157: (0.07, 0.92, 0.06, 0.88),  # oni_01_greyscale
    159: (0.17, 0.95, 0.01, 0.99),  # oni_02_greyscale
    161: (0.18, 0.79, 0.02, 0.98),  # oni_03_greyscale
    162: (0.01, 0.99, 0.02, 0.98),  # oni_04_greyscale
    170: (0.06, 0.93, 0.04, 0.98),  # peony_greyscale
    174: (0.07, 0.95, 0.07, 0.90),  # rose_01_greyscale
    192: (0.05, 0.95, 0.02, 0.97),  # snake_01_greyscale
    194: (0.16, 0.88, 0.01, 0.98),  # snake_02_greyscale
    203: (0.05, 0.93, 0.10, 0.92),  # tiger_01_greyscale
    207: (0.15, 0.86, 0.00, 0.99),  # tiger_03_greyscale
    230: (0.09, 0.88, 0.07, 0.91),  # rose_02_greyscale
}

_WRAP_ZONES = frozenset({0, 1, 4, 5, 6})  # left_arm, right_arm, left_leg, right_leg, head_neck
_TORSO_ZONES = frozenset({2, 3})          # chest, back
_MAX_SLOTS = 100


def quantize_tattoo_value(value: float) -> float:
    """Replicate NBA2K17.exe int8 quantization (0x140798040/0x140798160 + 0x140797eb0/0x140797fd0)."""
    q = math.floor(float(value) * 127.5 - 0.5)
    q = max(-128, min(127, q))
    return (q + 1.0) / 127.5


def _zone_y_multiplier(zone_id: int) -> float:
    """Return vertical UV scale multiplier from NBA2K17 TattooCompositor (0x140a9e340..0x140a9ef50)."""
    if zone_id in (0, 1, 4, 5):
        return 0.5
    if zone_id == 6:
        return 2.0
    return 4.0


TATTOO_PRESETS: tuple[dict[str, Any], ...] = (
    {
        "id": "japanese_irezumi_greyscale",
        "name": "Japanese Irezumi (Greyscale)",
        "subtitle": "Full Upper Body • Chest, Stomach, Back, Dual Sleeves & Neck",
        "accent": "#64748b",
        "style": "greyscale",
        "highlights": [
            "Chest & Stomach (7): Hannya 2, Peony, Japanese Demon 4, Chrysanthemum, Dragon 1, Snake 1, Oni 1",
            "Full Back (6): Dragon 2, Chrysanthemum, Peony, Japanese Demon 5, Tiger 1, Oni 4",
            "Left Arm Full Sleeve (6): Dragon Sleeve 1, Hannya 1, Dragon 3, Oni 3, Snake 2",
            "Right Arm Full Sleeve (6): Dragon Sleeve 1, Hannya 3, Tiger 3, Dragon 3, Oni 2",
            "Neck Collar (2): Rose 2 & Rose 1 (greyscale)",
        ],
        "tattoos": (
            # --- CHEST & STOMACH (zone 2, 7 slots) ---
            {"zone": "chest", "tattoo_id": 128, "x": 0.00, "y": -0.92, "scale": 0.13, "rotation": 0.0, "label": "Hannya 2 (Upper Chest)"},
            {"zone": "chest", "tattoo_id": 170, "x": 0.00, "y": -0.28, "scale": 0.16, "rotation": 0.0, "label": "Peony (Center Chest)"},
            {"zone": "chest", "tattoo_id": 145, "x": -0.31, "y": -0.64, "scale": 0.13, "rotation": 0.0, "label": "Japanese Demon 4 (Upper Left Chest)"},
            {"zone": "chest", "tattoo_id": 80, "x": 0.31, "y": -0.64, "scale": 0.13, "rotation": 0.0, "label": "Chrysanthemum (Upper Right Chest)"},
            {"zone": "chest", "tattoo_id": 86, "x": 0.00, "y": 0.44, "scale": 0.17, "rotation": 0.0, "label": "Dragon 1 (Center Stomach)"},
            {"zone": "chest", "tattoo_id": 192, "x": -0.32, "y": 0.26, "scale": 0.13, "rotation": 0.0, "label": "Snake 1 (Left Ribs)"},
            {"zone": "chest", "tattoo_id": 157, "x": 0.32, "y": 0.26, "scale": 0.13, "rotation": 0.0, "label": "Oni 1 (Right Ribs)"},
            # --- BACK (zone 3, 6 slots) ---
            {"zone": "back", "tattoo_id": 88, "x": 0.00, "y": -0.38, "scale": 0.21, "rotation": 0.0, "label": "Dragon 2 (Upper/Mid Back)"},
            {"zone": "back", "tattoo_id": 80, "x": -0.34, "y": -0.66, "scale": 0.11, "rotation": 0.0, "label": "Chrysanthemum (Left Shoulder Blade)"},
            {"zone": "back", "tattoo_id": 170, "x": 0.34, "y": -0.66, "scale": 0.11, "rotation": 0.0, "label": "Peony (Right Shoulder Blade)"},
            {"zone": "back", "tattoo_id": 147, "x": 0.00, "y": 0.46, "scale": 0.18, "rotation": 0.0, "label": "Japanese Demon 5 (Lower Back)"},
            {"zone": "back", "tattoo_id": 203, "x": -0.33, "y": 0.34, "scale": 0.12, "rotation": 0.0, "label": "Tiger 1 (Left Lower Back)"},
            {"zone": "back", "tattoo_id": 162, "x": 0.33, "y": 0.34, "scale": 0.12, "rotation": 0.0, "label": "Oni 4 (Right Lower Back)"},
            # --- LEFT ARM FULL SLEEVE (zone 0, 6 slots) ---
            {"zone": "left_arm", "tattoo_id": 94, "x": 0.21, "y": -0.54, "scale": 0.62, "rotation": 0.0, "label": "Dragon Sleeve 1 (Left Upper Outer)"},
            {"zone": "left_arm", "tattoo_id": 126, "x": -0.79, "y": -0.54, "scale": 0.58, "rotation": 0.0, "label": "Hannya 1 (Left Upper Inner)"},
            {"zone": "left_arm", "tattoo_id": 90, "x": 0.21, "y": -0.14, "scale": 0.64, "rotation": 0.0, "label": "Dragon 3 (Left Mid Outer)"},
            {"zone": "left_arm", "tattoo_id": 161, "x": -0.79, "y": -0.14, "scale": 0.62, "rotation": 0.0, "label": "Oni 3 (Left Mid Inner)"},
            {"zone": "left_arm", "tattoo_id": 94, "x": 0.21, "y": 0.26, "scale": 0.62, "rotation": 0.0, "label": "Dragon Sleeve 1 (Left Forearm Outer)"},
            {"zone": "left_arm", "tattoo_id": 194, "x": -0.79, "y": 0.26, "scale": 0.58, "rotation": 0.0, "label": "Snake 2 (Left Forearm Inner)"},
            # --- RIGHT ARM FULL SLEEVE (zone 1, 6 slots) ---
            {"zone": "right_arm", "tattoo_id": 94, "x": 0.13, "y": -0.54, "scale": 0.62, "rotation": 0.0, "label": "Dragon Sleeve 1 (Right Upper Outer)"},
            {"zone": "right_arm", "tattoo_id": 130, "x": -0.87, "y": -0.54, "scale": 0.62, "rotation": 0.0, "label": "Hannya 3 (Right Upper Inner)"},
            {"zone": "right_arm", "tattoo_id": 207, "x": 0.13, "y": -0.14, "scale": 0.58, "rotation": 0.0, "label": "Tiger 3 (Right Mid Outer)"},
            {"zone": "right_arm", "tattoo_id": 90, "x": -0.87, "y": -0.14, "scale": 0.64, "rotation": 0.0, "label": "Dragon 3 (Right Mid Inner)"},
            {"zone": "right_arm", "tattoo_id": 94, "x": 0.13, "y": 0.26, "scale": 0.62, "rotation": 0.0, "label": "Dragon Sleeve 1 (Right Forearm Outer)"},
            {"zone": "right_arm", "tattoo_id": 159, "x": -0.87, "y": 0.26, "scale": 0.54, "rotation": 0.0, "label": "Oni 2 (Right Forearm Inner)"},
            # --- NECK COLLAR (zone 6, 2 slots) ---
            {"zone": "head_neck", "tattoo_id": 230, "x": -0.47, "y": 0.34, "scale": 0.18, "rotation": 0.0, "label": "Rose 2 (Left Neck)"},
            {"zone": "head_neck", "tattoo_id": 174, "x": 0.47, "y": 0.34, "scale": 0.18, "rotation": 0.0, "label": "Rose 1 (Right Neck)"},
        ),
    },
)


def _enrich_preset(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy of a preset enriched with `slot_count` and ordered `zones`."""
    copy = deepcopy(raw)
    tattoos = list(copy.get("tattoos", ()))
    copy["tattoos"] = tattoos
    copy["slot_count"] = len(tattoos)
    copy["zones"] = list(dict.fromkeys(TATTOO_ZONES[resolve_tattoo_zone(t["zone"])] for t in tattoos))
    return copy


def _compute_quantized_aabb(entry: dict[str, Any], zone_id: int, tid: int) -> tuple[float, float, float, float]:
    """Compute post-quantization UV bounding box (x0, x1, y0, y1) for a tattoo placement."""
    qx = quantize_tattoo_value(float(entry["x"]))
    qy = quantize_tattoo_value(float(entry["y"]))
    qs = quantize_tattoo_value(float(entry["scale"]))
    u0, u1, v0, v1 = TATTOO_ALPHA_BBOXES.get(tid, (0.0, 1.0, 0.0, 1.0))
    y_mult = _zone_y_multiplier(zone_id)
    return (
        qx + 2.0 * qs * (u0 - 0.5),
        qx + 2.0 * qs * (u1 - 0.5),
        qy + y_mult * qs * (v0 - 0.5),
        qy + y_mult * qs * (v1 - 0.5),
    )


def _validate_zone_overlaps(preset_id: str, zone_id: int, items: list[tuple[int, dict[str, Any], tuple[float, float, float, float]]]) -> None:
    """Validate bounds and pairwise post-quantization non-overlap within one body zone."""
    wrap_x = zone_id in _WRAP_ZONES
    shifts = (-2.0, 0.0, 2.0) if wrap_x else (0.0,)
    for i, (slot_a, item_a, (ax0, ax1, ay0, ay1)) in enumerate(items):
        if zone_id in _TORSO_ZONES and (ax0 < -0.47 or ax1 > 0.47):
            raise ValueError(
                f"Preset {preset_id!r} slot {slot_a} ({TATTOO_ZONES[zone_id]} id={item_a['tattoo_id']}) "
                f"exceeds torso wrap bound [-0.47, 0.47]: [{ax0:.3f}, {ax1:.3f}]"
            )
        for slot_b, item_b, (bx0, bx1, by0, by1) in items[i + 1 :]:
            if min(ay1, by1) <= max(ay0, by0):
                continue
            for shift in shifts:
                if min(ax1, bx1 + shift) > max(ax0, bx0 + shift):
                    raise ValueError(
                        f"Preset {preset_id!r} overlap in {TATTOO_ZONES[zone_id]} between "
                        f"slot {slot_a} (id={item_a['tattoo_id']}) and slot {slot_b} (id={item_b['tattoo_id']})"
                    )


def validate_tattoo_preset(preset: dict[str, Any]) -> None:
    """Validate slot bounds, numeric ranges, torso wrap guards, and post-quantization non-overlap."""
    preset_id = str(preset.get("id", "<unnamed>"))
    tattoos = preset.get("tattoos")
    if not isinstance(tattoos, (list, tuple)) or not (1 <= len(tattoos) <= _MAX_SLOTS):
        raise ValueError(f"Preset {preset_id!r} must contain 1..{_MAX_SLOTS} tattoos")

    by_zone: dict[int, list[tuple[int, dict[str, Any], tuple[float, float, float, float]]]] = {}
    for idx, entry in enumerate(tattoos):
        if not isinstance(entry, dict):
            raise ValueError(f"Preset {preset_id!r} slot {idx} must be a mapping")
        zone_id = resolve_tattoo_zone(entry["zone"])
        tid = validate_tattoo_id(entry["tattoo_id"])
        for coord in ("x", "y"):
            val = float(entry[coord])
            if not math.isfinite(val) or val < -1.0 or val > 1.0:
                raise ValueError(f"Preset {preset_id!r} slot {idx} invalid {coord}={val!r} (expected [-1.0, 1.0])")
        scale = float(entry["scale"])
        if not math.isfinite(scale) or scale <= 0.0 or scale > 1.0:
            raise ValueError(f"Preset {preset_id!r} slot {idx} invalid scale={scale!r} (expected (0.0, 1.0])")
        rot = float(entry["rotation"])
        if not math.isfinite(rot):
            raise ValueError(f"Preset {preset_id!r} slot {idx} invalid rotation={rot!r}")

        aabb = _compute_quantized_aabb(entry, zone_id, tid)
        by_zone.setdefault(zone_id, []).append((idx, entry, aabb))

    for zone_id, items in by_zone.items():
        _validate_zone_overlaps(preset_id, zone_id, items)


def validate_all_tattoo_presets() -> None:
    """Validate every built-in tattoo preset in `TATTOO_PRESETS`."""
    for preset in TATTOO_PRESETS:
        validate_tattoo_preset(preset)


def list_tattoo_presets() -> list[dict[str, Any]]:
    """Return deep copies of all built-in tattoo presets."""
    return [_enrich_preset(p) for p in TATTOO_PRESETS]


def get_tattoo_preset(preset_id: str) -> dict[str, Any]:
    """Look up a built-in tattoo preset by ID or raise ValueError if missing/empty."""
    token = str(preset_id or "").strip().lower()
    if not token:
        raise ValueError("Missing required tattoo preset ID")
    for preset in TATTOO_PRESETS:
        if preset["id"].lower() == token:
            return _enrich_preset(preset)
    valid = ", ".join(p["id"] for p in TATTOO_PRESETS)
    raise ValueError(f"Unknown tattoo preset {preset_id!r}. Valid presets: {valid}")


def apply_tattoo_preset(
    client: Any,
    preset_id: str,
    *,
    clear_existing: bool = True,
) -> dict[str, Any]:
    """Apply a built-in tattoo preset to the active MyPLAYER via atomic IPC commands."""
    preset = get_tattoo_preset(preset_id)
    cleared_count = 0
    if clear_existing:
        clear_resp = client.send_command("tattoo_clear")
        if not clear_resp.get("ok"):
            return {
                "ok": False,
                "error": str(clear_resp.get("error", "tattoo_clear_failed")),
                "stage": "tattoo_clear",
                "applied_tattoos": 0,
            }
        cleared_count = int(clear_resp.get("cleared", 0))

    applied = 0
    for idx, entry in enumerate(preset["tattoos"]):
        payload = {
            "zone": resolve_tattoo_zone(entry["zone"]),
            "tattoo_id": int(entry["tattoo_id"]),
            "x": float(entry["x"]),
            "y": float(entry["y"]),
            "scale": float(entry["scale"]),
            "rotation": float(entry["rotation"]),
        }
        resp = client.send_command("tattoo_inject", payload)
        if not resp.get("ok"):
            return {
                "ok": False,
                "error": str(resp.get("error", "tattoo_inject_failed")),
                "stage": "tattoo_inject",
                "applied_tattoos": applied,
                "failed_index": idx,
            }
        applied += 1

    return {
        "ok": True,
        "id": preset["id"],
        "name": preset["name"],
        "applied_tattoos": applied,
        "cleared": cleared_count,
    }
