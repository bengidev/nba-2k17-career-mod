import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_cli.catalog import (
    ACCESSORY_CATEGORIES,
    ACCESSORY_SLOTS,
    ANIMATION_CATEGORIES,
    ANIMATION_SLOTS,
    CatalogResolver,
    list_accessory_slots,
    list_animation_slots,
    list_presets,
    list_shoes,
    load_preset,
    resolve_shoe_id,
    save_preset,
    validate_accessory_slot_value,
    validate_animation_slot_value,
    validate_shoe_id,
)
from mod_cli.ipc_client import IPCClient
import nba2k17_mod


class TestCatalogAndCli(unittest.TestCase):
    def test_catalog_missing_cache_reports_first_run(self):
        exe_bak = ROOT / "NBA 2K17" / "NBA2K17.exe.bak"
        self.assertTrue(exe_bak.exists(), f"Expected {exe_bak} to exist")

        with tempfile.TemporaryDirectory() as tmpdir:
            missing_cache = Path(tmpdir) / "catalog_cache.json"
            resolver = CatalogResolver(cache_path=missing_cache, exe_path=exe_bak)

            # Shoes / animations / accessories require live cache -> clear first-run guidance
            for cat in ("shoes", "animations", "accessories"):
                res = resolver.list_category(cat)
                self.assertFalse(res["ok"])
                self.assertIn("catalog refresh", res["message"].lower())

            # Raw numeric IDs are accepted even without cache
            self.assertEqual(resolver.resolve_id("shoes", "1234"), 1234)

    def test_cli_status_and_roster_parsing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir) / "mod_ipc"
            ipc_dir.mkdir(parents=True, exist_ok=True)
            status_data = {
                "active": True,
                "pid": 1234,
                "state": "career_loaded",
                "myplayer_loaded": True,
                "player_count": 2,
                "bypass_accessory_restrictions": True,
                "bypass_shoe_restrictions": True,
            }
            (ipc_dir / "status.json").write_text(json.dumps(status_data), encoding="utf-8")

            roster_data = {
                "ok": True,
                "count": 2,
                "players": [
                    {"index": 0, "first_name": "Stephen", "last_name": "Curry", "ptr": "0x1234"},
                    {"index": 1, "first_name": "LeBron", "last_name": "James", "ptr": "0x5678"},
                ],
            }
            (ipc_dir / "roster_dump.json").write_text(json.dumps(roster_data), encoding="utf-8")

            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                mock_ipc = mock_ipc_cls.return_value
                mock_ipc.read_status.return_value = status_data
                mock_ipc.send_command.return_value = {"ok": True, "cmd": "roster", "count": 2}
                mock_ipc.ipc_dir = ipc_dir

                stdout_status = io.StringIO()
                with patch("sys.stdout", stdout_status):
                    rc = nba2k17_mod.main(["status", "--ipc-dir", str(ipc_dir)])
                self.assertEqual(rc, 0)
                self.assertIn("active", stdout_status.getvalue().lower())
                self.assertIn("career_loaded", stdout_status.getvalue().lower())

                stdout_roster = io.StringIO()
                with patch("sys.stdout", stdout_roster):
                    rc = nba2k17_mod.main(
                        ["roster", "--ipc-dir", str(ipc_dir), "--search", "Curry"]
                    )
                self.assertEqual(rc, 0)
                out = stdout_roster.getvalue()
                self.assertIn("Stephen Curry", out)
                self.assertNotIn("LeBron James", out)

    def test_animation_slots_match_c_table_and_validation(self):
        self.assertEqual(len(ANIMATION_SLOTS), 70)
        self.assertEqual(
            ANIMATION_CATEGORIES,
            ("jumpshot", "freethrow", "dribble", "post", "layup", "dunk", "intro", "park_dunk", "park", "celebration"),
        )
        self.assertEqual(len(list_animation_slots()), 70)
        self.assertEqual(len(list_animation_slots("jumpshot")), 4)
        self.assertEqual(len(list_animation_slots("freethrow")), 1)
        self.assertEqual(len(list_animation_slots("dribble")), 13)
        self.assertEqual(len(list_animation_slots("post")), 5)
        self.assertEqual(len(list_animation_slots("layup")), 1)
        self.assertEqual(len(list_animation_slots("dunk")), 15)
        self.assertEqual(len(list_animation_slots("park_dunk")), 7)
        self.assertEqual(len(list_animation_slots("intro")), 5)
        self.assertEqual(len(list_animation_slots("park")), 15)
        self.assertEqual(len(list_animation_slots("celebration")), 4)

        expected_bounds = {
            "shot_timing": 4,
            "shot_release": 218,
            "shot_jumper": 194,
            "shot_contested": 3,
            "free_throw": 153,
            "shot_dribble_pullup": 48,
            "shot_spin": 21,
            "shot_side_hop": 32,
            "rhythm_dribble": 38,
            "iso_sizeup": 11,
            "iso_sizeup_hes": 16,
            "iso_sizeup_bhb": 12,
            "iso_sizeup_cross": 25,
            "iso_sizeup_tween": 24,
            "iso_crossover": 14,
            "iso_behindback": 11,
            "iso_spin": 16,
            "iso_hesitation": 11,
            "post_roll": 18,
            "post_hook": 14,
            "post_1step_pullup": 9,
            "post_shimmy_shot": 15,
            "post_protect_jumper": 2,
            "layup": 21,
            **{f"dunk_{i}": 92 for i in range(1, 16)},
            **{f"park_dunk_{i}": 92 for i in range(1, 8)},
            "pregame_intro_1": 81,
            "pregame_intro_2": 81,
            "jumpball_stand": 30,
            **{f"flashy_pass_{i}": 7 for i in range(1, 8)},
            "park_walk": 101,
            "park_jog": 45,
            "park_flop": 20,
            "jumpshot_landing": 28,
            **{f"park_idle_{i}": 81 for i in range(1, 5)},
            **{f"postgame_celeb_{i}": 362 for i in range(1, 5)},
            "best_hand": 1,
            "best_dunk_hand": 1,
        }
        actual_bounds = {s["name"]: s["max"] for s in ANIMATION_SLOTS}
        self.assertEqual(actual_bounds, expected_bounds)

        self.assertEqual(validate_animation_slot_value("shot_release", "218"), ("shot_release", 218))
        self.assertEqual(validate_animation_slot_value("best_hand", 0), ("best_hand", 0))

        with self.assertRaises(ValueError):
            list_animation_slots("unknown_cat")
        with self.assertRaises(ValueError):
            validate_animation_slot_value("not_a_slot", 1)
        with self.assertRaises(ValueError):
            validate_animation_slot_value("shot_timing", -1)
        with self.assertRaises(ValueError):
            validate_animation_slot_value("shot_timing", 5)
        with self.assertRaises(ValueError):
            validate_animation_slot_value("shot_timing", True)
        with self.assertRaises(ValueError):
            validate_animation_slot_value("shot_timing", "abc")

    def test_catalog_preset_helpers_and_name_validation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            presets_dir = Path(tmpdir) / "mod_ipc" / "presets"
            self.assertEqual(list_presets(presets_dir), [])

            payload = {"name": "steph", "animations": {"shot_release": 77, "shot_timing": 2}}
            saved = save_preset("steph", payload, presets_dir=presets_dir)
            self.assertEqual(saved, presets_dir / "steph.json")
            self.assertTrue(saved.is_file())
            self.assertEqual(load_preset("steph", presets_dir=presets_dir), payload)
            self.assertEqual(list_presets(presets_dir), ["steph"])

            for bad_name in ("", "   ", "../evil", "foo..bar", "a/b", "a\\b", ".hidden", "."):
                with self.assertRaises(ValueError):
                    save_preset(bad_name, payload, presets_dir=presets_dir)
                with self.assertRaises(ValueError):
                    load_preset(bad_name, presets_dir=presets_dir)

    def test_cli_animations_list_get_set_copy(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir) / "mod_ipc"
            ipc_dir.mkdir(parents=True, exist_ok=True)
            roster_data = {
                "ok": True,
                "count": 3,
                "players": [
                    {"index": 0, "first_name": "Stephen", "last_name": "Curry", "ptr": "0x100"},
                    {"index": 1, "first_name": "Seth", "last_name": "Curry", "ptr": "0x200"},
                    {"index": 2, "first_name": "LeBron", "last_name": "James", "ptr": "0x300"},
                ],
            }
            (ipc_dir / "roster_dump.json").write_text(json.dumps(roster_data), encoding="utf-8")

            # Offline `animations list` should not instantiate IPCClient
            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                stdout_list = io.StringIO()
                with patch("sys.stdout", stdout_list):
                    rc = nba2k17_mod.main(["animations", "list", "--category", "jumpshot"])
                self.assertEqual(rc, 0)
                mock_ipc_cls.assert_not_called()
                out = stdout_list.getvalue()
                self.assertIn("shot_timing", out)
                self.assertIn("max=218", out)
                self.assertIn("Total slots: 4", out)
                self.assertNotIn("dunk_1", out)

                stderr_bad_cat = io.StringIO()
                with patch("sys.stderr", stderr_bad_cat):
                    rc_bad = nba2k17_mod.main(["animations", "list", "--category", "bogus"])
                self.assertEqual(rc_bad, 1)
                self.assertIn("unknown animation category", stderr_bad_cat.getvalue().lower())

            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                mock_ipc = mock_ipc_cls.return_value

                def fake_send(cmd, payload=None):
                    if cmd == "anim_get":
                        return {
                            "ok": True,
                            "cmd": "anim_get",
                            "slots": [
                                {"name": "shot_timing", "category": "jumpshot", "value": 2, "max": 4},
                                {"name": "shot_release", "category": "jumpshot", "value": 91, "max": 218},
                            ],
                        }
                    if cmd == "anim_set":
                        return {"ok": True, "cmd": "anim_set", **payload}
                    if cmd == "roster":
                        return {"ok": True, "cmd": "roster", "count": 3}
                    if cmd == "anim_copy":
                        return {"ok": True, "cmd": "anim_copy", "from_index": payload["from_index"], "copied": 4}
                    raise AssertionError(f"Unexpected cmd: {cmd}")

                mock_ipc.send_command.side_effect = fake_send

                # animations get --category jumpshot
                stdout_get = io.StringIO()
                with patch("sys.stdout", stdout_get):
                    rc = nba2k17_mod.main(
                        ["animations", "get", "--category", "jumpshot", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc, 0)
                self.assertIn("shot_release (jumpshot): 91 (max=218)", stdout_get.getvalue())
                mock_ipc.send_command.assert_called_with("anim_get", {"category": "jumpshot"})

                # animations set invalid range fails locally without IPC call
                mock_ipc.send_command.reset_mock()
                stderr_set = io.StringIO()
                with patch("sys.stderr", stderr_set):
                    rc_bad_set = nba2k17_mod.main(
                        ["animations", "set", "shot_timing", "99", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_bad_set, 1)
                mock_ipc.send_command.assert_not_called()

                # animations set valid
                stdout_set = io.StringIO()
                with patch("sys.stdout", stdout_set):
                    rc_set = nba2k17_mod.main(
                        ["animations", "set", "shot_release", "77", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_set, 0)
                mock_ipc.send_command.assert_called_once_with(
                    "anim_set", {"slot": "shot_release", "value": 77}
                )

                # animations copy by name -> resolves via roster
                mock_ipc.send_command.reset_mock()
                stdout_copy = io.StringIO()
                with patch("sys.stdout", stdout_copy):
                    rc_copy = nba2k17_mod.main(
                        [
                            "animations",
                            "copy",
                            "--from",
                            "Stephen Curry",
                            "--category",
                            "jumpshot",
                            "--ipc-dir",
                            str(ipc_dir),
                        ]
                    )
                self.assertEqual(rc_copy, 0)
                self.assertEqual(
                    [c.args for c in mock_ipc.send_command.call_args_list],
                    [
                        ("roster",),
                        ("anim_copy", {"category": "jumpshot", "from_index": 0}),
                    ],
                )

                # animations copy by numeric index -> skips roster
                mock_ipc.send_command.reset_mock()
                stdout_copy_idx = io.StringIO()
                with patch("sys.stdout", stdout_copy_idx):
                    rc_copy_idx = nba2k17_mod.main(
                        ["animations", "copy", "--from", "2", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_copy_idx, 0)
                mock_ipc.send_command.assert_called_once_with("anim_copy", {"from_index": 2})

                # ambiguous player name fails cleanly
                stderr_ambig = io.StringIO()
                with patch("sys.stderr", stderr_ambig):
                    rc_ambig = nba2k17_mod.main(
                        ["animations", "copy", "--from", "Curry", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_ambig, 1)
                self.assertIn("ambiguous", stderr_ambig.getvalue().lower())

    def test_cli_preset_save_list_apply(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir) / "mod_ipc"
            ipc_dir.mkdir(parents=True, exist_ok=True)

            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                mock_ipc = mock_ipc_cls.return_value
                set_calls: list[tuple[str, int]] = []

                def fake_send(cmd, payload=None):
                    if cmd == "anim_get":
                        return {
                            "ok": True,
                            "cmd": "anim_get",
                            "slots": [
                                {"name": "shot_timing", "category": "jumpshot", "value": 3, "max": 4},
                                {"name": "shot_release", "category": "jumpshot", "value": 88, "max": 218},
                                {"name": "dunk_1", "category": "dunk", "value": 15, "max": 92},
                            ],
                        }
                    if cmd == "anim_set":
                        set_calls.append((payload["slot"], payload["value"]))
                        return {"ok": True, "cmd": "anim_set", **payload}
                    raise AssertionError(f"Unexpected cmd: {cmd}")

                mock_ipc.send_command.side_effect = fake_send

                # Empty list initially
                stdout_empty = io.StringIO()
                with patch("sys.stdout", stdout_empty):
                    rc = nba2k17_mod.main(["preset", "list", "--ipc-dir", str(ipc_dir)])
                self.assertEqual(rc, 0)
                self.assertIn("no presets", stdout_empty.getvalue().lower())

                # Reject unsafe preset name on save
                stderr_unsafe = io.StringIO()
                with patch("sys.stderr", stderr_unsafe):
                    rc_bad = nba2k17_mod.main(
                        ["preset", "save", "../escape", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_bad, 1)
                mock_ipc.send_command.assert_not_called()

                # Save preset
                stdout_save = io.StringIO()
                with patch("sys.stdout", stdout_save):
                    rc_save = nba2k17_mod.main(
                        ["preset", "save", "sharpshooter", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_save, 0)
                preset_file = ipc_dir / "presets" / "sharpshooter.json"
                self.assertTrue(preset_file.is_file())
                saved_json = json.loads(preset_file.read_text(encoding="utf-8"))
                self.assertEqual(
                    saved_json["animations"],
                    {"shot_timing": 3, "shot_release": 88, "dunk_1": 15},
                )

                # List presets
                stdout_list = io.StringIO()
                with patch("sys.stdout", stdout_list):
                    rc_list = nba2k17_mod.main(["preset", "list", "--ipc-dir", str(ipc_dir)])
                self.assertEqual(rc_list, 0)
                self.assertEqual(stdout_list.getvalue().strip().splitlines(), ["sharpshooter"])

                # Apply preset
                stdout_apply = io.StringIO()
                with patch("sys.stdout", stdout_apply):
                    rc_apply = nba2k17_mod.main(
                        ["preset", "apply", "sharpshooter", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_apply, 0)
                self.assertEqual(
                    set_calls,
                    [("shot_timing", 3), ("shot_release", 88), ("dunk_1", 15)],
                )

                # Missing preset fails cleanly
                stderr_missing = io.StringIO()
                with patch("sys.stderr", stderr_missing):
                    rc_missing = nba2k17_mod.main(
                        ["preset", "apply", "nonexistent", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_missing, 1)

    def test_accessory_slots_match_c_table_and_validation(self):
        self.assertEqual(len(ACCESSORY_SLOTS), 51)
        self.assertEqual(ACCESSORY_CATEGORIES, ("accessory", "color"))
        self.assertEqual(len(list_accessory_slots()), 51)
        self.assertEqual(len(list_accessory_slots("accessory")), 19)
        self.assertEqual(len(list_accessory_slots("color")), 32)

        expected_acc_bounds = {
            "headband": 1,
            "undershirt": 3,
            "arm_sleeve_left": 6,
            "elbow_pad_left": 7,
            "wristband_left": 9,
            "finger_strap_left": 5,
            "arm_sleeve_right": 6,
            "elbow_pad_right": 7,
            "wristband_right": 9,
            "finger_strap_right": 5,
            "socks_home": 7,
            "socks_away": 7,
            "compression_pants": 2,
            "calf_sleeve_left": 7,
            "knee_pad_left": 5,
            "ankle_brace_left": 2,
            "calf_sleeve_right": 7,
            "knee_pad_right": 5,
            "ankle_brace_right": 2,
        }
        expected_color_bounds = {
            f"color_{idx}_{side}": 3
            for idx in range(16)
            for side in ("home", "away")
        }
        actual_bounds = {s["name"]: s["max"] for s in ACCESSORY_SLOTS}
        self.assertEqual(actual_bounds, {**expected_acc_bounds, **expected_color_bounds})

        self.assertEqual(
            validate_accessory_slot_value("wristband_left", "9"), ("wristband_left", 9)
        )
        self.assertEqual(
            validate_accessory_slot_value("color_15_away", 3), ("color_15_away", 3)
        )

        with self.assertRaises(ValueError):
            list_accessory_slots("bogus")
        with self.assertRaises(ValueError):
            validate_accessory_slot_value("unknown_slot", 0)
        with self.assertRaises(ValueError):
            validate_accessory_slot_value("headband", 2)
        with self.assertRaises(ValueError):
            validate_accessory_slot_value("color_0_home", 4)
        with self.assertRaises(ValueError):
            validate_accessory_slot_value("headband", -1)
        with self.assertRaises(ValueError):
            validate_accessory_slot_value("headband", True)
        with self.assertRaises(ValueError):
            validate_accessory_slot_value("headband", "abc")

    def test_shoe_catalog_resolution_and_validation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir) / "mod_ipc"
            ipc_dir.mkdir(parents=True, exist_ok=True)
            cache_path = ipc_dir / "catalog_cache.json"

            # Raw numeric IDs resolve even when cache is missing
            self.assertEqual(resolve_shoe_id("42", cache_path), 42)
            self.assertEqual(resolve_shoe_id("0x3fff", cache_path), 16383)
            with self.assertRaises(ValueError):
                resolve_shoe_id("16384", cache_path)
            with self.assertRaises(ValueError):
                validate_shoe_id(-1)
            with self.assertRaises(ValueError):
                validate_shoe_id(True)
            with self.assertRaises(ValueError):
                list_shoes(cache_path)

            # Populate catalog_cache.json with shoes list (supporting both shoe_id and id)
            cache_data = {
                "shoes": [
                    {"shoe_id": 101, "custom_uid": 0, "brand": "Nike", "name": "Kobe XI"},
                    {"shoe_id": 102, "custom_uid": 0, "brand": "Nike", "name": "Kobe X"},
                    {"id": 205, "custom_uid": 77, "brand": "Jordan", "name": "Air Jordan 1"},
                ]
            }
            cache_path.write_text(json.dumps(cache_data), encoding="utf-8")

            all_shoes = list_shoes(cache_path)
            self.assertEqual(len(all_shoes), 3)
            jordan_shoes = list_shoes(cache_path, search="jordan")
            self.assertEqual([s["shoe_id"] for s in jordan_shoes], [205])
            nike_shoes = list_shoes(cache_path, search="kobe")
            self.assertEqual([s["shoe_id"] for s in nike_shoes], [101, 102])

            self.assertEqual(resolve_shoe_id("Kobe XI", cache_path), 101)
            self.assertEqual(resolve_shoe_id("Air Jordan 1", cache_path), 205)
            with self.assertRaises(ValueError):
                resolve_shoe_id("Kobe", cache_path)

            # Also test fallback to shoe_catalog_cache.json when catalog_cache.json lacks "shoes"
            cache_path.unlink()
            (ipc_dir / "shoe_catalog_cache.json").write_text(
                json.dumps({"shoes": [{"shoe_id": 333, "custom_uid": 0, "name": "Curry 3"}]}),
                encoding="utf-8",
            )
            self.assertEqual(resolve_shoe_id("Curry 3", cache_path), 333)

    def test_cli_accessories_list_get_set_copy_unlock(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir) / "mod_ipc"
            ipc_dir.mkdir(parents=True, exist_ok=True)
            roster_data = {
                "ok": True,
                "count": 2,
                "players": [
                    {"index": 0, "first_name": "Stephen", "last_name": "Curry", "ptr": "0x100"},
                    {"index": 1, "first_name": "LeBron", "last_name": "James", "ptr": "0x200"},
                ],
            }
            (ipc_dir / "roster_dump.json").write_text(json.dumps(roster_data), encoding="utf-8")

            # Offline `accessories list` should not instantiate IPCClient
            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                stdout_list = io.StringIO()
                with patch("sys.stdout", stdout_list):
                    rc = nba2k17_mod.main(["accessories", "list"])
                self.assertEqual(rc, 0)
                mock_ipc_cls.assert_not_called()
                out = stdout_list.getvalue()
                self.assertIn("headband (accessory): max=1", out)
                self.assertIn("color_0_home (color): max=3", out)
                self.assertIn("color_15_away (color): max=3", out)
                self.assertIn("Total slots: 51", out)

            # Offline `accessories unlock off` updates config.json atomically without sending IPC
            stdout_unlock_off = io.StringIO()
            with patch("sys.stdout", stdout_unlock_off):
                rc_off = nba2k17_mod.main(
                    ["accessories", "unlock", "off", "--ipc-dir", str(ipc_dir)]
                )
            self.assertEqual(rc_off, 0)
            cfg_off = IPCClient(ipc_dir).load_config()
            self.assertFalse(cfg_off["bypass_accessory_restrictions"])
            self.assertEqual([p.name for p in ipc_dir.iterdir() if p.name.endswith(".tmp")], [])

            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                mock_ipc = mock_ipc_cls.return_value
                real_client = IPCClient(ipc_dir)
                mock_ipc.load_config.side_effect = real_client.load_config
                mock_ipc.save_config.side_effect = real_client.save_config
                mock_ipc.read_status.return_value = {"active": True, "state": "career_loaded"}

                def fake_send(cmd, payload=None):
                    if cmd == "acc_get":
                        if payload and payload.get("slot") == "headband":
                            return {"ok": True, "cmd": "acc_get", "accessories": {"headband": 1}}
                        return {
                            "ok": True,
                            "cmd": "acc_get",
                            "accessories": {"headband": 1, "arm_sleeve_left": 3},
                            "colors": {"color_0_home": 2},
                        }
                    if cmd == "acc_set":
                        return {"ok": True, "cmd": "acc_set", **payload}
                    if cmd == "roster":
                        return {"ok": True, "cmd": "roster", "count": 2}
                    if cmd == "acc_copy":
                        return {"ok": True, "cmd": "acc_copy", "copied": 51, "from_index": payload["from_index"]}
                    if cmd == "acc_unlock":
                        return {"ok": True, "cmd": "acc_unlock", "enabled": payload["enable"]}
                    raise AssertionError(f"Unexpected cmd: {cmd}")

                mock_ipc.send_command.side_effect = fake_send

                # accessories get (all)
                stdout_get = io.StringIO()
                with patch("sys.stdout", stdout_get):
                    rc_get = nba2k17_mod.main(["accessories", "get", "--ipc-dir", str(ipc_dir)])
                self.assertEqual(rc_get, 0)
                self.assertIn("arm_sleeve_left (accessory): 3 (max=6)", stdout_get.getvalue())
                self.assertIn("color_0_home (color): 2 (max=3)", stdout_get.getvalue())

                # accessories get --slot headband
                stdout_get_slot = io.StringIO()
                with patch("sys.stdout", stdout_get_slot):
                    rc_slot = nba2k17_mod.main(
                        ["accessories", "get", "--slot", "headband", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_slot, 0)
                mock_ipc.send_command.assert_called_with("acc_get", {"slot": "headband"})

                # accessories get with invalid slot fails locally
                mock_ipc.send_command.reset_mock()
                stderr_bad_slot = io.StringIO()
                with patch("sys.stderr", stderr_bad_slot):
                    rc_bad_slot = nba2k17_mod.main(
                        ["accessories", "get", "--slot", "bogus_slot", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_bad_slot, 1)
                mock_ipc.send_command.assert_not_called()

                # accessories set out-of-range fails locally without IPC
                stderr_bad_set = io.StringIO()
                with patch("sys.stderr", stderr_bad_set):
                    rc_bad_set = nba2k17_mod.main(
                        ["accessories", "set", "headband", "9", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_bad_set, 1)
                mock_ipc.send_command.assert_not_called()

                # accessories set valid
                stdout_set = io.StringIO()
                with patch("sys.stdout", stdout_set):
                    rc_set = nba2k17_mod.main(
                        ["accessories", "set", "color_4_away", "2", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_set, 0)
                mock_ipc.send_command.assert_called_once_with(
                    "acc_set", {"slot": "color_4_away", "value": 2}
                )

                # accessories copy by name
                mock_ipc.send_command.reset_mock()
                stdout_copy = io.StringIO()
                with patch("sys.stdout", stdout_copy):
                    rc_copy = nba2k17_mod.main(
                        ["accessories", "copy", "--from", "LeBron James", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_copy, 0)
                self.assertEqual(
                    [c.args for c in mock_ipc.send_command.call_args_list],
                    [("roster",), ("acc_copy", {"from_index": 1})],
                )

                # accessories unlock on while game active -> updates config.json AND sends acc_unlock
                mock_ipc.send_command.reset_mock()
                stdout_unlock_on = io.StringIO()
                with patch("sys.stdout", stdout_unlock_on):
                    rc_on = nba2k17_mod.main(
                        ["accessories", "unlock", "on", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_on, 0)
                self.assertTrue(real_client.load_config()["bypass_accessory_restrictions"])
                mock_ipc.send_command.assert_called_once_with("acc_unlock", {"enable": True})

    def test_cli_shoes_list_get_set_copy_unlock(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir) / "mod_ipc"
            ipc_dir.mkdir(parents=True, exist_ok=True)
            (ipc_dir / "catalog_cache.json").write_text(
                json.dumps(
                    {
                        "shoes": [
                            {"shoe_id": 101, "custom_uid": 0, "brand": "Nike", "name": "Kobe XI"},
                            {"shoe_id": 205, "custom_uid": 77, "brand": "Jordan", "name": "Air Jordan 1"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (ipc_dir / "roster_dump.json").write_text(
                json.dumps(
                    {
                        "ok": True,
                        "count": 1,
                        "players": [
                            {"index": 0, "first_name": "Stephen", "last_name": "Curry", "ptr": "0x100"}
                        ],
                    }
                ),
                encoding="utf-8",
            )

            # shoes list --search Jordan (offline, no IPCClient)
            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                stdout_list = io.StringIO()
                with patch("sys.stdout", stdout_list):
                    rc = nba2k17_mod.main(
                        ["shoes", "list", "--search", "Jordan", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc, 0)
                mock_ipc_cls.assert_not_called()
                out = stdout_list.getvalue()
                self.assertIn("[205]", out)
                self.assertIn("Air Jordan 1", out)
                self.assertNotIn("Kobe XI", out)

            # Offline `shoes unlock off` updates config.json atomically without sending IPC
            stdout_unlock_off = io.StringIO()
            with patch("sys.stdout", stdout_unlock_off):
                rc_off = nba2k17_mod.main(
                    ["shoes", "unlock", "off", "--ipc-dir", str(ipc_dir)]
                )
            self.assertEqual(rc_off, 0)
            self.assertFalse(IPCClient(ipc_dir).load_config()["bypass_shoe_restrictions"])

            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                mock_ipc = mock_ipc_cls.return_value
                real_client = IPCClient(ipc_dir)
                mock_ipc.load_config.side_effect = real_client.load_config
                mock_ipc.save_config.side_effect = real_client.save_config
                mock_ipc.read_status.return_value = {"active": True, "state": "career_loaded"}

                def fake_send(cmd, payload=None):
                    if cmd == "shoe_get":
                        return {
                            "ok": True,
                            "cmd": "shoe_get",
                            "home_shoe_id": 101,
                            "away_shoe_id": 205,
                            "home_shoe_custom_id": 0,
                            "away_shoe_custom_id": 77,
                        }
                    if cmd == "shoe_set":
                        return {"ok": True, "cmd": "shoe_set", **payload}
                    if cmd == "roster":
                        return {"ok": True, "cmd": "roster", "count": 1}
                    if cmd == "shoe_copy":
                        return {"ok": True, "cmd": "shoe_copy", "from_index": payload["from_index"]}
                    if cmd == "shoe_unlock":
                        return {"ok": True, "cmd": "shoe_unlock", "enabled": payload["enable"]}
                    raise AssertionError(f"Unexpected cmd: {cmd}")

                mock_ipc.send_command.side_effect = fake_send

                # shoes get
                stdout_get = io.StringIO()
                with patch("sys.stdout", stdout_get):
                    rc_get = nba2k17_mod.main(["shoes", "get", "--ipc-dir", str(ipc_dir)])
                self.assertEqual(rc_get, 0)
                self.assertIn("home: shoe_id=101", stdout_get.getvalue())
                self.assertIn("away: shoe_id=205 (custom_id=77)", stdout_get.getvalue())

                # shoes set by catalog name with --slot both and --custom-id
                mock_ipc.send_command.reset_mock()
                stdout_set_both = io.StringIO()
                with patch("sys.stdout", stdout_set_both):
                    rc_set_both = nba2k17_mod.main(
                        [
                            "shoes",
                            "set",
                            "--slot",
                            "both",
                            "Air Jordan 1",
                            "--custom-id",
                            "77",
                            "--ipc-dir",
                            str(ipc_dir),
                        ]
                    )
                self.assertEqual(rc_set_both, 0)
                self.assertEqual(
                    [c.args for c in mock_ipc.send_command.call_args_list],
                    [
                        ("shoe_set", {"side": "home", "shoe_id": 205, "custom_id": 77}),
                        ("shoe_set", {"side": "away", "shoe_id": 205, "custom_id": 77}),
                    ],
                )

                # shoes set by raw numeric ID with --slot home (no custom-id)
                mock_ipc.send_command.reset_mock()
                stdout_set_raw = io.StringIO()
                with patch("sys.stdout", stdout_set_raw):
                    rc_set_raw = nba2k17_mod.main(
                        ["shoes", "set", "--slot", "home", "456", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_set_raw, 0)
                mock_ipc.send_command.assert_called_once_with(
                    "shoe_set", {"side": "home", "shoe_id": 456}
                )

                # shoes set out-of-range fails locally without IPC
                mock_ipc.send_command.reset_mock()
                stderr_bad_shoe = io.StringIO()
                with patch("sys.stderr", stderr_bad_shoe):
                    rc_bad_shoe = nba2k17_mod.main(
                        ["shoes", "set", "--slot", "away", "99999", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_bad_shoe, 1)
                mock_ipc.send_command.assert_not_called()

                # shoes copy by name
                mock_ipc.send_command.reset_mock()
                stdout_copy = io.StringIO()
                with patch("sys.stdout", stdout_copy):
                    rc_copy = nba2k17_mod.main(
                        ["shoes", "copy", "--from", "Stephen Curry", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_copy, 0)
                self.assertEqual(
                    [c.args for c in mock_ipc.send_command.call_args_list],
                    [("roster",), ("shoe_copy", {"from_index": 0})],
                )

                # shoes unlock on while game active -> updates config.json AND sends shoe_unlock
                mock_ipc.send_command.reset_mock()
                stdout_unlock_on = io.StringIO()
                with patch("sys.stdout", stdout_unlock_on):
                    rc_on = nba2k17_mod.main(
                        ["shoes", "unlock", "on", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_on, 0)
                self.assertTrue(real_client.load_config()["bypass_shoe_restrictions"])
                mock_ipc.send_command.assert_called_once_with("shoe_unlock", {"enable": True})

    def test_cli_catalog_refresh_invokes_both_catalog_commands(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir) / "mod_ipc"
            ipc_dir.mkdir(parents=True, exist_ok=True)

            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                mock_ipc = mock_ipc_cls.return_value
                mock_ipc.send_command.side_effect = lambda cmd, payload=None: {
                    "ok": True,
                    "cmd": cmd,
                }

                stdout_ok = io.StringIO()
                with patch("sys.stdout", stdout_ok):
                    rc = nba2k17_mod.main(["catalog", "refresh", "--ipc-dir", str(ipc_dir)])
                self.assertEqual(rc, 0)
                self.assertEqual(
                    [call.args[0] for call in mock_ipc.send_command.call_args_list],
                    ["catalog_refresh", "shoe_catalog_refresh"],
                )
                out = stdout_ok.getvalue()
                self.assertIn("catalog_refresh", out)
                self.assertIn("shoe_catalog_refresh", out)

                mock_ipc.send_command.reset_mock()
                mock_ipc.send_command.side_effect = lambda cmd, payload=None: (
                    {"ok": False, "cmd": cmd, "error": "myplayer_not_loaded"}
                    if cmd == "shoe_catalog_refresh"
                    else {"ok": True, "cmd": cmd}
                )
                stdout_partial = io.StringIO()
                stderr_partial = io.StringIO()
                with patch("sys.stdout", stdout_partial), patch("sys.stderr", stderr_partial):
                    rc_fail = nba2k17_mod.main(["catalog", "refresh", "--ipc-dir", str(ipc_dir)])
                self.assertEqual(rc_fail, 1)
                self.assertIn("shoe_catalog_refresh", stderr_partial.getvalue())
                self.assertIn("myplayer_not_loaded", stderr_partial.getvalue())

    def test_cli_menus_unlock_and_ui(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir) / "mod_ipc"
            ipc_dir.mkdir(parents=True, exist_ok=True)

            # Offline `menus unlock off` updates config.json atomically without IPC
            with patch.object(nba2k17_mod, "IPCClient") as mock_ipc_cls:
                real_client = IPCClient(ipc_dir)
                mock_ipc = mock_ipc_cls.return_value
                mock_ipc.load_config.side_effect = real_client.load_config
                mock_ipc.save_config.side_effect = real_client.save_config
                mock_ipc.read_status.return_value = None

                stdout_off = io.StringIO()
                with patch("sys.stdout", stdout_off):
                    rc_off = nba2k17_mod.main(
                        ["menus", "unlock", "off", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_off, 0)
                self.assertFalse(real_client.load_config()["unlock_career_menus"])
                mock_ipc.send_command.assert_not_called()

                # Active game -> sends menus_unlock IPC
                mock_ipc.read_status.return_value = {"active": True, "state": "career_loaded"}
                mock_ipc.send_command.return_value = {
                    "ok": True,
                    "cmd": "menus_unlock",
                    "enabled": True,
                }
                stdout_on = io.StringIO()
                with patch("sys.stdout", stdout_on):
                    rc_on = nba2k17_mod.main(
                        ["menus", "unlock", "on", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_on, 0)
                self.assertTrue(real_client.load_config()["unlock_career_menus"])
                mock_ipc.send_command.assert_called_once_with("menus_unlock", {"enable": True})

                # Offline `animations unlock off`
                mock_ipc.send_command.reset_mock()
                mock_ipc.read_status.return_value = None
                with patch("sys.stdout", io.StringIO()):
                    rc_anim_off = nba2k17_mod.main(
                        ["animations", "unlock", "off", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_anim_off, 0)
                self.assertFalse(real_client.load_config()["unlock_animations"])
                mock_ipc.send_command.assert_not_called()

                # Active game -> sends anim_unlock IPC
                mock_ipc.read_status.return_value = {"active": True, "state": "career_loaded"}
                mock_ipc.send_command.return_value = {
                    "ok": True,
                    "cmd": "anim_unlock",
                    "enabled": True,
                }
                with patch("sys.stdout", io.StringIO()):
                    rc_anim_on = nba2k17_mod.main(
                        ["animations", "unlock", "on", "--ipc-dir", str(ipc_dir)]
                    )
                self.assertEqual(rc_anim_on, 0)
                self.assertTrue(real_client.load_config()["unlock_animations"])
                mock_ipc.send_command.assert_called_once_with("anim_unlock", {"enable": True})

            # `ui --help`
            help_out = io.StringIO()
            with patch("sys.stdout", help_out):
                with self.assertRaises(SystemExit) as exit_ctx:
                    nba2k17_mod.main(["ui", "--help"])
            self.assertEqual(exit_ctx.exception.code, 0)
            self.assertIn("--no-browser", help_out.getvalue())
            self.assertIn("--port", help_out.getvalue())

            # `ui` invokes run_web_ui with expected arguments
            with patch.object(nba2k17_mod, "run_web_ui") as mock_run_ui:
                rc_ui = nba2k17_mod.main(
                    [
                        "ui",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "9999",
                        "--no-browser",
                        "--ipc-dir",
                        str(ipc_dir),
                    ]
                )
            self.assertEqual(rc_ui, 0)
            mock_run_ui.assert_called_once()
            _, kwargs = mock_run_ui.call_args
            self.assertEqual(kwargs["host"], "127.0.0.1")
            self.assertEqual(kwargs["port"], 9999)
            self.assertEqual(kwargs["ipc_dir"], ipc_dir)
            self.assertFalse(kwargs["open_browser"])

    def test_offline_static_option_labels(self):
        from mod_cli.catalog import (
            extract_static_option_labels,
            load_slot_option_labels,
        )

        exe_bak = ROOT / "NBA 2K17" / "NBA2K17.exe.bak"
        game_dir = ROOT / "NBA 2K17"
        static_labels = extract_static_option_labels(exe_bak_path=exe_bak, game_dir=game_dir)
        self.assertEqual(
            [static_labels["shot_timing"][i] for i in range(5)],
            ["Normal", "Quick", "Very Quick", "Slow", "Very Slow"],
        )
        self.assertEqual(
            [static_labels["color_0_home"][i] for i in range(4)],
            ["White", "Black", "Team Color 1", "Team Color 2"],
        )
        self.assertEqual(static_labels["best_hand"], {0: "Intense", 1: "Calm"})
        self.assertEqual(static_labels["best_dunk_hand"], {0: "Off", 1: "On"})
        self.assertEqual(len(static_labels["dunk_1"]), 93)
        self.assertIn("Padded Sleeve", static_labels["arm_sleeve_left"].values())
        self.assertEqual(static_labels["shot_release"][169], "M. Jordan")
        self.assertEqual(static_labels["shot_jumper"][145], "M. Jordan")
        self.assertEqual(static_labels["post_roll"][16], "M. Jordan")
        self.assertEqual(static_labels["free_throw"][53], "M. Jordan")
        self.assertEqual(len(static_labels["shot_release"]), 219)
        self.assertEqual(len(static_labels["shot_jumper"]), 195)
        self.assertEqual(len(static_labels["free_throw"]), 154)

        with tempfile.TemporaryDirectory() as tmpdir:
            ipc_dir = Path(tmpdir)
            (ipc_dir / "catalog_cache.json").write_text(
                json.dumps(
                    {
                        "animations": [
                            {"name": "shot_release", "options": {"24": "Stephen Curry"}}
                        ]
                    }
                ),
                encoding="utf-8",
            )
            merged = load_slot_option_labels(
                ipc_dir=ipc_dir, exe_bak_path=exe_bak, game_dir=game_dir
            )
            self.assertEqual(merged["shot_release"][24], "Stephen Curry")
            self.assertEqual(merged["shot_timing"][1], "Quick")

            # Graceful fallback when exe/0A do not exist
            empty_merged = load_slot_option_labels(
                ipc_dir=ipc_dir / "missing",
                exe_bak_path=ipc_dir / "missing.exe",
                game_dir=ipc_dir,
            )
            self.assertEqual(empty_merged, {})


if __name__ == "__main__":
    unittest.main()
