"""Built-in dense multi-theme tattoo preset packs with UV footprint and non-overlap verification."""

from __future__ import annotations

from copy import deepcopy
import math
from typing import Any

from mod_cli.catalog import TATTOO_ZONES, resolve_tattoo_zone, validate_tattoo_id

# Verified DXT5 alpha bounding boxes (u0, u1, v0, v1) extracted from NBA 2K17/0C.
# Existing upper-body greyscale irezumi IDs are preserved verbatim; additional IDs use a > 48.
TATTOO_ALPHA_BBOXES: dict[int, tuple[float, float, float, float]] = {
    3: (0.02, 0.97, 0.15, 0.84),    # animal_bear
    5: (0.00, 1.00, 0.05, 0.97),    # animal_crow
    7: (0.03, 0.98, 0.17, 0.88),    # animal_pitbull
    10: (0.02, 0.99, 0.05, 0.93),   # animal_tarantula
    11: (0.03, 0.93, 0.04, 0.97),   # animal_wolf1
    12: (0.01, 0.93, 0.03, 0.96),   # animal_wolf2
    19: (0.04, 0.96, 0.04, 0.96),   # celtic_knot
    22: (0.15, 0.88, 0.04, 0.94),   # compass1
    24: (0.11, 0.95, 0.03, 0.97),   # day_of_dead
    27: (0.02, 0.97, 0.03, 0.99),   # enso_circle
    51: (0.10, 0.89, 0.09, 0.91),   # ourobos_yingyang
    56: (0.11, 0.95, 0.02, 0.94),   # playing_cards
    60: (0.09, 0.92, 0.06, 0.94),   # skull_wings
    61: (0.01, 0.99, 0.02, 0.98),   # spider_web
    73: (0.17, 0.97, 0.06, 0.96),   # tribal_5
    79: (0.02, 0.99, 0.02, 0.98),   # chrysanthemum_color
    80: (0.02, 0.98, 0.02, 0.97),   # chrysanthemum_greyscale
    81: (0.18, 0.79, 0.04, 0.97),   # cobra_01_color
    82: (0.18, 0.79, 0.04, 0.97),   # cobra_01_greyscale
    85: (0.01, 0.98, 0.02, 0.98),   # dragon_01_color
    86: (0.01, 0.98, 0.02, 0.98),   # dragon_01_greyscale
    87: (0.01, 0.99, 0.01, 1.00),   # dragon_02_color
    88: (0.01, 0.98, 0.01, 0.99),   # dragon_02_greyscale
    90: (0.22, 0.79, 0.04, 0.97),   # dragon_03_greyscale
    91: (0.04, 0.94, 0.05, 0.97),   # dragon_04_color
    93: (0.21, 0.86, 0.01, 1.00),   # dragon_sleeve_01_color
    94: (0.21, 0.85, 0.01, 0.99),   # dragon_sleeve_01_greyscale
    95: (0.11, 0.88, 0.02, 0.98),   # eagle_01_color
    96: (0.11, 0.88, 0.02, 0.98),   # eagle_01_greyscale
    97: (0.02, 0.99, 0.02, 0.98),   # eagle_arrows_color
    98: (0.02, 0.99, 0.02, 0.98),   # eagle_arrows_greyscale
    103: (0.21, 0.85, 0.01, 1.00),  # geisha_01_color
    107: (0.03, 0.97, 0.02, 0.99),  # girl_01_color
    108: (0.03, 0.97, 0.02, 0.99),  # girl_01_greyscale
    112: (0.13, 0.86, 0.04, 0.97),  # girl_03_greyscale
    114: (0.09, 0.91, 0.05, 0.94),  # girl_04_greyscale
    115: (0.02, 0.93, 0.01, 0.99),  # girl_05_greyscale
    116: (0.02, 0.99, 0.00, 0.99),  # girl_06_greyscale
    117: (0.02, 0.98, 0.01, 0.99),  # girl_07_color
    118: (0.02, 0.98, 0.01, 0.99),  # girl_07_greyscale
    125: (0.16, 0.89, 0.02, 1.00),  # hannya_01_color
    126: (0.16, 0.89, 0.02, 0.99),  # hannya_01_greyscale
    127: (0.19, 0.83, 0.01, 0.99),  # hannya_02_color
    128: (0.19, 0.82, 0.01, 0.98),  # hannya_02_greyscale
    130: (0.19, 0.79, 0.02, 0.98),  # hannya_03_greyscale
    131: (0.04, 0.94, 0.02, 0.98),  # hannya_04_color
    132: (0.04, 0.94, 0.02, 0.97),  # hannya_04_greyscale
    133: (0.07, 0.93, 0.00, 0.99),  # hannya_05_greyscale
    134: (0.00, 0.99, 0.00, 1.00),  # helm_01_color
    136: (0.02, 1.00, 0.01, 0.99),  # horseshoe_01_color
    138: (0.06, 0.97, 0.02, 0.95),  # japanese_demon_01_color
    139: (0.06, 0.97, 0.02, 0.95),  # japanese_demon_01_greyscale
    140: (0.11, 0.92, 0.02, 0.98),  # japanese_demon_02_color
    141: (0.11, 0.91, 0.02, 0.98),  # japanese_demon_02_greyscale
    142: (0.08, 0.94, 0.01, 1.00),  # japanese_demon_03_color
    143: (0.08, 0.93, 0.01, 0.99),  # japanese_demon_03_greyscale
    144: (0.01, 0.97, 0.02, 1.00),  # japanese_demon_04_color
    145: (0.01, 0.97, 0.02, 0.99),  # japanese_demon_04_greyscale
    146: (0.03, 0.97, 0.02, 0.97),  # japanese_demon_05_color
    147: (0.03, 0.97, 0.02, 0.97),  # japanese_demon_05_greyscale
    148: (0.01, 0.99, 0.02, 0.98),  # japanese_demon_06_color
    149: (0.01, 0.99, 0.02, 0.98),  # japanese_demon_06_greyscale
    151: (0.12, 0.90, 0.12, 0.92),  # leaves_moon_greyscale
    152: (0.05, 0.96, 0.08, 0.91),  # lion_01_color
    153: (0.05, 0.96, 0.08, 0.91),  # lion_01_greyscale
    154: (0.01, 0.99, 0.01, 0.98),  # mandala_01_greyscale
    156: (0.07, 0.93, 0.06, 0.88),  # oni_01_color
    157: (0.07, 0.92, 0.06, 0.88),  # oni_01_greyscale
    158: (0.17, 0.95, 0.01, 0.99),  # oni_02_color
    159: (0.17, 0.95, 0.01, 0.99),  # oni_02_greyscale
    160: (0.18, 0.79, 0.02, 0.98),  # oni_03_color
    161: (0.18, 0.79, 0.02, 0.98),  # oni_03_greyscale
    162: (0.01, 0.99, 0.02, 0.98),  # oni_04_greyscale
    163: (0.01, 0.98, 0.06, 0.98),  # panther_01_color
    164: (0.01, 0.98, 0.06, 0.98),  # panther_01_greyscale
    169: (0.06, 0.94, 0.04, 0.99),  # peony_color
    170: (0.05, 0.93, 0.04, 0.98),  # peony_greyscale
    173: (0.07, 0.96, 0.07, 0.91),  # rose_01_color
    174: (0.07, 0.95, 0.07, 0.90),  # rose_01_greyscale
    177: (0.09, 0.95, 0.07, 0.95),  # rose_heart_rope_greyscale
    178: (0.25, 0.77, 0.01, 0.99),  # sacred_geometry_01_greyscale
    180: (0.12, 0.87, 0.02, 0.99),  # sacred_geometry_03_greyscale
    185: (0.05, 0.93, 0.03, 0.98),  # skull_arrow_color
    186: (0.05, 0.93, 0.03, 0.98),  # skull_arrow_greyscale
    187: (0.12, 0.89, 0.01, 0.99),  # skull_snake_tophat_color
    188: (0.12, 0.89, 0.01, 0.99),  # skull_snake_tophat_greyscale
    191: (0.05, 0.96, 0.02, 0.98),  # snake_01_color
    192: (0.05, 0.95, 0.02, 0.97),  # snake_01_greyscale
    193: (0.16, 0.88, 0.01, 0.99),  # snake_02_color
    194: (0.16, 0.88, 0.01, 0.98),  # snake_02_greyscale
    195: (0.14, 0.87, 0.05, 0.93),  # snake_skull_book_greyscale
    198: (0.01, 0.99, 0.01, 0.99),  # spider_02_color
    199: (0.01, 0.99, 0.01, 0.99),  # spider_02_greyscale
    200: (0.09, 0.94, 0.01, 0.99),  # tengu_01_greyscale
    201: (0.01, 0.98, 0.02, 0.98),  # tengu_02_greyscale
    202: (0.05, 0.93, 0.10, 0.93),  # tiger_01_color
    203: (0.05, 0.93, 0.10, 0.92),  # tiger_01_greyscale
    204: (0.14, 0.80, 0.03, 0.98),  # tiger_02_color
    205: (0.14, 0.80, 0.03, 0.98),  # tiger_02_greyscale
    206: (0.15, 0.86, 0.00, 1.00),  # tiger_03_color
    207: (0.15, 0.86, 0.00, 0.99),  # tiger_03_greyscale
    208: (0.18, 0.80, 0.06, 0.99),  # tiger_04_greyscale
    210: (0.01, 0.99, 0.04, 0.99),  # wolf_01_greyscale
    211: (0.02, 0.99, 0.04, 0.96),  # wolf_02_color
    212: (0.02, 0.99, 0.04, 0.96),  # wolf_02_greyscale
    213: (0.07, 0.90, 0.03, 0.99),  # yamajijii_color
    214: (0.07, 0.89, 0.03, 0.99),  # yamajijii_greyscale
    215: (0.04, 0.94, 0.01, 0.99),  # americangraffiti_greyscale
    216: (0.07, 0.84, 0.01, 0.97),  # cali_greyscale
    221: (0.21, 0.80, 0.01, 0.99),  # girl_08_greyscale
    222: (0.14, 0.84, 0.01, 0.99),  # girl_clownnose_greyscale
    223: (0.19, 0.85, 0.02, 0.98),  # girl_reaper_greyscale
    224: (0.21, 0.87, 0.02, 0.97),  # girl_rose_bandana_greyscale
    225: (0.20, 0.83, 0.03, 0.97),  # hands_greyscale
    226: (0.05, 0.93, 0.05, 0.98),  # masks_greyscale
    228: (0.15, 0.85, 0.02, 0.99),  # peekaboo_greyscale
    229: (0.11, 0.82, 0.01, 1.00),  # reaper_greyscale
    230: (0.09, 0.88, 0.07, 0.91),  # rose_02_greyscale
    231: (0.02, 0.97, 0.05, 0.93),  # skull_tophat_02_greyscale
    233: (0.06, 0.95, 0.02, 0.98),  # girl_09_color
    234: (0.06, 0.95, 0.02, 0.98),  # girl_09_greyscale
    235: (0.03, 0.95, 0.02, 0.98),  # girl_10_color
    236: (0.03, 0.95, 0.02, 0.98),  # girl_10_greyscale
    239: (0.00, 1.00, 0.01, 0.94),  # heart_02_color
    240: (0.00, 1.00, 0.01, 0.94),  # heart_02_greyscale
    241: (0.00, 1.00, 0.01, 0.96),  # peacock_01_color
    242: (0.00, 1.00, 0.01, 0.96),  # peacock_01_greyscale
    243: (0.02, 0.96, 0.01, 0.99),  # rose_03_color
    244: (0.02, 0.96, 0.01, 0.99),  # rose_03_greyscale
    245: (0.09, 0.99, 0.00, 0.99),  # rose_04_color
    246: (0.09, 0.99, 0.00, 0.99),  # rose_04_greyscale
    249: (0.09, 0.90, 0.02, 0.98),  # rose_flag_color
    250: (0.09, 0.90, 0.02, 0.98),  # rose_flag_greyscale
    251: (0.03, 0.94, 0.02, 0.98),  # ship_02_color
    253: (0.02, 0.98, 0.13, 0.94),  # skull_01_color
    254: (0.02, 0.98, 0.13, 0.94),  # skull_01_greyscale
    255: (0.04, 0.97, 0.03, 0.98),  # snake_03_color
    256: (0.04, 0.97, 0.03, 0.98),  # snake_03_greyscale
    257: (0.04, 0.97, 0.04, 0.91),  # swallow_01_color
    259: (0.09, 0.95, 0.09, 0.91),  # thirteen_color
    260: (0.09, 0.95, 0.09, 0.91),  # thirteen_greyscale
}

TATTOO_PRESET_SCOPES: dict[str, dict[str, Any]] = {
    "upper_body": {
        "id": "upper_body",
        "label": "Upper Body",
        "zones": ("chest", "back", "left_arm", "right_arm", "head_neck"),
        "default_clear_existing": True,
        "description": "Chest & stomach, full back, dual arm sleeves, and lower neck collar (65 slots).",
    },
    "full_body": {
        "id": "full_body",
        "label": "Full Body + Legs",
        "zones": ("chest", "back", "left_arm", "right_arm", "head_neck", "left_leg", "right_leg"),
        "default_clear_existing": True,
        "description": "Full upper-body bodysuit plus dual full leg sleeves (95 slots).",
    },
    "sleeves_only": {
        "id": "sleeves_only",
        "label": "Sleeves Only",
        "zones": ("left_arm", "right_arm"),
        "default_clear_existing": True,
        "description": "Dual full arm sleeves from deltoid to wrist (30 slots).",
    },
    "legs_addon": {
        "id": "legs_addon",
        "label": "+ Add Legs",
        "zones": ("left_leg", "right_leg"),
        "default_clear_existing": False,
        "description": "Dual full leg sleeves (thigh to ankle); appends without clearing upper-body tattoos (30 slots).",
    },
}

_SCOPE_ALIASES: dict[str, str] = {
    "": "upper_body",
    "upper_body": "upper_body",
    "upper": "upper_body",
    "default": "upper_body",
    "full_body": "full_body",
    "full": "full_body",
    "all": "full_body",
    "sleeves_only": "sleeves_only",
    "sleeves": "sleeves_only",
    "arms": "sleeves_only",
    "arms_only": "sleeves_only",
    "legs_addon": "legs_addon",
    "legs": "legs_addon",
    "legs_only": "legs_addon",
}

_WRAP_ZONES = frozenset({0, 1, 4, 5, 6})  # left_arm, right_arm, left_leg, right_leg, head_neck
_TORSO_ZONES = frozenset({2, 3})          # chest, back
_MAX_SLOTS = 100
_MIN_DENSE_CENTER_DIST = 0.45

_CHEST_POSITION_LABELS: tuple[str, ...] = (
    "Upper Left Chest",
    "Upper Right Chest",
    "Left Pectoral",
    "Right Pectoral",
    "Left Upper Ribs",
    "Right Upper Ribs",
    "Left Lower Oblique",
    "Right Lower Oblique",
    "Upper Left Bridge",
    "Upper Right Bridge",
    "Lower Left Bridge",
    "Lower Right Bridge",
    "Solar Plexus Seam",
    "Upper Center Chest",
    "Center Chest",
    "Center Stomach",
)

_BACK_POSITION_LABELS: tuple[str, ...] = (
    "Upper Left Back",
    "Upper Right Back",
    "Mid Left Back",
    "Mid Right Back",
    "Left Lower-Mid Back",
    "Right Lower-Mid Back",
    "Left Lower Back",
    "Right Lower Back",
    "Left Traps",
    "Right Traps",
    "Mid-Spine Bridge",
    "Upper Spine",
    "Center Backpiece",
    "Lower Center Back",
)

_LIMB_ARM_POSITIONS: tuple[tuple[str, str], ...] = (
    ("Shoulder 1", "Shoulder 1"),
    ("Shoulder 2", "Shoulder 2"),
    ("Shoulder 3", "Shoulder 3"),
    ("Upper Arm 1", "Upper Arm 1"),
    ("Upper Arm 2", "Upper Arm 2"),
    ("Upper Arm 3", "Upper Arm 3"),
    ("Mid Arm 1", "Mid Arm 1"),
    ("Mid Arm 2", "Mid Arm 2"),
    ("Mid Arm 3", "Mid Arm 3"),
    ("Upper Forearm 1", "Upper Forearm 1"),
    ("Upper Forearm 2", "Upper Forearm 2"),
    ("Upper Forearm 3", "Upper Forearm 3"),
    ("Lower Forearm 1", "Lower Forearm 1"),
    ("Lower Forearm 2", "Lower Forearm 2"),
    ("Wrist Outer", "Wrist Outer"),
)

_LIMB_LEG_POSITIONS: tuple[str, ...] = (
    "Upper Thigh Front",
    "Upper Thigh Outer",
    "Upper Thigh Inner",
    "Mid Thigh Outer",
    "Mid Thigh Inner-Back",
    "Mid Thigh Front-Inner",
    "Knee Front",
    "Knee Outer",
    "Knee Inner",
    "Upper Calf Outer",
    "Upper Calf Back",
    "Upper Shin Inner",
    "Ankle Front",
    "Ankle Outer",
    "Ankle Inner",
)

_NECK_POSITION_LABELS: tuple[str, ...] = (
    "Left Back Neck",
    "Left Side Neck",
    "Front Throat Collar",
    "Right Side Neck",
    "Right Back Neck",
)

_ASSET_LABELS: dict[int, str] = {
    3: "Bear",
    5: "Crow",
    7: "Pitbull",
    10: "Tarantula",
    11: "Wolf 1",
    12: "Wolf 2",
    19: "Celtic Knot",
    22: "Compass 1",
    24: "Day of the Dead",
    27: "Enso Circle",
    51: "Ouroboros Yin-Yang",
    56: "Playing Cards",
    60: "Skull Wings",
    61: "Spider Web",
    73: "Tribal 5",
    79: "Chrysanthemum Color",
    80: "Chrysanthemum",
    81: "Cobra 1 Color",
    82: "Cobra 1",
    85: "Dragon 1 Color",
    86: "Dragon 1",
    87: "Dragon 2 Color",
    88: "Dragon 2",
    91: "Dragon 4 Color",
    93: "Dragon Sleeve 1 Color",
    94: "Dragon Sleeve 1",
    95: "Eagle 1 Color",
    96: "Eagle 1",
    97: "Eagle & Arrows Color",
    98: "Eagle & Arrows",
    103: "Geisha 1 Color",
    107: "Girl 1 Color",
    108: "Girl 1",
    112: "Girl 3",
    114: "Girl 4",
    115: "Girl 5",
    116: "Girl 6",
    117: "Girl 7 Color",
    118: "Girl 7",
    125: "Hannya 1 Color",
    127: "Hannya 2 Color",
    128: "Hannya 2",
    131: "Hannya 4 Color",
    132: "Hannya 4",
    133: "Hannya 5",
    134: "Helm 1 Color",
    136: "Horseshoe 1 Color",
    138: "Japanese Demon 1 Color",
    139: "Japanese Demon 1",
    140: "Japanese Demon 2 Color",
    141: "Japanese Demon 2",
    142: "Japanese Demon 3 Color",
    143: "Japanese Demon 3",
    144: "Japanese Demon 4 Color",
    145: "Japanese Demon 4",
    146: "Japanese Demon 5 Color",
    147: "Japanese Demon 5",
    148: "Japanese Demon 6 Color",
    149: "Japanese Demon 6",
    151: "Leaves Moon",
    152: "Lion 1 Color",
    153: "Lion 1",
    154: "Mandala 1",
    156: "Oni 1 Color",
    158: "Oni 2 Color",
    160: "Oni 3 Color",
    162: "Oni 4",
    163: "Panther 1 Color",
    164: "Panther 1",
    169: "Peony Color",
    170: "Peony",
    173: "Rose 1 Color",
    174: "Rose 1",
    177: "Rose Heart Rope",
    178: "Sacred Geometry 1",
    180: "Sacred Geometry 3",
    185: "Skull Arrow Color",
    186: "Skull Arrow",
    187: "Skull Snake Tophat Color",
    188: "Skull Snake Tophat",
    191: "Snake 1 Color",
    192: "Snake 1",
    193: "Snake 2 Color",
    194: "Snake 2",
    195: "Snake Skull Book",
    198: "Spider 2 Color",
    199: "Spider 2",
    200: "Tengu 1",
    201: "Tengu 2",
    202: "Tiger 1 Color",
    203: "Tiger 1",
    204: "Tiger 2 Color",
    205: "Tiger 2",
    206: "Tiger 3 Color",
    207: "Tiger 3",
    208: "Tiger 4",
    210: "Wolf 1 Portrait",
    211: "Wolf 2 Color",
    212: "Wolf 2 Portrait",
    213: "Yamajijii Color",
    214: "Yamajijii",
    215: "American Graffiti",
    216: "Cali",
    221: "Girl 8",
    222: "Clown Nose",
    223: "Girl Reaper",
    224: "Girl Rose Bandana",
    225: "Praying Hands",
    226: "Drama Masks",
    228: "Peekaboo",
    229: "Reaper",
    231: "Skull Tophat 2",
    233: "Girl 9 Color",
    234: "Girl 9",
    235: "Girl 10 Color",
    236: "Girl 10",
    239: "Heart 2 Color",
    240: "Heart 2",
    241: "Peacock 1 Color",
    242: "Peacock 1",
    243: "Rose 3 Color",
    244: "Rose 3",
    245: "Rose 4 Color",
    246: "Rose 4",
    249: "Rose Flag Color",
    250: "Rose Flag",
    251: "Ship 2 Color",
    253: "Skull 1 Color",
    254: "Skull 1",
    255: "Snake 3 Color",
    256: "Snake 3",
    257: "Swallow 1 Color",
    259: "Thirteen Color",
    260: "Thirteen",
}


def resolve_tattoo_preset_scope(scope: str | None) -> str:
    """Normalize a preset scope alias to a canonical key in `TATTOO_PRESET_SCOPES`."""
    if scope is None:
        return "upper_body"
    normalized = str(scope).strip().lower().replace("-", "_").replace(" ", "_")
    if normalized in _SCOPE_ALIASES:
        return _SCOPE_ALIASES[normalized]
    valid = ", ".join(TATTOO_PRESET_SCOPES)
    raise ValueError(f"Unknown tattoo preset scope {scope!r}. Valid scopes: {valid}")


def _limb_scale(tid: int, base_scale: float, *, max_scale: float, slim_override: float | None = None) -> float:
    """Compensate arm/leg scale for narrow sleeve textures without distorting wide tiles."""
    if slim_override is not None:
        return slim_override
    u0, u1, _, _ = TATTOO_ALPHA_BBOXES[tid]
    width = u1 - u0
    if width < 0.72:
        return round(min(max_scale, base_scale * 0.90 / max(width, 0.45)), 2)
    return base_scale


def _build_bodysuit_tattoos(
    *,
    chest_ids: tuple[int, ...],
    back_ids: tuple[int, ...],
    left_arm_ids: tuple[int, ...],
    right_arm_ids: tuple[int, ...],
    neck_ids: tuple[int, ...],
    left_leg_ids: tuple[int, ...],
    right_leg_ids: tuple[int, ...],
    arm_scale: float = 0.54,
    leg_scale: float = 0.62,
    neck_scale: float = 0.25,
    flank_scale: float = 0.19,
    legacy_jp_grey: bool = False,
) -> tuple[dict[str, Any], ...]:
    """Assemble a 95-slot dense full-body layout (chest 16, back 14, arms 30, neck 5, legs 30)."""
    flank_x = 0.31 if legacy_jp_grey else 0.30
    chest_bridge_x_top = 0.15 if legacy_jp_grey else 0.14
    chest_bridge_s_top = 0.16 if legacy_jp_grey else 0.15
    chest_bridge_x_bot = 0.16 if legacy_jp_grey else 0.14
    chest_bridge_s_bot = 0.17 if legacy_jp_grey else 0.16
    hero3_y = 0.60 if legacy_jp_grey else 0.62
    back_traps_x = 0.15 if legacy_jp_grey else 0.14
    back_traps_s = 0.16 if legacy_jp_grey else 0.15

    chest_geom = (
        (-flank_x, -0.78, flank_scale, 0.0, "base"),
        (flank_x, -0.78, flank_scale, 0.0, "base"),
        (-flank_x, -0.26, flank_scale, 0.0, "base"),
        (flank_x, -0.26, flank_scale, 0.0, "base"),
        (-flank_x, 0.24, flank_scale, 0.0, "base"),
        (flank_x, 0.24, flank_scale, 0.0, "base"),
        (-flank_x, 0.72, round(flank_scale - 0.01, 2), 0.0, "base"),
        (flank_x, 0.72, round(flank_scale - 0.01, 2), 0.0, "base"),
        (-chest_bridge_x_top, -0.56, chest_bridge_s_top, 15.0, "base"),
        (chest_bridge_x_top, -0.56, chest_bridge_s_top, 345.0, "base"),
        (-chest_bridge_x_bot, 0.24, chest_bridge_s_bot, 345.0, "base"),
        (chest_bridge_x_bot, 0.24, chest_bridge_s_bot, 15.0, "base"),
        (0.00, 0.22, 0.14, 0.0, "base"),
        (0.00, -0.98, 0.20, 0.0, "hero"),
        (0.00, -0.18, 0.20, 0.0, "hero"),
        (0.00, hero3_y, 0.20, 0.0, "hero"),
    )
    back_geom = (
        (-flank_x, -0.76, flank_scale, 0.0, "base"),
        (flank_x, -0.76, flank_scale, 0.0, "base"),
        (-flank_x, -0.24, flank_scale, 0.0, "base"),
        (flank_x, -0.24, flank_scale, 0.0, "base"),
        (-flank_x, 0.26, flank_scale, 0.0, "base"),
        (flank_x, 0.26, flank_scale, 0.0, "base"),
        (-flank_x, 0.72, round(flank_scale - 0.01, 2), 0.0, "base"),
        (flank_x, 0.72, round(flank_scale - 0.01, 2), 0.0, "base"),
        (-back_traps_x, -0.76, back_traps_s, 0.0, "base"),
        (back_traps_x, -0.76, back_traps_s, 0.0, "base"),
        (0.00, 0.12, 0.16, 0.0, "base"),
        (0.00, -0.98, 0.12, 0.0, "hero"),
        (0.00, -0.22, 0.24, 0.0, "hero"),
        (0.00, 0.64, 0.19, 0.0, "hero"),
    )
    left_arm_xy = (
        (0.21, -0.78), (0.88, -0.78), (-0.46, -0.78),
        (0.54, -0.57), (-0.79, -0.57), (-0.13, -0.57),
        (0.21, -0.36), (0.88, -0.36), (-0.46, -0.36),
        (0.54, -0.15), (-0.79, -0.15), (-0.13, -0.15),
        (0.21, 0.06), (0.88, 0.06), (-0.46, 0.06),
    )
    right_arm_xy = (
        (0.13, -0.78), (0.80, -0.78), (-0.54, -0.78),
        (0.46, -0.57), (-0.87, -0.57), (-0.21, -0.57),
        (0.13, -0.36), (0.80, -0.36), (-0.54, -0.36),
        (0.46, -0.15), (-0.87, -0.15), (-0.21, -0.15),
        (0.13, 0.06), (0.80, 0.06), (-0.54, 0.06),
    )
    neck_geom = (
        (-0.80, 0.42, neck_scale),
        (-0.40, 0.40, round(neck_scale - 0.01, 2)),
        (0.00, 0.44, round(neck_scale - 0.03, 2)),
        (0.40, 0.40, round(neck_scale - 0.01, 2)),
        (0.80, 0.42, neck_scale),
    )
    leg_xy = (
        (0.00, -0.46), (0.67, -0.46), (-0.67, -0.46),
        (0.33, -0.19), (-1.00, -0.19), (-0.33, -0.19),
        (0.00, 0.08), (0.67, 0.08), (-0.67, 0.08),
        (0.33, 0.35), (-1.00, 0.35), (-0.33, 0.35),
        (0.00, 0.62), (0.67, 0.62), (-0.67, 0.62),
    )

    slots: list[dict[str, Any]] = []
    for tid, (x, y, s, rot, role), pos_lbl in zip(chest_ids, chest_geom, _CHEST_POSITION_LABELS):
        name = _ASSET_LABELS.get(tid, f"Tattoo {tid}")
        slots.append(
            {
                "zone": "chest",
                "tattoo_id": tid,
                "x": x,
                "y": y,
                "scale": s,
                "rotation": rot,
                "role": role,
                "label": f"{name} ({pos_lbl})",
            }
        )
    for tid, (x, y, s, rot, role), pos_lbl in zip(back_ids, back_geom, _BACK_POSITION_LABELS):
        name = _ASSET_LABELS.get(tid, f"Tattoo {tid}")
        slots.append(
            {
                "zone": "back",
                "tattoo_id": tid,
                "x": x,
                "y": y,
                "scale": s,
                "rotation": rot,
                "role": role,
                "label": f"{name} ({pos_lbl})",
            }
        )
    for zone_name, side_lbl, xy_list, id_list in (
        ("left_arm", "Left", left_arm_xy, left_arm_ids),
        ("right_arm", "Right", right_arm_xy, right_arm_ids),
    ):
        for tid, (x, y), (pos_lbl, _) in zip(id_list, xy_list, _LIMB_ARM_POSITIONS):
            override: float | None = None
            if legacy_jp_grey:
                if tid == 94:
                    override = 0.68
                elif zone_name == "left_arm" and tid == 207:
                    override = 0.58
                else:
                    override = arm_scale
            s = _limb_scale(tid, arm_scale, max_scale=0.68, slim_override=override)
            name = _ASSET_LABELS.get(tid, f"Tattoo {tid}")
            slots.append(
                {
                    "zone": zone_name,
                    "tattoo_id": tid,
                    "x": x,
                    "y": y,
                    "scale": s,
                    "rotation": 0.0,
                    "role": "base",
                    "label": f"{name} ({side_lbl} {pos_lbl})",
                }
            )
    for tid, (x, y, s), pos_lbl in zip(neck_ids, neck_geom, _NECK_POSITION_LABELS):
        name = _ASSET_LABELS.get(tid, f"Tattoo {tid}")
        slots.append(
            {
                "zone": "head_neck",
                "tattoo_id": tid,
                "x": x,
                "y": y,
                "scale": s,
                "rotation": 0.0,
                "role": "base",
                "label": f"{name} ({pos_lbl})",
            }
        )
    for zone_name, side_lbl, id_list in (
        ("left_leg", "Left", left_leg_ids),
        ("right_leg", "Right", right_leg_ids),
    ):
        for tid, (x, y), pos_lbl in zip(id_list, leg_xy, _LIMB_LEG_POSITIONS):
            s = _limb_scale(tid, leg_scale, max_scale=0.76)
            name = _ASSET_LABELS.get(tid, f"Tattoo {tid}")
            slots.append(
                {
                    "zone": zone_name,
                    "tattoo_id": tid,
                    "x": x,
                    "y": y,
                    "scale": s,
                    "rotation": 0.0,
                    "role": "base",
                    "label": f"{name} ({side_lbl} {pos_lbl})",
                }
            )
    return tuple(slots)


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
        "subtitle": "Dense Black & Grey Irezumi Bodysuit • Torso, Arms, Neck & Matching Legs",
        "accent": "#64748b",
        "style": "greyscale",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Hannya 2, Peony & Dragon 1 centerpieces over dense demon/snake/oni tapestry",
            "Full Back (14): Dragon 2, Japanese Demon 5 & Chrysanthemum over dense irezumi backpiece",
            "Dual Arm Sleeves (30): 5×3 brick-staggered seamless irezumi wrap (deltoid to wrist)",
            "Neck Collar (5): Continuous lower-neck irezumi wrap safely below jawline",
            "Leg Sleeves Scope (30): Mid-thigh to ankle dragon, hannya, peony & tiger full-leg coverage",
        ],
        "tattoos": _build_bodysuit_tattoos(
            chest_ids=(145, 149, 132, 147, 192, 162, 141, 214, 94, 94, 94, 94, 139, 128, 170, 86),
            back_ids=(149, 145, 139, 143, 203, 207, 192, 162, 132, 201, 141, 80, 88, 147),
            left_arm_ids=(149, 145, 132, 94, 147, 192, 139, 170, 162, 94, 143, 207, 141, 214, 94),
            right_arm_ids=(147, 132, 149, 145, 94, 201, 162, 192, 139, 143, 94, 170, 200, 141, 94),
            neck_ids=(145, 132, 170, 139, 149),
            left_leg_ids=(149, 145, 132, 94, 147, 192, 139, 170, 162, 203, 143, 207, 141, 214, 133),
            right_leg_ids=(147, 132, 149, 145, 94, 201, 162, 192, 139, 143, 207, 170, 200, 141, 214),
            arm_scale=0.54,
            leg_scale=0.60,
            neck_scale=0.25,
            flank_scale=0.19,
            legacy_jp_grey=True,
        ),
    },
    {
        "id": "japanese_irezumi_color",
        "name": "Japanese Irezumi (Full Color)",
        "subtitle": "Vivid Traditional Color Irezumi • Hannya, Dragons, Demons & Floral Tapestry",
        "accent": "#ef4444",
        "style": "color",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Hannya 2, Peony & Dragon 1 Color centerpieces over dense yakuza panels",
            "Full Back (14): Dragon 2, Japanese Demon 5 & Chrysanthemum Color full backpiece",
            "Dual Arm Sleeves (30): Seamless full-color dragon, demon, oni & tiger brick wrap",
            "Neck Collar (5): Peony Color throat center flanked by Demon & Hannya panels",
            "Leg Sleeves Scope (30): Matching full-color Japanese leg sleeves from mid-thigh to ankle",
        ],
        "tattoos": _build_bodysuit_tattoos(
            chest_ids=(144, 148, 131, 146, 191, 156, 140, 213, 93, 93, 93, 93, 138, 127, 169, 85),
            back_ids=(148, 144, 138, 142, 202, 206, 191, 158, 131, 91, 140, 79, 87, 146),
            left_arm_ids=(148, 144, 131, 93, 146, 191, 138, 169, 156, 93, 142, 206, 140, 213, 93),
            right_arm_ids=(146, 131, 148, 144, 93, 158, 160, 191, 138, 142, 93, 169, 103, 140, 93),
            neck_ids=(144, 131, 169, 138, 148),
            left_leg_ids=(148, 144, 131, 93, 146, 191, 138, 169, 156, 202, 142, 206, 140, 213, 125),
            right_leg_ids=(146, 131, 148, 144, 93, 158, 160, 191, 138, 142, 206, 169, 91, 140, 213),
            arm_scale=0.54,
            leg_scale=0.60,
            neck_scale=0.25,
            flank_scale=0.19,
        ),
    },
    {
        "id": "tribal_geometry_blackwork",
        "name": "Tribal & Sacred Geometry Blackwork",
        "subtitle": "Heavy Polynesian & Mandala Blackwork • Tribal 5, Celtic Knot & Sacred Geometry",
        "accent": "#0f766e",
        "style": "blackwork",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Tribal 5, Mandala 1 & Ouroboros centerpieces over Sacred Geometry tapestry",
            "Full Back (14): Oversized Mandala 1 backpiece anchored by Enso Circle & Sacred Geometry 3",
            "Dual Arm Sleeves (30): Thick-scaled Mandala, Celtic Knot, Tribal 5 & Compass blackwork bands",
            "Neck Collar (5): Solid blackwork Mandala & Tribal collar around the lower neck",
            "Leg Sleeves Scope (30): Bold geometric & tribal leg armor wrapping thigh, knee, calf & ankle",
        ],
        "tattoos": _build_bodysuit_tattoos(
            chest_ids=(154, 180, 19, 22, 51, 154, 180, 19, 178, 178, 178, 178, 154, 73, 154, 51),
            back_ids=(154, 180, 22, 19, 51, 154, 19, 180, 73, 73, 154, 27, 154, 180),
            left_arm_ids=(154, 180, 19, 73, 51, 22, 154, 180, 27, 178, 19, 151, 154, 73, 22),
            right_arm_ids=(180, 19, 154, 51, 73, 22, 27, 180, 154, 19, 178, 151, 73, 154, 51),
            neck_ids=(154, 180, 73, 180, 154),
            left_leg_ids=(154, 180, 19, 73, 51, 22, 154, 180, 27, 178, 19, 151, 154, 73, 22),
            right_leg_ids=(180, 19, 154, 51, 73, 22, 27, 180, 154, 19, 178, 151, 73, 154, 51),
            arm_scale=0.64,
            leg_scale=0.70,
            neck_scale=0.29,
            flank_scale=0.20,
        ),
    },
    {
        "id": "chicano_street_greyscale",
        "name": "Chicano / West Coast Street (Black & Grey)",
        "subtitle": "LA Fine-Line Streetwear Ink • Graffiti, Clown Nose, Day of the Dead & Roses",
        "accent": "#94a3b8",
        "style": "greyscale",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Drama Masks, Day of the Dead & Rose Heart Rope over Chicano portrait panels",
            "Full Back (14): American Graffiti centerpiece framed by Praying Hands, Bandana Girl & Roses",
            "Dual Arm Sleeves (30): Seamless West Coast sleeves mixing portraits, roses, Cali script & cards",
            "Neck Collar (5): Fine-line graffiti, masks & rose throat piece below jawline",
            "Leg Sleeves Scope (30): Full black & grey street collage from thigh to ankle",
        ],
        "tattoos": _build_bodysuit_tattoos(
            chest_ids=(215, 108, 116, 222, 118, 228, 236, 246, 224, 225, 221, 216, 174, 226, 24, 177),
            back_ids=(108, 116, 222, 228, 115, 234, 246, 240, 174, 244, 177, 225, 215, 224),
            left_arm_ids=(215, 108, 222, 116, 228, 177, 24, 236, 246, 224, 118, 226, 244, 56, 216),
            right_arm_ids=(116, 215, 108, 222, 177, 228, 236, 24, 115, 226, 246, 234, 250, 225, 221),
            neck_ids=(215, 226, 174, 246, 108),
            left_leg_ids=(215, 108, 222, 116, 228, 177, 24, 236, 246, 118, 224, 226, 244, 114, 56),
            right_leg_ids=(116, 215, 108, 222, 177, 228, 236, 24, 115, 226, 246, 234, 250, 112, 240),
            arm_scale=0.56,
            leg_scale=0.62,
            neck_scale=0.27,
            flank_scale=0.19,
        ),
    },
    {
        "id": "predator_beast_greyscale",
        "name": "Predator / Wild Beast (Greyscale)",
        "subtitle": "Apex Black & Grey Fauna • Lion, Panther, Tigers, Wolves & Coiled Serpents",
        "accent": "#475569",
        "style": "greyscale",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Eagle & Arrows, Lion 1 & Tiger 3 centerpieces over panther & wolf tapestry",
            "Full Back (14): Giant Panther 1 backpiece with Eagle 1 traps and Wolf 2 lower back",
            "Dual Arm Sleeves (30): Predator sleeves packing tiger, snake, pitbull, bear & cobra panels",
            "Neck Collar (5): High-contrast predator collar (Panther, Snake, Eagle, Tiger, Lion)",
            "Leg Sleeves Scope (30): Dense black & grey apex predator collage on both legs",
        ],
        "tattoos": _build_bodysuit_tattoos(
            chest_ids=(164, 192, 203, 207, 210, 212, 11, 7, 194, 194, 205, 208, 242, 98, 153, 207),
            back_ids=(192, 203, 153, 207, 212, 11, 7, 256, 98, 242, 194, 96, 164, 210),
            left_arm_ids=(164, 192, 153, 207, 210, 203, 194, 98, 212, 205, 11, 242, 7, 256, 82),
            right_arm_ids=(153, 164, 192, 210, 207, 203, 98, 194, 212, 11, 205, 7, 242, 208, 3),
            neck_ids=(164, 192, 98, 203, 153),
            left_leg_ids=(164, 192, 153, 207, 210, 203, 194, 98, 212, 205, 11, 242, 7, 256, 12),
            right_leg_ids=(153, 164, 192, 210, 207, 203, 98, 194, 212, 11, 205, 7, 242, 208, 10),
            arm_scale=0.58,
            leg_scale=0.65,
            neck_scale=0.26,
            flank_scale=0.19,
        ),
    },
    {
        "id": "predator_beast_color",
        "name": "Predator / Wild Beast (Full Color)",
        "subtitle": "Vibrant Full-Color Apex Fauna • Colored Panther, Lion, Tigers, Dragons & Snakes",
        "accent": "#d97706",
        "style": "color",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Colored Eagle & Arrows, Lion 1 & Tiger 3 centerpieces over vivid beast panels",
            "Full Back (14): Bold Panther 1 Color centerpiece anchored by Eagle 1 & Wolf 2 Color",
            "Dual Arm Sleeves (30): High-visibility court sleeves mixing tigers, snakes, spiders & peacocks",
            "Neck Collar (5): Saturated color beast collar visible above the jersey neckline",
            "Leg Sleeves Scope (30): Full-color wild beast sleeves covering thigh, knee & calf",
        ],
        "tattoos": _build_bodysuit_tattoos(
            chest_ids=(163, 191, 202, 206, 211, 241, 198, 255, 193, 193, 204, 81, 91, 97, 152, 206),
            back_ids=(191, 202, 152, 206, 211, 241, 198, 255, 97, 91, 193, 95, 163, 211),
            left_arm_ids=(163, 191, 152, 206, 211, 202, 193, 97, 241, 204, 198, 255, 91, 81, 95),
            right_arm_ids=(152, 163, 191, 211, 206, 202, 97, 193, 241, 198, 204, 91, 255, 95, 81),
            neck_ids=(163, 191, 97, 202, 152),
            left_leg_ids=(163, 191, 152, 206, 211, 202, 193, 97, 241, 204, 198, 255, 91, 81, 95),
            right_leg_ids=(152, 163, 191, 211, 206, 202, 97, 193, 241, 198, 204, 91, 255, 95, 81),
            arm_scale=0.58,
            leg_scale=0.65,
            neck_scale=0.26,
            flank_scale=0.19,
        ),
    },
    {
        "id": "dark_gothic_greyscale",
        "name": "Dark Gothic / Skull & Reaper (Black & Grey)",
        "subtitle": "Heavy Dark Ink Tapestry • Reaper, Skulls, Spider Webs, Serpents & Thirteen",
        "accent": "#7c3aed",
        "style": "greyscale",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Skull Wings, Reaper & Skull Arrow heroes over spider-web & skull panels",
            "Full Back (14): Giant Skull 1 backpiece crowned by Thirteen & Girl Reaper lower back",
            "Dual Arm Sleeves (30): Seamless gothic sleeves with skulls, snakes, cobwebs & tarantulas",
            "Neck Collar (5): Dark web, snake & Thirteen throat motif cleanly below the jawline",
            "Leg Sleeves Scope (30): Heavy black-ink skull, reaper & arachnid full-leg collage",
        ],
        "tattoos": _build_bodysuit_tattoos(
            chest_ids=(192, 254, 61, 231, 188, 195, 199, 256, 194, 194, 223, 82, 260, 60, 229, 186),
            back_ids=(61, 192, 186, 231, 188, 195, 199, 256, 60, 229, 194, 260, 254, 223),
            left_arm_ids=(192, 254, 61, 229, 186, 194, 231, 60, 188, 223, 195, 260, 199, 256, 10),
            right_arm_ids=(254, 61, 192, 186, 229, 194, 60, 231, 195, 188, 223, 199, 260, 256, 82),
            neck_ids=(61, 192, 260, 254, 61),
            left_leg_ids=(192, 254, 61, 229, 186, 194, 231, 60, 188, 223, 195, 260, 199, 256, 10),
            right_leg_ids=(254, 61, 192, 186, 229, 194, 60, 231, 195, 188, 223, 199, 260, 256, 5),
            arm_scale=0.58,
            leg_scale=0.65,
            neck_scale=0.28,
            flank_scale=0.19,
        ),
    },
    {
        "id": "american_traditional_color",
        "name": "American Traditional / Old School (Color)",
        "subtitle": "Vibrant Vintage Flash Patchwork • Tall Ship, Swallows, Hearts, Roses & Skulls",
        "accent": "#2563eb",
        "style": "color",
        "layout": "dense",
        "highlights": [
            "Chest & Stomach (16): Eagle & Arrows, Ship 2 & Heart 2 Color centerpieces over bold old-school flash",
            "Full Back (14): Giant Horseshoe 1 & Helm 1 Color framed by Swallows, Panther & Skulls",
            "Dual Arm Sleeves (30): Dense sailor/traditional flash patchwork popping sharply in jersey views",
            "Neck Collar (5): Lucky Thirteen, Roses, Horseshoe & Panther Color throat band",
            "Leg Sleeves Scope (30): Full vintage color flash collage from thigh to ankle",
        ],
        "tattoos": _build_bodysuit_tattoos(
            chest_ids=(136, 163, 191, 253, 134, 245, 233, 235, 185, 187, 249, 173, 243, 97, 251, 239),
            back_ids=(163, 191, 253, 134, 245, 251, 241, 239, 97, 249, 185, 257, 136, 134),
            left_arm_ids=(136, 163, 253, 191, 239, 134, 251, 245, 185, 97, 241, 187, 249, 259, 243),
            right_arm_ids=(163, 253, 136, 239, 191, 251, 134, 185, 245, 241, 97, 249, 187, 173, 259),
            neck_ids=(136, 245, 259, 173, 163),
            left_leg_ids=(136, 163, 253, 191, 239, 134, 251, 245, 185, 97, 241, 187, 249, 259, 107),
            right_leg_ids=(163, 253, 136, 239, 191, 251, 134, 185, 245, 241, 97, 249, 187, 117, 259),
            arm_scale=0.56,
            leg_scale=0.62,
            neck_scale=0.27,
            flank_scale=0.19,
        ),
    },
)


def _enrich_preset(raw: dict[str, Any], *, scope: str = "upper_body") -> dict[str, Any]:
    """Return a deep copy of a preset filtered to `scope` and enriched with scope metadata."""
    resolved_scope = resolve_tattoo_preset_scope(scope)
    allowed_zones = set(TATTOO_PRESET_SCOPES[resolved_scope]["zones"])
    copy = deepcopy(raw)
    all_tattoos = list(copy.get("tattoos", ()))
    scopes = {
        scope_key: sum(
            1
            for entry in all_tattoos
            if TATTOO_ZONES[resolve_tattoo_zone(entry["zone"])] in scope_def["zones"]
        )
        for scope_key, scope_def in TATTOO_PRESET_SCOPES.items()
    }
    tattoos = [
        entry
        for entry in all_tattoos
        if TATTOO_ZONES[resolve_tattoo_zone(entry["zone"])] in allowed_zones
    ]
    copy["tattoos"] = tattoos
    copy["slot_count"] = len(tattoos)
    copy["zones"] = list(dict.fromkeys(TATTOO_ZONES[resolve_tattoo_zone(t["zone"])] for t in tattoos))
    copy["scope"] = resolved_scope
    copy["scope_label"] = TATTOO_PRESET_SCOPES[resolved_scope]["label"]
    copy["scopes"] = scopes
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
    """Validate every built-in tattoo preset in `TATTOO_PRESETS` and confirm alpha bbox coverage."""
    for preset in TATTOO_PRESETS:
        validate_tattoo_preset(preset)
        preset_id = str(preset.get("id", "<unnamed>"))
        for idx, entry in enumerate(preset["tattoos"]):
            tid = int(entry["tattoo_id"])
            if tid not in TATTOO_ALPHA_BBOXES:
                raise ValueError(
                    f"Preset {preset_id!r} slot {idx} tattoo_id={tid} missing from TATTOO_ALPHA_BBOXES"
                )


def list_tattoo_presets(*, scope: str = "upper_body") -> list[dict[str, Any]]:
    """Return deep copies of all built-in tattoo presets for the requested body `scope`."""
    resolved_scope = resolve_tattoo_preset_scope(scope)
    return [_enrich_preset(p, scope=resolved_scope) for p in TATTOO_PRESETS]


def get_tattoo_preset(preset_id: str, *, scope: str = "upper_body") -> dict[str, Any]:
    """Look up a built-in tattoo preset by ID and `scope`, or raise ValueError."""
    resolved_scope = resolve_tattoo_preset_scope(scope)
    token = str(preset_id or "").strip().lower()
    if not token:
        raise ValueError("Missing required tattoo preset ID")
    for preset in TATTOO_PRESETS:
        if preset["id"].lower() == token:
            return _enrich_preset(preset, scope=resolved_scope)
    valid = ", ".join(p["id"] for p in TATTOO_PRESETS)
    raise ValueError(f"Unknown tattoo preset {preset_id!r}. Valid presets: {valid}")


def apply_tattoo_preset(
    client: Any,
    preset_id: str,
    *,
    clear_existing: bool | None = None,
    scope: str = "upper_body",
) -> dict[str, Any]:
    """Apply a built-in tattoo preset scope to the active MyPLAYER via atomic IPC commands."""
    resolved_scope = resolve_tattoo_preset_scope(scope)
    preset = get_tattoo_preset(preset_id, scope=resolved_scope)
    should_clear = (
        bool(TATTOO_PRESET_SCOPES[resolved_scope]["default_clear_existing"])
        if clear_existing is None
        else bool(clear_existing)
    )
    cleared_count = 0
    if should_clear:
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
        "scope": resolved_scope,
        "scope_label": TATTOO_PRESET_SCOPES[resolved_scope]["label"],
        "applied_tattoos": applied,
        "cleared": cleared_count,
    }
