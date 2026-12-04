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
    132: (0.04, 0.94, 0.02, 0.97),  # hannya_04_greyscale
    139: (0.06, 0.97, 0.02, 0.95),  # japanese_demon_01_greyscale
    141: (0.11, 0.91, 0.02, 0.98),  # japanese_demon_02_greyscale
    143: (0.08, 0.93, 0.01, 0.99),  # japanese_demon_03_greyscale
    145: (0.01, 0.97, 0.02, 0.99),  # japanese_demon_04_greyscale
    147: (0.03, 0.97, 0.02, 0.97),  # japanese_demon_05_greyscale
    149: (0.01, 0.99, 0.02, 0.98),  # japanese_demon_06_greyscale
    157: (0.07, 0.92, 0.06, 0.88),  # oni_01_greyscale
    159: (0.17, 0.95, 0.01, 0.99),  # oni_02_greyscale
    161: (0.18, 0.79, 0.02, 0.98),  # oni_03_greyscale
    162: (0.01, 0.99, 0.02, 0.98),  # oni_04_greyscale
    170: (0.05, 0.93, 0.04, 0.98),  # peony_greyscale
    174: (0.07, 0.95, 0.07, 0.90),  # rose_01_greyscale
    192: (0.05, 0.95, 0.02, 0.97),  # snake_01_greyscale
    194: (0.16, 0.88, 0.01, 0.98),  # snake_02_greyscale
    200: (0.09, 0.94, 0.01, 0.99),  # tengu_01_greyscale
    201: (0.01, 0.98, 0.02, 0.98),  # tengu_02_greyscale
    203: (0.05, 0.93, 0.10, 0.92),  # tiger_01_greyscale
    207: (0.15, 0.86, 0.00, 0.99),  # tiger_03_greyscale
    214: (0.07, 0.89, 0.03, 0.99),  # yamajijii_greyscale
    230: (0.09, 0.88, 0.07, 0.91),  # rose_02_greyscale
}

_WRAP_ZONES = frozenset({0, 1, 4, 5, 6})  # left_arm, right_arm, left_leg, right_leg, head_neck
_TORSO_ZONES = frozenset({2, 3})          # chest, back
_MAX_SLOTS = 100
_MIN_DENSE_CENTER_DIST = 0.45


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
        "subtitle": "Dense Unified Bodysuit • Chest, Stomach, Back, Dual Sleeves & Neck",
        "accent": "#64748b",
        "style": "greyscale",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Hannya 2, Peony & Dragon 1 centerpieces over dense demon/snake/oni tapestry",
            "Full Back (14): Dragon 2, Japanese Demon 5 & Chrysanthemum over dense irezumi backpiece",
            "Left Arm Full Sleeve (15): 5×3 brick-staggered seamless wrap (deltoid to wrist)",
            "Right Arm Full Sleeve (15): 5×3 brick-staggered seamless wrap (deltoid to wrist)",
            "Neck Collar (5): Continuous lower-neck irezumi wrap safely below jawline",
        ],
        "tattoos": (
            # --- CHEST & STOMACH (zone 2, 16 slots: 13 base panels + 3 crisp center heroes) ---
            {"zone": "chest", "tattoo_id": 145, "x": -0.31, "y": -0.78, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Japanese Demon 4 (Upper Left Chest)"},
            {"zone": "chest", "tattoo_id": 149, "x": 0.31, "y": -0.78, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Japanese Demon 6 (Upper Right Chest)"},
            {"zone": "chest", "tattoo_id": 132, "x": -0.31, "y": -0.26, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Hannya 4 (Left Pectoral)"},
            {"zone": "chest", "tattoo_id": 147, "x": 0.31, "y": -0.26, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Japanese Demon 5 (Right Pectoral)"},
            {"zone": "chest", "tattoo_id": 192, "x": -0.31, "y": 0.24, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Snake 1 (Left Upper Ribs)"},
            {"zone": "chest", "tattoo_id": 162, "x": 0.31, "y": 0.24, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Oni 4 (Right Upper Ribs)"},
            {"zone": "chest", "tattoo_id": 141, "x": -0.31, "y": 0.72, "scale": 0.18, "rotation": 0.0, "role": "base", "label": "Japanese Demon 2 (Left Lower Oblique)"},
            {"zone": "chest", "tattoo_id": 214, "x": 0.31, "y": 0.72, "scale": 0.18, "rotation": 0.0, "role": "base", "label": "Yamajijii (Right Lower Oblique)"},
            {"zone": "chest", "tattoo_id": 94, "x": -0.15, "y": -0.56, "scale": 0.16, "rotation": 15.0, "role": "base", "label": "Dragon Sleeve 1 (Upper Left Bridge)"},
            {"zone": "chest", "tattoo_id": 94, "x": 0.15, "y": -0.56, "scale": 0.16, "rotation": 345.0, "role": "base", "label": "Dragon Sleeve 1 (Upper Right Bridge)"},
            {"zone": "chest", "tattoo_id": 94, "x": -0.16, "y": 0.24, "scale": 0.17, "rotation": 345.0, "role": "base", "label": "Dragon Sleeve 1 (Lower Left Bridge)"},
            {"zone": "chest", "tattoo_id": 94, "x": 0.16, "y": 0.24, "scale": 0.17, "rotation": 15.0, "role": "base", "label": "Dragon Sleeve 1 (Lower Right Bridge)"},
            {"zone": "chest", "tattoo_id": 139, "x": 0.00, "y": 0.22, "scale": 0.14, "rotation": 0.0, "role": "base", "label": "Japanese Demon 1 (Solar Plexus Seam)"},
            {"zone": "chest", "tattoo_id": 128, "x": 0.00, "y": -0.98, "scale": 0.20, "rotation": 0.0, "role": "hero", "label": "Hannya 2 (Upper Center Chest)"},
            {"zone": "chest", "tattoo_id": 170, "x": 0.00, "y": -0.18, "scale": 0.20, "rotation": 0.0, "role": "hero", "label": "Peony (Center Chest)"},
            {"zone": "chest", "tattoo_id": 86, "x": 0.00, "y": 0.60, "scale": 0.20, "rotation": 0.0, "role": "hero", "label": "Dragon 1 (Center Stomach)"},
            # --- BACK (zone 3, 14 slots: 11 base panels + 3 crisp center heroes) ---
            {"zone": "back", "tattoo_id": 149, "x": -0.31, "y": -0.76, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Japanese Demon 6 (Upper Left Back)"},
            {"zone": "back", "tattoo_id": 145, "x": 0.31, "y": -0.76, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Japanese Demon 4 (Upper Right Back)"},
            {"zone": "back", "tattoo_id": 139, "x": -0.31, "y": -0.24, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Japanese Demon 1 (Mid Left Back)"},
            {"zone": "back", "tattoo_id": 143, "x": 0.31, "y": -0.24, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Japanese Demon 3 (Mid Right Back)"},
            {"zone": "back", "tattoo_id": 203, "x": -0.31, "y": 0.26, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Tiger 1 (Left Lower-Mid Back)"},
            {"zone": "back", "tattoo_id": 207, "x": 0.31, "y": 0.26, "scale": 0.19, "rotation": 0.0, "role": "base", "label": "Tiger 3 (Right Lower-Mid Back)"},
            {"zone": "back", "tattoo_id": 192, "x": -0.31, "y": 0.72, "scale": 0.18, "rotation": 0.0, "role": "base", "label": "Snake 1 (Left Lower Back)"},
            {"zone": "back", "tattoo_id": 162, "x": 0.31, "y": 0.72, "scale": 0.18, "rotation": 0.0, "role": "base", "label": "Oni 4 (Right Lower Back)"},
            {"zone": "back", "tattoo_id": 132, "x": -0.15, "y": -0.76, "scale": 0.16, "rotation": 0.0, "role": "base", "label": "Hannya 4 (Left Traps)"},
            {"zone": "back", "tattoo_id": 201, "x": 0.15, "y": -0.76, "scale": 0.16, "rotation": 0.0, "role": "base", "label": "Tengu 2 (Right Traps)"},
            {"zone": "back", "tattoo_id": 141, "x": 0.00, "y": 0.12, "scale": 0.16, "rotation": 0.0, "role": "base", "label": "Japanese Demon 2 (Mid-Spine Bridge)"},
            {"zone": "back", "tattoo_id": 80, "x": 0.00, "y": -0.98, "scale": 0.12, "rotation": 0.0, "role": "hero", "label": "Chrysanthemum (Upper Spine)"},
            {"zone": "back", "tattoo_id": 88, "x": 0.00, "y": -0.22, "scale": 0.24, "rotation": 0.0, "role": "hero", "label": "Dragon 2 (Center Backpiece)"},
            {"zone": "back", "tattoo_id": 147, "x": 0.00, "y": 0.64, "scale": 0.19, "rotation": 0.0, "role": "hero", "label": "Japanese Demon 5 (Lower Center Back)"},
            # --- LEFT ARM FULL SLEEVE (zone 0, 15 slots: 5x3 brick-staggered deltoid to wrist) ---
            {"zone": "left_arm", "tattoo_id": 149, "x": 0.21, "y": -0.78, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 6 (Left Shoulder 1)"},
            {"zone": "left_arm", "tattoo_id": 145, "x": 0.88, "y": -0.78, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 4 (Left Shoulder 2)"},
            {"zone": "left_arm", "tattoo_id": 132, "x": -0.46, "y": -0.78, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Hannya 4 (Left Shoulder 3)"},
            {"zone": "left_arm", "tattoo_id": 94, "x": 0.54, "y": -0.57, "scale": 0.68, "rotation": 0.0, "role": "base", "label": "Dragon Sleeve 1 (Left Upper Arm 1)"},
            {"zone": "left_arm", "tattoo_id": 147, "x": -0.79, "y": -0.57, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 5 (Left Upper Arm 2)"},
            {"zone": "left_arm", "tattoo_id": 192, "x": -0.13, "y": -0.57, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Snake 1 (Left Upper Arm 3)"},
            {"zone": "left_arm", "tattoo_id": 139, "x": 0.21, "y": -0.36, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 1 (Left Mid Arm 1)"},
            {"zone": "left_arm", "tattoo_id": 170, "x": 0.88, "y": -0.36, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Peony (Left Mid Arm 2)"},
            {"zone": "left_arm", "tattoo_id": 162, "x": -0.46, "y": -0.36, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Oni 4 (Left Mid Arm 3)"},
            {"zone": "left_arm", "tattoo_id": 94, "x": 0.54, "y": -0.15, "scale": 0.68, "rotation": 0.0, "role": "base", "label": "Dragon Sleeve 1 (Left Upper Forearm 1)"},
            {"zone": "left_arm", "tattoo_id": 143, "x": -0.79, "y": -0.15, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 3 (Left Upper Forearm 2)"},
            {"zone": "left_arm", "tattoo_id": 207, "x": -0.13, "y": -0.15, "scale": 0.58, "rotation": 0.0, "role": "base", "label": "Tiger 3 (Left Upper Forearm 3)"},
            {"zone": "left_arm", "tattoo_id": 141, "x": 0.21, "y": 0.06, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 2 (Left Lower Forearm 1)"},
            {"zone": "left_arm", "tattoo_id": 214, "x": 0.88, "y": 0.06, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Yamajijii (Left Lower Forearm 2)"},
            {"zone": "left_arm", "tattoo_id": 94, "x": -0.46, "y": 0.06, "scale": 0.68, "rotation": 0.0, "role": "base", "label": "Dragon Sleeve 1 (Left Wrist Outer)"},
            # --- RIGHT ARM FULL SLEEVE (zone 1, 15 slots: 5x3 brick-staggered deltoid to wrist) ---
            {"zone": "right_arm", "tattoo_id": 147, "x": 0.13, "y": -0.78, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 5 (Right Shoulder 1)"},
            {"zone": "right_arm", "tattoo_id": 132, "x": 0.80, "y": -0.78, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Hannya 4 (Right Shoulder 2)"},
            {"zone": "right_arm", "tattoo_id": 149, "x": -0.54, "y": -0.78, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 6 (Right Shoulder 3)"},
            {"zone": "right_arm", "tattoo_id": 145, "x": 0.46, "y": -0.57, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 4 (Right Upper Arm 1)"},
            {"zone": "right_arm", "tattoo_id": 94, "x": -0.87, "y": -0.57, "scale": 0.68, "rotation": 0.0, "role": "base", "label": "Dragon Sleeve 1 (Right Upper Arm 2)"},
            {"zone": "right_arm", "tattoo_id": 201, "x": -0.21, "y": -0.57, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Tengu 2 (Right Upper Arm 3)"},
            {"zone": "right_arm", "tattoo_id": 162, "x": 0.13, "y": -0.36, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Oni 4 (Right Mid Arm 1)"},
            {"zone": "right_arm", "tattoo_id": 192, "x": 0.80, "y": -0.36, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Snake 1 (Right Mid Arm 2)"},
            {"zone": "right_arm", "tattoo_id": 139, "x": -0.54, "y": -0.36, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 1 (Right Mid Arm 3)"},
            {"zone": "right_arm", "tattoo_id": 143, "x": 0.46, "y": -0.15, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 3 (Right Upper Forearm 1)"},
            {"zone": "right_arm", "tattoo_id": 94, "x": -0.87, "y": -0.15, "scale": 0.68, "rotation": 0.0, "role": "base", "label": "Dragon Sleeve 1 (Right Upper Forearm 2)"},
            {"zone": "right_arm", "tattoo_id": 170, "x": -0.21, "y": -0.15, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Peony (Right Upper Forearm 3)"},
            {"zone": "right_arm", "tattoo_id": 200, "x": 0.13, "y": 0.06, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Tengu 1 (Right Lower Forearm 1)"},
            {"zone": "right_arm", "tattoo_id": 141, "x": 0.80, "y": 0.06, "scale": 0.54, "rotation": 0.0, "role": "base", "label": "Japanese Demon 2 (Right Lower Forearm 2)"},
            {"zone": "right_arm", "tattoo_id": 94, "x": -0.54, "y": 0.06, "scale": 0.68, "rotation": 0.0, "role": "base", "label": "Dragon Sleeve 1 (Right Wrist Outer)"},
            # --- NECK COLLAR (zone 6, 5 slots: continuous wrap safely below jawline) ---
            {"zone": "head_neck", "tattoo_id": 145, "x": -0.80, "y": 0.42, "scale": 0.25, "rotation": 0.0, "role": "base", "label": "Japanese Demon 4 (Left Back Neck)"},
            {"zone": "head_neck", "tattoo_id": 132, "x": -0.40, "y": 0.40, "scale": 0.24, "rotation": 0.0, "role": "base", "label": "Hannya 4 (Left Side Neck)"},
            {"zone": "head_neck", "tattoo_id": 170, "x": 0.00, "y": 0.44, "scale": 0.22, "rotation": 0.0, "role": "base", "label": "Peony (Front Throat Collar)"},
            {"zone": "head_neck", "tattoo_id": 139, "x": 0.40, "y": 0.40, "scale": 0.24, "rotation": 0.0, "role": "base", "label": "Japanese Demon 1 (Right Side Neck)"},
            {"zone": "head_neck", "tattoo_id": 149, "x": 0.80, "y": 0.42, "scale": 0.25, "rotation": 0.0, "role": "base", "label": "Japanese Demon 6 (Right Back Neck)"},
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


def _validate_zone_overlaps(
    preset_id: str,
    zone_id: int,
    items: list[tuple[int, dict[str, Any], tuple[float, float, float, float]]],
    *,
    layout: str = "spaced",
) -> None:
    """Validate bounds, hero non-overlap, and tile spacing within one body zone."""
    wrap_x = zone_id in _WRAP_ZONES
    shifts = (-2.0, 0.0, 2.0) if wrap_x else (0.0,)
    for i, (slot_a, item_a, (ax0, ax1, ay0, ay1)) in enumerate(items):
        if zone_id in _TORSO_ZONES and (ax0 < -0.50 or ax1 > 0.50):
            raise ValueError(
                f"Preset {preset_id!r} slot {slot_a} ({TATTOO_ZONES[zone_id]} id={item_a['tattoo_id']}) "
                f"exceeds torso wrap bound [-0.50, 0.50]: [{ax0:.3f}, {ax1:.3f}]"
            )
        role_a = str(item_a.get("role", "base")).strip().lower()
        ax = quantize_tattoo_value(float(item_a["x"]))
        ay = quantize_tattoo_value(float(item_a["y"]))
        ahw = 0.5 * (ax1 - ax0)
        ahh = 0.5 * (ay1 - ay0)
        for slot_b, item_b, (bx0, bx1, by0, by1) in items[i + 1 :]:
            role_b = str(item_b.get("role", "base")).strip().lower()
            if layout == "dense":
                if role_a == "hero" and role_b == "hero":
                    if min(ay1, by1) > max(ay0, by0) and any(
                        min(ax1, bx1 + shift) > max(ax0, bx0 + shift) for shift in shifts
                    ):
                        raise ValueError(
                            f"Preset {preset_id!r} hero overlap in {TATTOO_ZONES[zone_id]} between "
                            f"slot {slot_a} (id={item_a['tattoo_id']}) and slot {slot_b} (id={item_b['tattoo_id']})"
                        )
                elif role_a == "base" and role_b == "base":
                    bx = quantize_tattoo_value(float(item_b["x"]))
                    by = quantize_tattoo_value(float(item_b["y"]))
                    bhw = 0.5 * (bx1 - bx0)
                    bhh = 0.5 * (by1 - by0)
                    dx = abs(ax - bx)
                    if wrap_x:
                        dx = min(dx, 2.0 - dx)
                    dy = abs(ay - by)
                    norm_dist = math.hypot(dx / max(ahw + bhw, 1e-6), dy / max(ahh + bhh, 1e-6))
                    if norm_dist < _MIN_DENSE_CENTER_DIST:
                        raise ValueError(
                            f"Preset {preset_id!r} base pileup in {TATTOO_ZONES[zone_id]} between "
                            f"slot {slot_a} and slot {slot_b} (norm_dist={norm_dist:.3f} < {_MIN_DENSE_CENTER_DIST})"
                        )
                continue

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
    layout = str(preset.get("layout", "spaced")).strip().lower()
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
        _validate_zone_overlaps(preset_id, zone_id, items, layout=layout)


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
