"""Catalog resolver for NBA 2K17 shoes, animations, accessories, and tattoos."""

from __future__ import annotations

import io
import json
from pathlib import Path
import re
import struct
from typing import Any
import zipfile

from mod_cli.ipc_client import _atomic_write_json, _read_json_dict

DEFAULT_GAME_DIR = Path(__file__).resolve().parent.parent / "NBA 2K17"
DEFAULT_IPC_DIR = DEFAULT_GAME_DIR / "mod_ipc"
DEFAULT_CACHE_PATH = DEFAULT_IPC_DIR / "catalog_cache.json"
DEFAULT_EXE_BAK_PATH = DEFAULT_GAME_DIR / "NBA2K17.exe.bak"
DEFAULT_PRESETS_DIR = DEFAULT_IPC_DIR / "presets"

ANIMATION_SLOT_LABELS: dict[str, str] = {
    "shot_timing": "Release Timing",
    "shot_release": "Shooting Form",
    "shot_jumper": "Shot Base",
    "shot_contested": "Contested",
    "free_throw": "Free Throw",
    "shot_dribble_pullup": "Dribble Pull-Up",
    "shot_spin": "Spin Jumper",
    "shot_side_hop": "Hop Jumper",
    "rhythm_dribble": "Rhythm Dribbles",
    "iso_sizeup": "Basic Size-ups",
    "iso_sizeup_hes": "Hes/Inside Out Size-up Combos",
    "iso_sizeup_bhb": "Behind the Back Size-up Combos",
    "iso_sizeup_cross": "Crossover Size-up Combos",
    "iso_sizeup_tween": "Between Legs Size-up Combos",
    "iso_crossover": "ISO Crossovers",
    "iso_behindback": "ISO Behind the Backs",
    "iso_spin": "ISO Spins",
    "iso_hesitation": "ISO Hesitations",
    "post_roll": "Post Fade",
    "post_hook": "Post Hook",
    "post_1step_pullup": "Post Hop Shot",
    "post_shimmy_shot": "Post Shimmy Shot",
    "post_protect_jumper": "Post Protect Shot",
    "layup": "Layup Package",
    "dunk_1": "Go-To Dunk Package",
    **{f"dunk_{i}": f"Dunk Package {i}" for i in range(2, 16)},
    "contact_dunk_1": "Contact Dunks 1",
    "contact_dunk_2": "Contact Dunks 2",
    "contact_dunk_3": "Contact Dunks 3",
    "contact_dunk_bigman": "Bigman Contact Dunks",
    "alley_oop_pro": "Pro Alley-Oop",
    "alley_oop_elite": "Elite Alley-Oop",
    "pregame_intro_1": "Pre-Game 1",
    "pregame_intro_2": "Pre-Game 2",
    "jumpball_stand": "Jumpball Stand",
    "best_hand": "Dunk Emotion",
    "best_dunk_hand": "Chew Gum",
    **{f"park_dunk_{i}": f"Park Dunks ({i})" for i in range(1, 8)},
    "park_alley_oop_1": "Park Alley-Oop 1",
    "park_alley_oop_2": "Park Alley-Oop 2",
    "park_alley_oop_3": "Park Alley-Oop 3",
    **{f"flashy_pass_{i}": f"Flashy Passes ({i})" for i in range(1, 8)},
    "park_walk": "Walking Around",
    "park_jog": "Jogging Around",
    "park_flop": "Flop",
    "jumpshot_landing": "Jumpshot Landings",
    **{f"park_idle_{i}": f"Standing Around ({i})" for i in range(1, 5)},
    **{f"postgame_celeb_{i}": f"Post-Game Celebrations ({i})" for i in range(1, 5)},
}

ANIMATION_SLOTS: tuple[dict[str, Any], ...] = (
    # jumpshot (4)
    {"name": "shot_timing", "category": "jumpshot", "max": 4},
    {"name": "shot_release", "category": "jumpshot", "max": 218},
    {"name": "shot_jumper", "category": "jumpshot", "max": 194},
    {"name": "shot_contested", "category": "jumpshot", "max": 3},
    # freethrow (1)
    {"name": "free_throw", "category": "freethrow", "max": 153},
    # dribble (13)
    {"name": "shot_dribble_pullup", "category": "dribble", "max": 48},
    {"name": "shot_spin", "category": "dribble", "max": 21},
    {"name": "shot_side_hop", "category": "dribble", "max": 32},
    {"name": "rhythm_dribble", "category": "dribble", "max": 38},
    {"name": "iso_sizeup", "category": "dribble", "max": 11},
    {"name": "iso_sizeup_hes", "category": "dribble", "max": 16},
    {"name": "iso_sizeup_bhb", "category": "dribble", "max": 12},
    {"name": "iso_sizeup_cross", "category": "dribble", "max": 25},
    {"name": "iso_sizeup_tween", "category": "dribble", "max": 24},
    {"name": "iso_crossover", "category": "dribble", "max": 14},
    {"name": "iso_behindback", "category": "dribble", "max": 11},
    {"name": "iso_spin", "category": "dribble", "max": 16},
    {"name": "iso_hesitation", "category": "dribble", "max": 11},
    # post (5)
    {"name": "post_roll", "category": "post", "max": 18},
    {"name": "post_hook", "category": "post", "max": 14},
    {"name": "post_1step_pullup", "category": "post", "max": 9},
    {"name": "post_shimmy_shot", "category": "post", "max": 15},
    {"name": "post_protect_jumper", "category": "post", "max": 2},
    # layup (1)
    {"name": "layup", "category": "layup", "max": 21},
    # dunk (21)
    *({"name": f"dunk_{i}", "category": "dunk", "max": 92} for i in range(1, 16)),
    {"name": "contact_dunk_1", "category": "dunk", "max": 1},
    {"name": "contact_dunk_2", "category": "dunk", "max": 1},
    {"name": "contact_dunk_3", "category": "dunk", "max": 1},
    {"name": "contact_dunk_bigman", "category": "dunk", "max": 1},
    {"name": "alley_oop_pro", "category": "dunk", "max": 1},
    {"name": "alley_oop_elite", "category": "dunk", "max": 1},
    # intro (5)
    {"name": "pregame_intro_1", "category": "intro", "max": 81},
    {"name": "pregame_intro_2", "category": "intro", "max": 81},
    {"name": "jumpball_stand", "category": "intro", "max": 30},
    {"name": "best_hand", "category": "intro", "max": 1},
    {"name": "best_dunk_hand", "category": "intro", "max": 1},
    # park_dunk (10)
    *({"name": f"park_dunk_{i}", "category": "park_dunk", "max": 92} for i in range(1, 8)),
    {"name": "park_alley_oop_1", "category": "park_dunk", "max": 1},
    {"name": "park_alley_oop_2", "category": "park_dunk", "max": 1},
    {"name": "park_alley_oop_3", "category": "park_dunk", "max": 1},
    # park (15)
    *({"name": f"flashy_pass_{i}", "category": "park", "max": 7} for i in range(1, 8)),
    {"name": "park_walk", "category": "park", "max": 101},
    {"name": "park_jog", "category": "park", "max": 45},
    {"name": "park_flop", "category": "park", "max": 20},
    {"name": "jumpshot_landing", "category": "park", "max": 28},
    *({"name": f"park_idle_{i}", "category": "park", "max": 81} for i in range(1, 5)),
    # celebration (4)
    *({"name": f"postgame_celeb_{i}", "category": "celebration", "max": 362} for i in range(1, 5)),
)

_ANIMATION_SLOT_MAP: dict[str, dict[str, Any]] = {
    slot["name"]: slot for slot in ANIMATION_SLOTS
}
for _slot in ANIMATION_SLOTS:
    _slot["label"] = ANIMATION_SLOT_LABELS.get(_slot["name"], _slot["name"])

ANIMATION_CATEGORIES: tuple[str, ...] = tuple(
    dict.fromkeys(slot["category"] for slot in ANIMATION_SLOTS)
)


def list_animation_slots(category: str | None = None) -> list[dict[str, Any]]:
    """Return animation slot definitions, optionally filtered by category."""
    if category is None or not str(category).strip():
        return [dict(slot) for slot in ANIMATION_SLOTS]
    cat = str(category).strip().lower()
    if cat not in ANIMATION_CATEGORIES:
        valid = ", ".join(ANIMATION_CATEGORIES)
        raise ValueError(f"Unknown animation category {category!r}. Valid categories: {valid}")
    return [dict(slot) for slot in ANIMATION_SLOTS if slot["category"] == cat]


def get_animation_slot(slot: str) -> dict[str, Any]:
    """Look up a single animation slot definition by exact name."""
    name = str(slot).strip()
    if name not in _ANIMATION_SLOT_MAP:
        raise ValueError(f"Unknown animation slot {slot!r}")
    return dict(_ANIMATION_SLOT_MAP[name])


def _validate_slot_int_value(slot_def: dict[str, Any], value: int | str) -> tuple[str, int]:
    """Validate an integer slot value against a slot definition's [0, max] bound."""
    if isinstance(value, bool):
        raise ValueError(f"Invalid value {value!r} for slot {slot_def['name']!r}: expected integer")
    try:
        int_val = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Invalid value {value!r} for slot {slot_def['name']!r}: expected integer"
        ) from exc
    max_val = int(slot_def["max"])
    if int_val < 0 or int_val > max_val:
        raise ValueError(
            f"Value {int_val} out of range for {slot_def['name']!r} (valid: 0..{max_val})"
        )
    return slot_def["name"], int_val


def validate_animation_slot_value(slot: str, value: int | str) -> tuple[str, int]:
    """Validate an animation slot name and integer value against its [0, max] bound."""
    return _validate_slot_int_value(get_animation_slot(slot), value)


ACCESSORY_SLOTS: tuple[dict[str, Any], ...] = (
    # 19 accessory slots from g_acc_slots in mod_accessories_shoes.c
    {"name": "headband", "category": "accessory", "max": 1},
    {"name": "undershirt", "category": "accessory", "max": 3},
    {"name": "arm_sleeve_left", "category": "accessory", "max": 6},
    {"name": "elbow_pad_left", "category": "accessory", "max": 7},
    {"name": "wristband_left", "category": "accessory", "max": 9},
    {"name": "finger_strap_left", "category": "accessory", "max": 5},
    {"name": "arm_sleeve_right", "category": "accessory", "max": 6},
    {"name": "elbow_pad_right", "category": "accessory", "max": 7},
    {"name": "wristband_right", "category": "accessory", "max": 9},
    {"name": "finger_strap_right", "category": "accessory", "max": 5},
    {"name": "socks_home", "category": "accessory", "max": 7},
    {"name": "socks_away", "category": "accessory", "max": 7},
    {"name": "compression_pants", "category": "accessory", "max": 2},
    {"name": "calf_sleeve_left", "category": "accessory", "max": 7},
    {"name": "knee_pad_left", "category": "accessory", "max": 5},
    {"name": "ankle_brace_left", "category": "accessory", "max": 2},
    {"name": "calf_sleeve_right", "category": "accessory", "max": 7},
    {"name": "knee_pad_right", "category": "accessory", "max": 5},
    {"name": "ankle_brace_right", "category": "accessory", "max": 2},
    # 32 color slots from g_acc_colors in mod_accessories_shoes.c
    *(
        {"name": f"color_{idx}_{side}", "category": "color", "max": 3}
        for idx in range(16)
        for side in ("home", "away")
    ),
)

ACCESSORY_SLOT_LABELS: dict[str, str] = {
    "headband": "Headband",
    "undershirt": "Undershirt",
    "arm_sleeve_left": "Left Arm Sleeve",
    "elbow_pad_left": "Left Elbow Pad",
    "wristband_left": "Left Wristband",
    "finger_strap_left": "Left Finger Strap",
    "arm_sleeve_right": "Right Arm Sleeve",
    "elbow_pad_right": "Right Elbow Pad",
    "wristband_right": "Right Wristband",
    "finger_strap_right": "Right Finger Strap",
    "socks_home": "Home Socks",
    "socks_away": "Away Socks",
    "compression_pants": "Compression Pants",
    "calf_sleeve_left": "Left Calf Sleeve",
    "knee_pad_left": "Left Knee Pad",
    "ankle_brace_left": "Left Ankle Brace",
    "calf_sleeve_right": "Right Calf Sleeve",
    "knee_pad_right": "Right Knee Pad",
    "ankle_brace_right": "Right Ankle Brace",
    "color_0_home": "Left Arm Item (Home Color)",
    "color_0_away": "Left Arm Item (Away Color)",
    "color_1_home": "Left Elbow Item (Home Color)",
    "color_1_away": "Left Elbow Item (Away Color)",
    "color_2_home": "Left Wrist Item (Home Color)",
    "color_2_away": "Left Wrist Item (Away Color)",
    "color_3_home": "Left Finger Item (Home Color)",
    "color_3_away": "Left Finger Item (Away Color)",
    "color_4_home": "Right Arm Item (Home Color)",
    "color_4_away": "Right Arm Item (Away Color)",
    "color_5_home": "Right Elbow Item (Home Color)",
    "color_5_away": "Right Elbow Item (Away Color)",
    "color_6_home": "Right Wrist Item (Home Color)",
    "color_6_away": "Right Wrist Item (Away Color)",
    "color_7_home": "Right Finger Item (Home Color)",
    "color_7_away": "Right Finger Item (Away Color)",
    "color_8_home": "Left Leg Item (Home Color)",
    "color_8_away": "Left Leg Item (Away Color)",
    "color_9_home": "Left Knee Item (Home Color)",
    "color_9_away": "Left Knee Item (Away Color)",
    "color_10_home": "Left Ankle Item (Home Color)",
    "color_10_away": "Left Ankle Item (Away Color)",
    "color_11_home": "Right Leg Item (Home Color)",
    "color_11_away": "Right Leg Item (Away Color)",
    "color_12_home": "Right Knee Item (Home Color)",
    "color_12_away": "Right Knee Item (Away Color)",
    "color_13_home": "Right Ankle Item (Home Color)",
    "color_13_away": "Right Ankle Item (Away Color)",
    "color_14_home": "Undershirt (Home Color)",
    "color_14_away": "Undershirt (Away Color)",
    "color_15_home": "Shorts (Home Color)",
    "color_15_away": "Shorts (Away Color)",
}

_ACCESSORY_SLOT_MAP: dict[str, dict[str, Any]] = {
    slot["name"]: slot for slot in ACCESSORY_SLOTS
}
for _slot in ACCESSORY_SLOTS:
    _slot["label"] = ACCESSORY_SLOT_LABELS.get(_slot["name"], _slot["name"])

ACCESSORY_CATEGORIES: tuple[str, ...] = tuple(
    dict.fromkeys(slot["category"] for slot in ACCESSORY_SLOTS)
)


def list_accessory_slots(category: str | None = None) -> list[dict[str, Any]]:
    """Return accessory and color slot definitions, optionally filtered by category."""
    if category is None or not str(category).strip():
        return [dict(slot) for slot in ACCESSORY_SLOTS]
    cat = str(category).strip().lower()
    if cat not in ACCESSORY_CATEGORIES:
        valid = ", ".join(ACCESSORY_CATEGORIES)
        raise ValueError(f"Unknown accessory category {category!r}. Valid categories: {valid}")
    return [dict(slot) for slot in ACCESSORY_SLOTS if slot["category"] == cat]


def get_accessory_slot(slot: str) -> dict[str, Any]:
    """Look up a single accessory or color slot definition by exact name."""
    name = str(slot).strip()
    if name not in _ACCESSORY_SLOT_MAP:
        raise ValueError(f"Unknown accessory slot {slot!r}")
    return dict(_ACCESSORY_SLOT_MAP[name])


def validate_accessory_slot_value(slot: str, value: int | str) -> tuple[str, int]:
    """Validate an accessory or color slot name and integer value against its [0, max] bound."""
    return _validate_slot_int_value(get_accessory_slot(slot), value)


MAX_SHOE_ID = 0x3FFF  # 16383, matching shoe_handle_set in mod_accessories_shoes.c


def _extract_item_id(item: dict[str, Any]) -> int:
    """Extract integer item ID from catalog entry (`id`, `shoe_id`, or `tattoo_id`)."""
    for key in ("id", "shoe_id", "tattoo_id"):
        if key in item and item[key] is not None and not isinstance(item[key], bool):
            return int(item[key])
    raise ValueError(f"Catalog item is missing an integer id: {item!r}")


def validate_shoe_id(shoe_id: int | str) -> int:
    """Validate that a shoe ID is an integer within [0, 16383]."""
    if isinstance(shoe_id, bool):
        raise ValueError(f"Invalid shoe ID {shoe_id!r}: expected integer")
    try:
        int_val = int(shoe_id, 0) if isinstance(shoe_id, str) else int(shoe_id)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid shoe ID {shoe_id!r}: expected integer") from exc
    if int_val < 0 or int_val > MAX_SHOE_ID:
        raise ValueError(f"Shoe ID {int_val} out of range (valid: 0..{MAX_SHOE_ID})")
    return int_val


def validate_preset_name(name: str) -> str:
    """Validate a preset name, rejecting empty names and path traversal characters."""
    if not isinstance(name, str) or not name or not name.strip():
        raise ValueError(f"Invalid preset name: {name!r}")
    if ".." in name or "/" in name or "\\" in name or "\x00" in name:
        raise ValueError(f"Invalid preset name: {name!r}")
    stem = name[:-5] if name.endswith(".json") else name
    if not stem or stem in {".", ".."} or stem.startswith(".") or stem != stem.strip():
        raise ValueError(f"Invalid preset name: {name!r}")
    return stem


def save_preset(
    name: str,
    data: dict[str, Any],
    presets_dir: Path | str = DEFAULT_PRESETS_DIR,
) -> Path:
    """Save preset data atomically to <presets_dir>/<name>.json."""
    if not isinstance(data, dict):
        raise TypeError(f"Preset data must be a dict, got {type(data).__name__}")
    stem = validate_preset_name(name)
    preset_path = Path(presets_dir) / f"{stem}.json"
    _atomic_write_json(preset_path, dict(data))
    return preset_path


def load_preset(
    name: str,
    presets_dir: Path | str = DEFAULT_PRESETS_DIR,
) -> dict[str, Any]:
    """Load preset data from <presets_dir>/<name>.json."""
    stem = validate_preset_name(name)
    preset_path = Path(presets_dir) / f"{stem}.json"
    return _read_json_dict(preset_path)


def list_presets(presets_dir: Path | str = DEFAULT_PRESETS_DIR) -> list[str]:
    """Return sorted preset names (without .json suffix) in <presets_dir>."""
    directory = Path(presets_dir)
    if not directory.is_dir():
        return []
    return sorted(
        entry.stem for entry in directory.glob("*.json") if entry.is_file()
    )


_TATTOO_UTF16_RE = re.compile(
    rb"p\x00c\x00r\x00e\x00a\x00t\x00e\x00/\x00t\x00a\x00t\x00t\x00a\x00t\x00t\x00o\x00o\x00_\x00(?:[\x20-\x7e]\x00){1,120}\.\x00i\x00f\x00f\x00"
)


TATTOO_ZONES: dict[int, str] = {
    0: "left_arm",
    1: "right_arm",
    2: "chest",
    3: "back",
    4: "left_leg",
    5: "right_leg",
    6: "head_neck",
}

_TATTOO_ZONE_ALIASES: dict[str, int] = {
    "left_arm": 0,
    "l_arm": 0,
    "larm": 0,
    "leftarm": 0,
    "right_arm": 1,
    "r_arm": 1,
    "rarm": 1,
    "rightarm": 1,
    "chest": 2,
    "back": 3,
    "left_leg": 4,
    "l_leg": 4,
    "lleg": 4,
    "leftleg": 4,
    "right_leg": 5,
    "r_leg": 5,
    "rleg": 5,
    "rightleg": 5,
    "head_neck": 6,
    "head": 6,
    "neck": 6,
    "headneck": 6,
}

TATTOO_MIN_ID = 1
TATTOO_MAX_ID = 1163


def resolve_tattoo_zone(zone: int | str) -> int:
    """Resolve a tattoo zone (0..6 or named alias) to an integer zone ID in [0, 6]."""
    if isinstance(zone, bool):
        raise ValueError(f"Invalid tattoo zone {zone!r}: expected 0..6 or zone name")
    if isinstance(zone, int):
        if 0 <= zone <= 6:
            return zone
        raise ValueError(f"Tattoo zone {zone} out of range (valid: 0..6)")

    token = str(zone).strip()
    if not token:
        raise ValueError("Tattoo zone cannot be empty")
    try:
        int_val = int(token, 0)
    except ValueError:
        int_val = None
    if int_val is not None:
        if 0 <= int_val <= 6:
            return int_val
        raise ValueError(f"Tattoo zone {int_val} out of range (valid: 0..6)")

    normalized = re.sub(r"[\s\-/]+", "_", token.lower()).strip("_")
    if normalized in _TATTOO_ZONE_ALIASES:
        return _TATTOO_ZONE_ALIASES[normalized]

    valid = ", ".join(f"{idx}:{name}" for idx, name in TATTOO_ZONES.items())
    raise ValueError(f"Unknown tattoo zone {zone!r}. Valid zones: {valid}")


def validate_tattoo_id(tattoo_id: int | str) -> int:
    """Validate that a tattoo ID is an integer within [1, 1163]."""
    if isinstance(tattoo_id, bool):
        raise ValueError(f"Invalid tattoo ID {tattoo_id!r}: expected integer")
    try:
        int_val = int(tattoo_id, 0) if isinstance(tattoo_id, str) else int(tattoo_id)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid tattoo ID {tattoo_id!r}: expected integer") from exc
    if int_val < TATTOO_MIN_ID or int_val > TATTOO_MAX_ID:
        raise ValueError(
            f"Tattoo ID {int_val} out of range (valid: {TATTOO_MIN_ID}..{TATTOO_MAX_ID})"
        )
    return int_val


def extract_rdata_tattoos(exe_path: Path) -> list[dict[str, Any]]:
    """Extract hardcoded UTF-16LE `pcreate/tattattoo_*.iff` paths from NBA2K17.exe(.bak)."""
    data = Path(exe_path).read_bytes()
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for match in _TATTOO_UTF16_RE.finditer(data):
        raw = match.group(0)
        # Ensure even length for UTF-16LE
        if len(raw) % 2 != 0:
            continue
        text = raw.decode("utf-16-le", errors="ignore")
        if text.startswith("pcreate/tattattoo_") and text.endswith(".iff") and text not in seen:
            seen.add(text)
            items.append({"id": len(items) + 1, "name": text, "path": text})
    return items


class CatalogResolver:
    """Resolves item names and lists categories from catalog_cache.json or .rdata fallback."""

    def __init__(self, cache_path: Path | str, exe_path: Path | str | None = None) -> None:
        self.cache_path = Path(cache_path)
        self.exe_path = Path(exe_path) if exe_path is not None else None

    @staticmethod
    def _load_json_dict(path: Path) -> dict[str, Any] | None:
        if not path.exists():
            return None
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None

    def _load_cache(self) -> dict[str, Any] | None:
        return self._load_json_dict(self.cache_path)

    def _load_category_list(self, path: Path, category: str) -> list[dict[str, Any]] | None:
        data = self._load_json_dict(path)
        if data is not None and category in data and isinstance(data[category], list):
            return data[category]
        return None

    def list_category(self, category: str) -> dict[str, Any]:
        """List items in a category (`shoes`, `animations`, `accessories`, `tattoos`)."""
        cat = category.lower().strip()
        if cat == "tattoos":
            tattoo_cache_path = self.cache_path.with_name("tattoo_catalog_cache.json")
            candidate_paths = (
                [tattoo_cache_path, self.cache_path]
                if self.cache_path.name == "catalog_cache.json"
                else [self.cache_path, tattoo_cache_path]
            )
            for candidate in candidate_paths:
                items = self._load_category_list(candidate, "tattoos")
                if items is not None:
                    return {"ok": True, "items": items, "source": "cache"}

            if self.exe_path is not None and self.exe_path.exists():
                items = extract_rdata_tattoos(self.exe_path)
                return {"ok": True, "items": items, "source": "rdata"}

        cache = self._load_cache()
        if cache is not None and cat in cache and isinstance(cache[cat], list):
            return {"ok": True, "items": cache[cat], "source": "cache"}

        if cat == "shoes":
            shoe_items = self._load_category_list(
                self.cache_path.with_name("shoe_catalog_cache.json"), "shoes"
            )
            if shoe_items is not None:
                return {"ok": True, "items": shoe_items, "source": "cache"}

        return {
            "ok": False,
            "items": [],
            "message": (
                f"Catalog cache not found at {self.cache_path} for '{cat}'. "
                "Launch NBA 2K17, load MyCAREER, and run `nba2k17_mod.py catalog refresh` "
                "(or pass a raw numeric ID)."
            ),
        }

    def resolve_id(self, category: str, name_or_id: str) -> int:
        """Resolve a raw numeric ID or item name to an integer ID."""
        token = str(name_or_id).strip()
        if not token:
            raise ValueError(f"Item {name_or_id!r} cannot be empty")
        try:
            return int(token, 0)
        except ValueError:
            pass

        res = self.list_category(category)
        if not res["ok"]:
            raise ValueError(res["message"])

        cat = category.lower().strip()
        needle = token.lower()
        exact_matches: list[dict[str, Any]] = []
        partial_matches: list[dict[str, Any]] = []
        for item in res["items"]:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).lower()
            path = str(item.get("path", "")).lower()
            brand = str(item.get("brand", "")).lower()
            branded_name = f"{brand} {name}".strip() if brand else name
            stem = Path(path).stem.lower() if path else ""
            basename = Path(path).name.lower() if path else ""
            if needle in (name, path, branded_name, basename, stem):
                exact_matches.append(item)
            elif needle in name or needle in path or needle in branded_name:
                partial_matches.append(item)

        if exact_matches:
            return _extract_item_id(exact_matches[0])
        if len(partial_matches) == 1:
            return _extract_item_id(partial_matches[0])
        if len(partial_matches) > 1:
            if cat in ("shoes", "tattoos"):
                matches = ", ".join(
                    f"[{_extract_item_id(it)}] {it.get('name', '')}"
                    for it in partial_matches[:10]
                )
                label = "shoe" if cat == "shoes" else "tattoo"
                raise ValueError(f"Ambiguous {label} {name_or_id!r}; matches: {matches}")
            return _extract_item_id(partial_matches[0])

        raise ValueError(f"Item {name_or_id!r} not found in category {category!r}")


def list_shoes(cache_path: Path | str, search: str | None = None) -> list[dict[str, Any]]:
    """Load shoes from catalog_cache.json (or shoe_catalog_cache.json) and filter by search."""
    resolver = CatalogResolver(cache_path=cache_path)
    res = resolver.list_category("shoes")
    if not res["ok"]:
        raise ValueError(res["message"])

    needle = (search or "").strip().lower()
    results: list[dict[str, Any]] = []
    for item in res["items"]:
        if not isinstance(item, dict):
            continue
        shoe_id = _extract_item_id(item)
        name = str(item.get("name", ""))
        brand = str(item.get("brand", ""))
        custom_uid = int(item.get("custom_uid", 0) or 0)
        if needle:
            haystack = f"{shoe_id} {brand} {name}".lower()
            if needle not in haystack:
                continue
        entry: dict[str, Any] = {
            "shoe_id": shoe_id,
            "name": name,
            "custom_uid": custom_uid,
        }
        if brand:
            entry["brand"] = brand
        results.append(entry)
    return results


def resolve_shoe_id(name_or_id: str, cache_path: Path | str) -> int:
    """Resolve a shoe name via catalog_cache.json or validate a raw numeric ID in [0, 16383]."""
    token = str(name_or_id).strip()
    if not token:
        raise ValueError("Shoe ID or name cannot be empty")
    try:
        raw_val = int(token, 0)
    except ValueError:
        raw_val = None
    if raw_val is not None:
        return validate_shoe_id(raw_val)

    resolver = CatalogResolver(cache_path=cache_path)
    return validate_shoe_id(resolver.resolve_id("shoes", token))


def list_tattoos(
    search: str | None = None,
    cache_path: Path | str = DEFAULT_CACHE_PATH,
    exe_bak_path: Path | str = DEFAULT_EXE_BAK_PATH,
) -> list[dict[str, Any]]:
    """Load tattoos from tattoo_catalog_cache.json, catalog_cache.json, or .rdata fallback."""
    resolver = CatalogResolver(cache_path=cache_path, exe_path=exe_bak_path)
    res = resolver.list_category("tattoos")
    if not res["ok"]:
        raise ValueError(res["message"])

    needle = (search or "").strip().lower()
    results: list[dict[str, Any]] = []
    for item in res["items"]:
        if not isinstance(item, dict):
            continue
        tattoo_id = _extract_item_id(item)
        name = str(item.get("name", ""))
        path = str(item.get("path", name))
        if needle:
            haystack = f"{tattoo_id} {name} {path}".lower()
            if needle not in haystack:
                continue
        results.append(
            {
                "id": tattoo_id,
                "name": name,
                "path": path,
            }
        )
    return results


def resolve_tattoo_id(
    id_or_name: int | str,
    cache_path: Path | str = DEFAULT_CACHE_PATH,
    exe_bak_path: Path | str = DEFAULT_EXE_BAK_PATH,
) -> int:
    """Resolve a tattoo name via cache/.rdata fallback or validate a raw numeric ID in [1, 1163]."""
    if isinstance(id_or_name, bool):
        raise ValueError(f"Invalid tattoo ID {id_or_name!r}: expected integer or name")
    if isinstance(id_or_name, int):
        return validate_tattoo_id(id_or_name)

    token = str(id_or_name).strip()
    if not token:
        raise ValueError("Tattoo ID or name cannot be empty")
    try:
        raw_val = int(token, 0)
    except ValueError:
        raw_val = None
    if raw_val is not None:
        return validate_tattoo_id(raw_val)

    resolver = CatalogResolver(cache_path=cache_path, exe_path=exe_bak_path)
    return validate_tattoo_id(resolver.resolve_id("tattoos", token))


TATTOO_ZONE_LABELS: dict[int, str] = {
    0: "Left Arm",
    1: "Right Arm",
    2: "Chest",
    3: "Back",
    4: "Left Leg",
    5: "Right Leg",
    6: "Neck",
}


def format_tattoo_display_name(raw_name: str) -> str:
    """Convert raw tattoo path like `pcreate/tattattoo_dragon_01_color.iff` to `Dragon 01 Color`."""
    text = str(raw_name or "").strip()
    if "/" in text:
        text = text.rsplit("/", 1)[-1]
    if text.lower().endswith(".iff"):
        text = text[:-4]
    for prefix in ("tattattoo_", "tat"):
        if text.lower().startswith(prefix):
            text = text[len(prefix):]
            break
    parts = [p for p in re.split(r"[_\-\s]+", text) if p]
    if not parts:
        return str(raw_name or "")
    return " ".join(p.capitalize() if not p.isdigit() else p for p in parts)


_STATIC_RDATA_TABLES: dict[str, tuple[int, int]] = {
    "shot_timing": (0x141756558, 5),
    "rhythm_dribble": (0x14175A330, 39),
    "iso_sizeup": (0x14175A2F8, 12),
    "iso_sizeup_hes": (0x14175A3D0, 17),
    "iso_sizeup_bhb": (0x1417587B8, 13),
    "iso_sizeup_cross": (0x14175A420, 26),
    "iso_sizeup_tween": (0x14175A490, 25),
    "iso_crossover": (0x14175A210, 15),
    "iso_behindback": (0x14175A250, 12),
    "iso_spin": (0x14175A280, 17),
    "iso_hesitation": (0x14175A2C8, 12),
    "layup": (0x1417591F0, 22),
    **{f"dunk_{i}": (0x141759250, 93) for i in range(1, 16)},
    **{f"park_dunk_{i}": (0x141759250, 93) for i in range(1, 8)},
    **{f"flashy_pass_{i}": (0x14175A048, 8) for i in range(1, 8)},
    **{f"postgame_celeb_{i}": (0x1417593D0, 363) for i in range(1, 5)},
    **{f"park_idle_{i}": (0x141759F00, 82) for i in range(1, 5)},
    "park_walk": (0x141759CA0, 102),
    "park_jog": (0x141759E40, 46),
    "park_flop": (0x141759980, 21),
    "jumpshot_landing": (0x141758970, 29),
    "pregame_intro_1": (0x14175A500, 82),
    "pregame_intro_2": (0x14175A500, 82),
    "jumpball_stand": (0x14175A190, 31),
    "undershirt": (0x141759180, 4),
    "arm_sleeve_left": (0x141759130, 7),
    "arm_sleeve_right": (0x141759130, 7),
    "elbow_pad_left": (0x141759150, 8),
    "elbow_pad_right": (0x141759150, 8),
    "wristband_left": (0x141757FF8, 10),
    "wristband_right": (0x141757FF8, 10),
    "finger_strap_left": (0x1417580F8, 6),
    "finger_strap_right": (0x1417580F8, 6),
    "socks_home": (0x1417591D0, 8),
    "socks_away": (0x1417591D0, 8),
    "compression_pants": (0x141759190, 3),
    "calf_sleeve_left": (0x1417591A0, 8),
    "calf_sleeve_right": (0x1417591A0, 8),
    "knee_pad_left": (0x141758258, 6),
    "knee_pad_right": (0x141758258, 6),
    "ankle_brace_left": (0x141759170, 3),
    "ankle_brace_right": (0x141759170, 3),
    **{f"color_{i}_{side}": (0x141759100, 4) for i in range(16) for side in ("home", "away")},
}

_STATIC_OPTION_CACHE: dict[tuple[str, str], dict[str, dict[int, str]]] = {}


def _load_english_loc_bytes(game_dir: Path) -> bytes | None:
    archive_0a = game_dir / "0A"
    if not archive_0a.is_file():
        return None
    offset = 10594176
    size = 5970950
    manifest_path = game_dir / "manifest"
    if manifest_path.is_file():
        try:
            with open(manifest_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "english.iff" in line:
                        parts = line.split()
                        if len(parts) >= 4 and parts[0] == "0A" and parts[1] == "english.iff":
                            offset = int(parts[2])
                            size = int(parts[3])
                            break
        except (OSError, ValueError):
            pass
    try:
        with open(archive_0a, "rb") as f:
            f.seek(offset)
            eng_iff = f.read(size)
        with zipfile.ZipFile(io.BytesIO(eng_iff)) as zf:
            return zf.read("TEXT.VCLOCALIZEDATA")
    except (OSError, zipfile.BadZipFile, KeyError):
        return None


def _loc_btree_lookup(loc_bytes: bytes, target_hash: int) -> str | None:
    if len(loc_bytes) < 0x100:
        return None
    pool_off = (struct.unpack_from("<I", loc_bytes, 0x18)[0] + 0x7F) & ~0x7F
    base = 0x80
    node_off = base
    while 0 <= node_off <= len(loc_bytes) - 128:
        nkeys, nchildren, first_child = struct.unpack_from("<HHH", loc_bytes, node_off)
        next_idx = (first_child + nchildren - 1) if nchildren > nkeys else 0
        for i in range(min(nkeys, 15)):
            k, v = struct.unpack_from("<II", loc_bytes, node_off + 8 + i * 8)
            if target_hash == k:
                s_off = pool_off + v * 2
                if s_off >= len(loc_bytes):
                    return None
                end = s_off
                while end + 1 < len(loc_bytes) and (loc_bytes[end] != 0 or loc_bytes[end + 1] != 0):
                    end += 2
                return loc_bytes[s_off:end].decode("utf-16le", "replace")
            if target_hash < k:
                next_idx = (first_child + i) if i < nchildren else 0
                break
        if next_idx == 0:
            return None
        node_off = base + (next_idx << 7)
    return None


def _pe_va_to_off(exe_bytes: bytes, va: int) -> int | None:
    if len(exe_bytes) < 0x100 or exe_bytes[:2] != b"MZ":
        return None
    pe_off = struct.unpack_from("<I", exe_bytes, 0x3C)[0]
    if pe_off + 24 >= len(exe_bytes):
        return None
    nsec = struct.unpack_from("<H", exe_bytes, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", exe_bytes, pe_off + 20)[0]
    img_base = struct.unpack_from("<Q", exe_bytes, pe_off + 24 + 24)[0]
    sec_off = pe_off + 24 + opt_sz
    for i in range(nsec):
        o = sec_off + i * 40
        if o + 40 > len(exe_bytes):
            break
        _vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", exe_bytes, o + 8)
        sva = img_base + vaddr
        if sva <= va < sva + rsize:
            return rptr + (va - sva)
    return None


_SIGTABLE_BANK_TO_SLOT: dict[int, str] = {
    0x12: "shot_release",
    0x13: "shot_jumper",
    0x15: "shot_contested",
    0x16: "shot_dribble_pullup",
    0x18: "shot_spin",
    0x19: "shot_side_hop",
    0x0A: "post_roll",
    0x0B: "post_hook",
    0x0C: "post_1step_pullup",
    0x0D: "post_shimmy_shot",
    0x11: "post_protect_jumper",
}


def _read_archive_manifest_blob(
    game_dir: Path,
    target_filename: str,
    fallback: tuple[str, int, int] | None = None,
) -> bytes | None:
    """Read a raw IFF blob from NBA 2K17 split archives (0A, 0B, 0C, 0D, ...) using manifest."""
    try:
        archives = sorted(
            p.name for p in game_dir.iterdir()
            if p.is_file() and len(p.name) == 2 and p.name[0].isdigit()
        )
        cum = 0
        arch_start: dict[str, int] = {}
        for name in archives:
            arch_start[name] = cum
            cum += (game_dir / name).stat().st_size

        arch_name: str | None = None
        voff = 0
        size = 0
        manifest_path = game_dir / "manifest"
        if manifest_path.is_file():
            with open(manifest_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if target_filename in line:
                        parts = line.split()
                        if len(parts) >= 4 and parts[1] == target_filename:
                            arch_name = parts[0]
                            voff = int(parts[2])
                            size = int(parts[3])
                            break
        if arch_name is None and fallback is not None:
            arch_name, voff, size = fallback
        if arch_name is None or arch_name not in arch_start or size <= 0:
            return None
        local_off = voff - arch_start[arch_name]
        if local_off < 0:
            return None
        with open(game_dir / arch_name, "rb") as f:
            f.seek(local_off)
            return f.read(size)
    except (OSError, ValueError, KeyError, IndexError):
        return None


def extract_static_option_labels(
    exe_bak_path: Path | str = DEFAULT_EXE_BAK_PATH,
    game_dir: Path | str | None = None,
) -> dict[str, dict[int, str]]:
    """Decode static .rdata option-label tables from NBA2K17.exe.bak + 0A/english.iff (cached)."""
    exe_path = Path(exe_bak_path)
    gdir = Path(game_dir) if game_dir is not None else exe_path.parent
    cache_key = (str(exe_path), str(gdir))
    if cache_key in _STATIC_OPTION_CACHE:
        return _STATIC_OPTION_CACHE[cache_key]

    result: dict[str, dict[int, str]] = {}
    if not exe_path.is_file():
        return result
    loc_bytes = _load_english_loc_bytes(gdir)
    if loc_bytes is None:
        return result

    try:
        exe_bytes = exe_path.read_bytes()
    except OSError:
        return result

    for slot_name, (va, cnt) in _STATIC_RDATA_TABLES.items():
        off = _pe_va_to_off(exe_bytes, va)
        if off is None or off + cnt * 4 > len(exe_bytes):
            continue
        hashes = struct.unpack_from(f"<{cnt}I", exe_bytes, off)
        opts: dict[int, str] = {}
        for idx, h in enumerate(hashes):
            s = _loc_btree_lookup(loc_bytes, h)
            if s is not None:
                opts[idx] = s
        if opts:
            result[slot_name] = opts

    # Direct single-hash / fixed pairs verified in EditPlayer / FormatPlayerProperty
    bh0 = _loc_btree_lookup(loc_bytes, 0x28035539) or "Intense"
    bh1 = _loc_btree_lookup(loc_bytes, 0x614D882D) or "Calm"
    result["best_hand"] = {0: bh0, 1: bh1}

    bd0 = _loc_btree_lookup(loc_bytes, 0x5AD2306A) or "Off"
    bd1 = _loc_btree_lookup(loc_bytes, 0x47658AC1) or "On"
    result["best_dunk_hand"] = {0: bd0, 1: bd1}
    for bt_slot in (
        "contact_dunk_1",
        "contact_dunk_2",
        "contact_dunk_3",
        "contact_dunk_bigman",
        "alley_oop_pro",
        "alley_oop_elite",
        "park_alley_oop_1",
        "park_alley_oop_2",
        "park_alley_oop_3",
    ):
        result[bt_slot] = {0: bd0, 1: bd1}

    result["headband"] = {0: "None", 1: "Headband"}

    # Decode 11 animation banks from 0D / sigtable.iff
    sig_blob = _read_archive_manifest_blob(
        gdir, "sigtable.iff", fallback=("0D", 7357955821, 34062)
    )
    if sig_blob is not None:
        try:
            with zipfile.ZipFile(io.BytesIO(sig_blob)) as zf:
                sig_data = zf.read("sigtable.SigTable")
            for off in range(0x10, len(sig_data) - 0x1F, 0x20):
                val_id, loc_hash, _unk8, bank_id = struct.unpack_from("<IIII", sig_data, off)
                slot_name = _SIGTABLE_BANK_TO_SLOT.get(bank_id)
                if slot_name and val_id <= 300 and loc_hash > 0x10000:
                    s = _loc_btree_lookup(loc_bytes, loc_hash)
                    if s is not None:
                        result.setdefault(slot_name, {})[val_id] = s
        except (OSError, zipfile.BadZipFile, KeyError, struct.error, EOFError, RuntimeError):
            pass

    # Decode free_throw from 0C / shotdata.iff
    shot_blob = _read_archive_manifest_blob(
        gdir, "shotdata.iff", fallback=("0C", 6255500395, 19510)
    )
    if shot_blob is not None:
        try:
            with zipfile.ZipFile(io.BytesIO(shot_blob)) as zf:
                ft_data = zf.read("freethrowtable.FreeThrowTable")
            ft_opts: dict[int, str] = {}
            for idx in range(min(154, len(ft_data) // 0x78)):
                h = struct.unpack_from("<I", ft_data, idx * 0x78)[0]
                if h:
                    s = _loc_btree_lookup(loc_bytes, h)
                    if s is not None:
                        ft_opts[idx] = s
            if ft_opts:
                result["free_throw"] = ft_opts
        except (OSError, zipfile.BadZipFile, KeyError, struct.error, EOFError, RuntimeError):
            pass

    _STATIC_OPTION_CACHE[cache_key] = result
    return result


def load_slot_option_labels(
    ipc_dir: Path | str = DEFAULT_IPC_DIR,
    exe_bak_path: Path | str = DEFAULT_EXE_BAK_PATH,
    game_dir: Path | str | None = None,
) -> dict[str, dict[int, str]]:
    """Combine cached static .rdata option labels with live RAM options from catalog_cache.json."""
    merged: dict[str, dict[int, str]] = {
        k: dict(v)
        for k, v in extract_static_option_labels(exe_bak_path=exe_bak_path, game_dir=game_dir).items()
    }
    cache_path = Path(ipc_dir) / "catalog_cache.json"
    if cache_path.is_file():
        try:
            data = _read_json_dict(cache_path)
            anims = data.get("animations", []) if isinstance(data, dict) else []
            if isinstance(anims, list):
                for item in anims:
                    if not isinstance(item, dict):
                        continue
                    name = str(item.get("name", "")).strip()
                    raw_opts = item.get("options")
                    if name and isinstance(raw_opts, dict):
                        parsed_opts = merged.setdefault(name, {})
                        for k, v in raw_opts.items():
                            try:
                                parsed_opts[int(k)] = str(v)
                            except (TypeError, ValueError):
                                continue
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return merged
