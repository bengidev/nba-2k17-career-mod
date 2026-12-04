#!/usr/bin/env python3
"""Unit tests for mod_cli.tattoo_presets."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from mod_cli.tattoo_presets import (
    TATTOO_ALPHA_BBOXES,
    TATTOO_PRESET_SCOPES,
    TATTOO_PRESETS,
    apply_tattoo_preset,
    get_tattoo_preset,
    list_tattoo_presets,
    quantize_tattoo_value,
    resolve_tattoo_preset_scope,
    validate_all_tattoo_presets,
    validate_tattoo_preset,
)

ROOT = Path(__file__).resolve().parent.parent


class _FakeIPCClient:
    def __init__(self, fail_on_cmd: str | None = None, fail_after_injects: int | None = None) -> None:
        self.calls: list[tuple[str, dict | None]] = []
        self.fail_on_cmd = fail_on_cmd
        self.fail_after_injects = fail_after_injects
        self.inject_count = 0

    def send_command(self, cmd: str, payload: dict | None = None) -> dict:
        self.calls.append((cmd, payload))
        if cmd == self.fail_on_cmd:
            return {"ok": False, "error": f"{cmd}_failed"}
        if cmd == "tattoo_inject":
            if self.fail_after_injects is not None and self.inject_count >= self.fail_after_injects:
                return {"ok": False, "error": "slots_full"}
            self.inject_count += 1
            return {"ok": True, "slot": self.inject_count - 1, "count": self.inject_count}
        if cmd == "tattoo_clear":
            return {"ok": True, "cleared": 3}
        return {"ok": True}


class TestTattooPresets(unittest.TestCase):
    def test_builtin_presets_validate_and_match_greyscale_catalog(self) -> None:
        self.assertGreaterEqual(len(TATTOO_PRESETS), 1)
        validate_all_tattoo_presets()

        presets = list_tattoo_presets()
        self.assertEqual(len(presets), len(TATTOO_PRESETS))
        jp = get_tattoo_preset("japanese_irezumi_greyscale")
        self.assertEqual(jp["id"], "japanese_irezumi_greyscale")
        self.assertEqual(jp["slot_count"], 65)
        self.assertEqual(jp["layout"], "dense")
        self.assertEqual(
            jp["zones"],
            ["chest", "back", "left_arm", "right_arm", "head_neck"],
        )

        # Mutating returned copies must not affect module constants.
        jp["tattoos"].clear()
        self.assertEqual(get_tattoo_preset("japanese_irezumi_greyscale")["slot_count"], 65)

        catalog_path = ROOT / "NBA 2K17" / "mod_ipc" / "tattoo_catalog_cache.json"
        if catalog_path.is_file():
            data = json.loads(catalog_path.read_text(encoding="utf-8"))
            by_id = {int(item["id"]): str(item["path"]) for item in data["tattoos"]}
            for slot in get_tattoo_preset("japanese_irezumi_greyscale", scope="full_body")["tattoos"]:
                tid = int(slot["tattoo_id"])
                self.assertIn(tid, by_id)
                self.assertIn(tid, TATTOO_ALPHA_BBOXES)
                self.assertTrue(
                    by_id[tid].endswith("_greyscale.iff"),
                    f"Expected greyscale IFF for {tid}, got {by_id[tid]}",
                )

    def test_all_eight_presets_palette_purity_and_catalog_ids(self) -> None:
        expected_ids = [
            "japanese_irezumi_greyscale",
            "japanese_irezumi_color",
            "tribal_geometry_blackwork",
            "chicano_street_greyscale",
            "predator_beast_greyscale",
            "predator_beast_color",
            "dark_gothic_greyscale",
            "american_traditional_color",
        ]
        self.assertEqual([p["id"] for p in TATTOO_PRESETS], expected_ids)
        validate_all_tattoo_presets()

        color_presets = {
            "japanese_irezumi_color",
            "predator_beast_color",
            "american_traditional_color",
        }
        blackwork_presets = {
            "tribal_geometry_blackwork",
            "chicano_street_greyscale",
            "predator_beast_greyscale",
            "dark_gothic_greyscale",
        }

        catalog_path = ROOT / "NBA 2K17" / "mod_ipc" / "tattoo_catalog_cache.json"
        by_id: dict[int, str] | None = None
        if catalog_path.is_file():
            data = json.loads(catalog_path.read_text(encoding="utf-8"))
            by_id = {int(item["id"]): str(item["path"]) for item in data["tattoos"]}

        for pid in expected_ids:
            preset = get_tattoo_preset(pid, scope="full_body")
            self.assertEqual(preset["slot_count"], 95)
            for slot in preset["tattoos"]:
                tid = int(slot["tattoo_id"])
                self.assertIn(tid, TATTOO_ALPHA_BBOXES)
                if by_id is not None:
                    self.assertIn(tid, by_id)
                    path = by_id[tid]
                    if pid in color_presets:
                        self.assertTrue(
                            path.endswith("_color.iff"),
                            f"{pid} expected *_color.iff for #{tid}, got {path}",
                        )
                    elif pid in blackwork_presets:
                        self.assertFalse(
                            path.endswith("_color.iff"),
                            f"{pid} must not mix color asset #{tid} ({path})",
                        )

    def test_preset_scopes_and_clear_defaults(self) -> None:
        self.assertEqual(
            set(TATTOO_PRESET_SCOPES),
            {"upper_body", "full_body", "sleeves_only", "legs_addon"},
        )
        self.assertEqual(resolve_tattoo_preset_scope(None), "upper_body")
        self.assertEqual(resolve_tattoo_preset_scope(""), "upper_body")
        self.assertEqual(resolve_tattoo_preset_scope("full"), "full_body")
        self.assertEqual(resolve_tattoo_preset_scope("sleeves-only"), "sleeves_only")
        self.assertEqual(resolve_tattoo_preset_scope("legs"), "legs_addon")
        with self.assertRaises(ValueError):
            resolve_tattoo_preset_scope("invalid_scope")

        expected_zones = {
            "upper_body": (65, ["chest", "back", "left_arm", "right_arm", "head_neck"]),
            "full_body": (95, ["chest", "back", "left_arm", "right_arm", "head_neck", "left_leg", "right_leg"]),
            "sleeves_only": (30, ["left_arm", "right_arm"]),
            "legs_addon": (30, ["left_leg", "right_leg"]),
        }
        for scope, (cnt, zones) in expected_zones.items():
            presets = list_tattoo_presets(scope=scope)
            self.assertEqual(len(presets), 8)
            for p in presets:
                self.assertEqual(p["scope"], scope)
                self.assertEqual(p["slot_count"], cnt)
                self.assertEqual(p["zones"], zones)
                self.assertEqual(
                    p["scopes"],
                    {"upper_body": 65, "full_body": 95, "sleeves_only": 30, "legs_addon": 30},
                )

        # legs_addon defaults to clear_existing=False
        client_legs = _FakeIPCClient()
        res_legs = apply_tattoo_preset(client_legs, "tribal_geometry_blackwork", scope="legs_addon")
        self.assertTrue(res_legs["ok"])
        self.assertEqual(res_legs["scope"], "legs_addon")
        self.assertEqual(res_legs["applied_tattoos"], 30)
        self.assertEqual(res_legs["cleared"], 0)
        self.assertEqual(len(client_legs.calls), 30)
        self.assertTrue(all(cmd == "tattoo_inject" for cmd, _ in client_legs.calls))

        # explicit clear_existing=True overrides legs_addon default
        client_legs_clear = _FakeIPCClient()
        res_legs_clear = apply_tattoo_preset(
            client_legs_clear,
            "tribal_geometry_blackwork",
            scope="legs_addon",
            clear_existing=True,
        )
        self.assertTrue(res_legs_clear["ok"])
        self.assertEqual(res_legs_clear["cleared"], 3)
        self.assertEqual(client_legs_clear.calls[0][0], "tattoo_clear")
        self.assertEqual(len(client_legs_clear.calls), 31)

        # full_body sends tattoo_clear + 95 injects by default
        client_full = _FakeIPCClient()
        res_full = apply_tattoo_preset(client_full, "predator_beast_color", scope="full_body")
        self.assertTrue(res_full["ok"])
        self.assertEqual(res_full["applied_tattoos"], 95)
        self.assertEqual(client_full.calls[0][0], "tattoo_clear")
        self.assertEqual(len(client_full.calls), 96)

        with self.assertRaises(ValueError):
            apply_tattoo_preset(_FakeIPCClient(), "japanese_irezumi_greyscale", scope="bad_scope")

    def test_get_tattoo_preset_rejects_empty_or_unknown(self) -> None:
        with self.assertRaises(ValueError):
            get_tattoo_preset("")
        with self.assertRaises(ValueError):
            get_tattoo_preset("   ")
        with self.assertRaises(ValueError):
            get_tattoo_preset("nonexistent_preset")

    def test_validate_tattoo_preset_catches_overlaps_and_bounds(self) -> None:
        # 1. Quantization matches NBA 2K17 int8 storage
        self.assertAlmostEqual(quantize_tattoo_value(0.0), 0.0, places=4)
        self.assertAlmostEqual(quantize_tattoo_value(0.21), 27.0 / 127.5, places=6)

        # 2. Overlapping chest tattoos
        with self.assertRaises(ValueError):
            validate_tattoo_preset(
                {
                    "id": "bad_overlap",
                    "tattoos": [
                        {"zone": "chest", "tattoo_id": 128, "x": 0.0, "y": 0.0, "scale": 0.16, "rotation": 0.0},
                        {"zone": "chest", "tattoo_id": 170, "x": 0.05, "y": 0.05, "scale": 0.16, "rotation": 0.0},
                    ],
                }
            )

        # 3. Chest slot exceeding [-0.47, +0.47] wrap boundary
        with self.assertRaises(ValueError):
            validate_tattoo_preset(
                {
                    "id": "bad_chest_edge",
                    "tattoos": [
                        {"zone": "chest", "tattoo_id": 128, "x": 0.45, "y": 0.0, "scale": 0.15, "rotation": 0.0},
                    ],
                }
            )

        # 4. Circular wrap-around overlap on left_arm (x=0.95 vs x=-0.95 across seam)
        with self.assertRaises(ValueError):
            validate_tattoo_preset(
                {
                    "id": "bad_arm_wrap",
                    "tattoos": [
                        {"zone": "left_arm", "tattoo_id": 94, "x": 0.90, "y": 0.0, "scale": 0.50, "rotation": 0.0},
                        {"zone": "left_arm", "tattoo_id": 126, "x": -0.90, "y": 0.0, "scale": 0.50, "rotation": 0.0},
                    ],
                }
            )

        # 5. Dense mode rejects overlapping hero centerpieces
        with self.assertRaises(ValueError):
            validate_tattoo_preset(
                {
                    "id": "bad_dense_hero",
                    "layout": "dense",
                    "tattoos": [
                        {"zone": "chest", "tattoo_id": 128, "x": 0.0, "y": -0.20, "scale": 0.20, "rotation": 0.0, "role": "hero"},
                        {"zone": "chest", "tattoo_id": 170, "x": 0.0, "y": -0.10, "scale": 0.20, "rotation": 0.0, "role": "hero"},
                    ],
                }
            )

        # 6. Dense mode rejects base tiles stacked closer than normalized distance 0.45 (torso & circular arm wrap)
        with self.assertRaises(ValueError):
            validate_tattoo_preset(
                {
                    "id": "bad_dense_base_chest",
                    "layout": "dense",
                    "tattoos": [
                        {"zone": "chest", "tattoo_id": 145, "x": -0.20, "y": 0.0, "scale": 0.20, "rotation": 0.0, "role": "base"},
                        {"zone": "chest", "tattoo_id": 149, "x": -0.15, "y": 0.0, "scale": 0.20, "rotation": 0.0, "role": "base"},
                    ],
                }
            )
        with self.assertRaises(ValueError):
            validate_tattoo_preset(
                {
                    "id": "bad_dense_base_arm_wrap",
                    "layout": "dense",
                    "tattoos": [
                        {"zone": "left_arm", "tattoo_id": 145, "x": 0.96, "y": -0.30, "scale": 0.54, "rotation": 0.0, "role": "base"},
                        {"zone": "left_arm", "tattoo_id": 149, "x": -0.96, "y": -0.30, "scale": 0.54, "rotation": 0.0, "role": "base"},
                    ],
                }
            )

    def test_apply_tattoo_preset_clear_keep_and_mid_apply_failures(self) -> None:
        # Full apply with clear_existing=True
        client = _FakeIPCClient()
        res = apply_tattoo_preset(client, "japanese_irezumi_greyscale", clear_existing=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["id"], "japanese_irezumi_greyscale")
        self.assertEqual(res["applied_tattoos"], 65)
        self.assertEqual(res["cleared"], 3)
        self.assertEqual(client.calls[0][0], "tattoo_clear")
        self.assertEqual(len(client.calls), 66)
        self.assertTrue(all(cmd == "tattoo_inject" for cmd, _ in client.calls[1:]))

        # Keep existing skips tattoo_clear
        client_keep = _FakeIPCClient()
        res_keep = apply_tattoo_preset(client_keep, "japanese_irezumi_greyscale", clear_existing=False)
        self.assertTrue(res_keep["ok"])
        self.assertEqual(res_keep["applied_tattoos"], 65)
        self.assertEqual(res_keep["cleared"], 0)
        self.assertEqual(len(client_keep.calls), 65)
        self.assertTrue(all(cmd == "tattoo_inject" for cmd, _ in client_keep.calls))

        # Failure during tattoo_clear aborts before injecting
        client_fail_clear = _FakeIPCClient(fail_on_cmd="tattoo_clear")
        res_fail_clear = apply_tattoo_preset(client_fail_clear, "japanese_irezumi_greyscale", clear_existing=True)
        self.assertFalse(res_fail_clear["ok"])
        self.assertEqual(res_fail_clear["stage"], "tattoo_clear")
        self.assertEqual(res_fail_clear["applied_tattoos"], 0)
        self.assertEqual(len(client_fail_clear.calls), 1)

        # Mid-apply failure stops immediately and reports exact progress
        client_fail_mid = _FakeIPCClient(fail_after_injects=4)
        res_fail_mid = apply_tattoo_preset(client_fail_mid, "japanese_irezumi_greyscale", clear_existing=True)
        self.assertFalse(res_fail_mid["ok"])
        self.assertEqual(res_fail_mid["stage"], "tattoo_inject")
        self.assertEqual(res_fail_mid["applied_tattoos"], 4)
        self.assertEqual(res_fail_mid["failed_index"], 4)
        self.assertEqual(len(client_fail_mid.calls), 1 + 5)


if __name__ == "__main__":
    unittest.main()
