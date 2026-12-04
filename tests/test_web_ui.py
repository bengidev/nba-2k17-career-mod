#!/usr/bin/env python3
"""Unit and HTTP integration tests for mod_cli.web_ui."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from mod_cli.ipc_client import IPCClient
from mod_cli.web_ui import WebUIHTTPServer, WebUIRequestHandler


class TestWebUI(unittest.TestCase):
    def _request(
        self,
        base_url: str,
        method: str,
        path: str,
        payload: dict | None = None,
    ) -> tuple[int, dict | str]:
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                ctype = resp.headers.get("Content-Type", "")
                if "application/json" in ctype:
                    return resp.status, json.loads(raw)
                return resp.status, raw
        except urllib.error.HTTPError as err:
            try:
                raw = err.read().decode("utf-8")
                return err.code, json.loads(raw)
            finally:
                err.close()

    def _start_server(
        self,
        ipc_dir: Path,
        remote_dir: Path,
        backup_root: Path,
    ) -> tuple[WebUIHTTPServer, threading.Thread, str]:
        server = WebUIHTTPServer(
            ("127.0.0.1", 0),
            WebUIRequestHandler,
            ipc_dir=ipc_dir,
            remote_dir=remote_dir,
            backup_root=backup_root,
            exe_bak_path=ipc_dir / "nonexistent_exe.bak",
        )
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, thread, f"http://127.0.0.1:{port}"

    def test_web_ui_endpoints_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ipc_dir = root / "mod_ipc"
            ipc_dir.mkdir(parents=True)
            remote_dir = root / "remote"
            remote_dir.mkdir(parents=True)
            (remote_dir / "MyCAREER0001").write_bytes(b"save-bytes")
            backup_root = root / "save_backups"

            (ipc_dir / "catalog_cache.json").write_text(
                json.dumps(
                    {
                        "shoes": [
                            {"id": 42, "name": "Kobe XI", "brand": "Nike", "custom_uid": 0},
                            {"id": 99, "name": "Custom Kick", "brand": "Jordan", "custom_uid": 777},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (ipc_dir / "tattoo_catalog_cache.json").write_text(
                json.dumps(
                    {
                        "tattoos": [
                            {"id": 15, "name": "pcreate/tattattoo_dragon_01_color.iff", "path": "pcreate/tattattoo_dragon_01_color.iff"},
                            {"id": 22, "name": "pcreate/tattattoo_rose_01_color.iff", "path": "pcreate/tattattoo_rose_01_color.iff"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (ipc_dir / "roster_dump.json").write_text(
                json.dumps(
                    {
                        "ok": True,
                        "players": [
                            {"index": 0, "first_name": "Stephen", "last_name": "Curry", "ptr": "0x1000"},
                            {"index": 1, "first_name": "LeBron", "last_name": "James", "ptr": "0x2000"},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            real_client = IPCClient(ipc_dir)
            status_state: dict = {"value": None}
            anim_values: dict[str, int] = {"shot_release": 17, "dunk_1": 3}
            acc_values: dict[str, int] = {"headband": 1}
            color_values: dict[str, int] = {"color_0_home": 2}
            shoe_state: dict[str, int] = {
                "home_shoe_id": 42,
                "home_shoe_custom_id": 0,
                "away_shoe_id": 99,
                "away_shoe_custom_id": 777,
            }
            tattoo_slots: list[dict] = [
                {
                    "slot": 0,
                    "zone": 2,
                    "tattoo_id": 15,
                    "x": 0.1,
                    "y": -0.2,
                    "scale_x": 0.25,
                    "scale_y": 0.25,
                    "rotation": 0.0,
                    "iff": "pcreate/tattattoo_dragon_01_color.iff",
                }
            ]
            timeout_cmds: set[str] = set()
            sent_commands: list[tuple[str, dict | None]] = []

            def make_mock_client(arg_ipc_dir: Path | str) -> object:
                del arg_ipc_dir

                class _MockClient:
                    def load_config(self) -> dict:
                        return real_client.load_config()

                    def save_config(self, cfg: dict) -> None:
                        real_client.save_config(cfg)

                    def read_status(self) -> dict | None:
                        return status_state["value"]

                    def send_command(self, cmd: str, payload: dict | None = None) -> dict:
                        sent_commands.append((cmd, payload))
                        if cmd in timeout_cmds:
                            raise TimeoutError(f"Timed out waiting for {cmd}")
                        if cmd in {"acc_unlock", "shoe_unlock", "tattoo_unlock", "menus_unlock", "anim_unlock", "park_anims_in_nba"}:
                            return {"ok": True, "cmd": cmd, "enabled": payload["enable"]}
                        if cmd in {"catalog_refresh", "shoe_catalog_refresh", "tattoo_catalog_refresh", "roster"}:
                            return {"ok": True, "cmd": cmd}
                        if cmd == "anim_get":
                            return {
                                "ok": True,
                                "slots": [
                                    {"name": k, "category": "jumpshot" if k == "shot_release" else "dunk", "value": v, "max": 218 if k == "shot_release" else 92}
                                    for k, v in anim_values.items()
                                ],
                            }
                        if cmd == "anim_set":
                            anim_values[payload["slot"]] = payload["value"]
                            return {"ok": True, "slot": payload["slot"], "value": payload["value"]}
                        if cmd == "anim_copy":
                            return {"ok": True, "copied": 79}
                        if cmd == "acc_get":
                            return {"ok": True, "accessories": dict(acc_values), "colors": dict(color_values)}
                        if cmd == "acc_set":
                            if payload["slot"].startswith("color_"):
                                color_values[payload["slot"]] = payload["value"]
                            else:
                                acc_values[payload["slot"]] = payload["value"]
                            return {"ok": True}
                        if cmd == "acc_copy":
                            return {"ok": True, "copied": 51}
                        if cmd == "shoe_get":
                            return {"ok": True, **shoe_state}
                        if cmd == "shoe_set":
                            side = payload["side"]
                            shoe_state[f"{side}_shoe_id"] = payload["shoe_id"]
                            if "custom_id" in payload:
                                shoe_state[f"{side}_shoe_custom_id"] = payload["custom_id"]
                            return {"ok": True}
                        if cmd == "shoe_copy":
                            return {"ok": True, "copied": 4}
                        if cmd == "tattoo_slots":
                            return {"ok": True, "count": len(tattoo_slots), "max_slots": 100, "slots": list(tattoo_slots)}
                        if cmd == "tattoo_inject":
                            entry = {
                                "slot": payload.get("slot", len(tattoo_slots)),
                                "zone": payload["zone"],
                                "tattoo_id": payload["tattoo_id"],
                                "x": payload.get("x", 0.0),
                                "y": payload.get("y", 0.0),
                                "scale_x": payload.get("scale", 0.25),
                                "scale_y": payload.get("scale", 0.25),
                                "rotation": payload.get("rotation", 0.0),
                            }
                            tattoo_slots.append(entry)
                            return {"ok": True, "slot": entry["slot"], "zone": entry["zone"], "tattoo_id": entry["tattoo_id"], "count": len(tattoo_slots)}
                        if cmd == "tattoo_remove":
                            slot_idx = payload["slot"]
                            del tattoo_slots[slot_idx]
                            return {"ok": True, "removed_slot": slot_idx, "count": len(tattoo_slots)}
                        if cmd == "tattoo_clear":
                            cleared = len(tattoo_slots)
                            tattoo_slots.clear()
                            return {"ok": True, "cleared": cleared}
                        raise AssertionError(f"Unexpected IPC command: {cmd}")

                return _MockClient()

            with patch("mod_cli.web_ui.IPCClient", side_effect=make_mock_client):
                server, thread, base_url = self._start_server(ipc_dir, remote_dir, backup_root)
                try:
                    # GET /
                    code, html = self._request(base_url, "GET", "/")
                    self.assertEqual(code, 200)
                    self.assertIn("NBA 2K17 Offline Mod Studio", html)
                    self.assertIn("Overview &amp; Unlocks", html)
                    self.assertIn("Animations &amp; Presets", html)
                    self.assertIn("Tattoos", html)
                    self.assertIn('data-unlock="park_anims_in_nba"', html)

                    # GET /api/status (offline)
                    code, st = self._request(base_url, "GET", "/api/status")
                    self.assertEqual(code, 200)
                    self.assertTrue(st["ok"])
                    self.assertFalse(st["active"])
                    self.assertTrue(st["config"]["unlock_career_menus"])
                    self.assertTrue(st["config"]["unlock_animations"])
                    self.assertFalse(st["config"]["enable_park_anims_in_nba"])

                    # POST /api/unlock offline (all 6 features)
                    for feature, cfg_key in (
                        ("accessories", "bypass_accessory_restrictions"),
                        ("shoes", "bypass_shoe_restrictions"),
                        ("tattoos", "unlock_tattoos_menu"),
                        ("menus", "unlock_career_menus"),
                        ("animations", "unlock_animations"),
                        ("park_anims_in_nba", "enable_park_anims_in_nba"),
                    ):
                        code, res = self._request(base_url, "POST", "/api/unlock", {"feature": feature, "enable": False})
                        self.assertEqual(code, 200)
                        self.assertFalse(res["applied_live"])
                        self.assertFalse(real_client.load_config()[cfg_key])
                    self.assertEqual(sent_commands, [])

                    # POST /api/unlock invalid input -> 400
                    code, err = self._request(base_url, "POST", "/api/unlock", {"feature": "invalid", "enable": True})
                    self.assertEqual(code, 400)
                    self.assertFalse(err["ok"])
                    code, err = self._request(base_url, "POST", "/api/unlock", {"feature": "menus", "enable": "yes"})
                    self.assertEqual(code, 400)

                    # Active game -> POST /api/unlock sends IPC for all 6 features
                    status_state["value"] = {"active": True, "state": "career_loaded", "myplayer_loaded": True, "player_count": 2}
                    for feature, expected_cmd in (
                        ("accessories", "acc_unlock"),
                        ("shoes", "shoe_unlock"),
                        ("tattoos", "tattoo_unlock"),
                        ("menus", "menus_unlock"),
                        ("animations", "anim_unlock"),
                        ("park_anims_in_nba", "park_anims_in_nba"),
                    ):
                        code, res = self._request(base_url, "POST", "/api/unlock", {"feature": feature, "enable": True})
                        self.assertEqual(code, 200)
                        self.assertTrue(res["applied_live"])
                        self.assertEqual(sent_commands[-1], (expected_cmd, {"enable": True}))

                    # GET /api/roster
                    code, res = self._request(base_url, "GET", "/api/roster?search=curry")
                    self.assertEqual(code, 200)
                    self.assertEqual(res["count"], 1)
                    self.assertEqual(res["players"][0]["name"], "Stephen Curry")

                    # GET /api/animations & POST /api/animations/set
                    code, res = self._request(base_url, "GET", "/api/animations")
                    self.assertEqual(code, 200)
                    self.assertEqual(len(res["slots"]), 2)

                    code, res = self._request(base_url, "POST", "/api/animations/set", {"slot": "dunk_1", "value": 45})
                    self.assertEqual(code, 200)
                    self.assertEqual(anim_values["dunk_1"], 45)

                    # Out of range -> 400
                    code, err = self._request(base_url, "POST", "/api/animations/set", {"slot": "dunk_1", "value": 999})
                    self.assertEqual(code, 400)
                    self.assertFalse(err["ok"])

                    # POST /api/animations/copy
                    code, res = self._request(base_url, "POST", "/api/animations/copy", {"from_index": 0})
                    self.assertEqual(code, 200)
                    self.assertEqual(res["copied"], 79)

                    # Presets: save -> list -> apply
                    code, res = self._request(base_url, "POST", "/api/presets/save", {"name": "curry_test"})
                    self.assertEqual(code, 200)
                    self.assertEqual(res["name"], "curry_test")

                    code, res = self._request(base_url, "GET", "/api/presets")
                    self.assertEqual(code, 200)
                    self.assertIn("curry_test", res["presets"])

                    anim_values["dunk_1"] = 0
                    code, res = self._request(base_url, "POST", "/api/presets/apply", {"name": "curry_test"})
                    self.assertEqual(code, 200)
                    self.assertEqual(anim_values["dunk_1"], 45)

                    # Invalid preset name -> 400, missing preset -> 404
                    code, _ = self._request(base_url, "POST", "/api/presets/save", {"name": "../bad"})
                    self.assertEqual(code, 400)
                    code, _ = self._request(base_url, "POST", "/api/presets/apply", {"name": "missing_preset"})
                    self.assertEqual(code, 404)

                    # Accessories
                    code, res = self._request(base_url, "GET", "/api/accessories")
                    self.assertEqual(code, 200)
                    self.assertEqual(res["accessories"]["headband"], 1)
                    code, res = self._request(base_url, "POST", "/api/accessories/set", {"slot": "color_0_home", "value": 3})
                    self.assertEqual(code, 200)
                    self.assertEqual(color_values["color_0_home"], 3)
                    code, _ = self._request(base_url, "POST", "/api/accessories/set", {"slot": "color_0_home", "value": 9})
                    self.assertEqual(code, 400)
                    code, res = self._request(base_url, "POST", "/api/accessories/copy", {"from_index": 1})
                    self.assertEqual(code, 200)

                    # Shoes
                    code, res = self._request(base_url, "GET", "/api/shoes?search=kobe")
                    self.assertEqual(code, 200)
                    self.assertEqual(res["home_shoe_id"], 42)
                    self.assertEqual(len(res["shoes"]), 1)

                    code, res = self._request(base_url, "POST", "/api/shoes/set", {"slot": "both", "shoe_id": 99, "custom_id": 1234})
                    self.assertEqual(code, 200)
                    self.assertEqual(shoe_state["home_shoe_id"], 99)
                    self.assertEqual(shoe_state["away_shoe_id"], 99)
                    self.assertEqual(shoe_state["home_shoe_custom_id"], 1234)
                    code, _ = self._request(base_url, "POST", "/api/shoes/set", {"slot": "home", "shoe_id": 99999})
                    self.assertEqual(code, 400)

                    # Tattoos
                    code, res = self._request(base_url, "GET", "/api/tattoos?search=rose")
                    self.assertEqual(code, 200)
                    self.assertEqual(res["count"], 1)
                    self.assertEqual(len(res["catalog"]), 1)

                    code, res = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/inject",
                        {"tattoo_id": 22, "zone": "chest", "x": 0.2, "y": -0.1, "scale": 0.3, "rotation": 10},
                    )
                    self.assertEqual(code, 200)
                    self.assertEqual(res["zone"], 2)
                    self.assertEqual(res["count"], 2)

                    code, _ = self._request(base_url, "POST", "/api/tattoos/inject", {"tattoo_id": 9999, "zone": "chest"})
                    self.assertEqual(code, 400)
                    code, _ = self._request(base_url, "POST", "/api/tattoos/inject", {"tattoo_id": 22, "zone": "invalid_zone"})
                    self.assertEqual(code, 400)

                    code, res = self._request(base_url, "POST", "/api/tattoos/remove", {"slot": 0})
                    self.assertEqual(code, 200)
                    self.assertEqual(res["count"], 1)

                    code, res = self._request(base_url, "POST", "/api/tattoos/clear", {})
                    self.assertEqual(code, 200)
                    self.assertEqual(res["cleared"], 1)

                    # Catalog refresh & Backup saves
                    code, res = self._request(base_url, "POST", "/api/catalog/refresh", {})
                    self.assertEqual(code, 200)
                    self.assertTrue(res["ok"])

                    code, res = self._request(base_url, "POST", "/api/backup-saves", {})
                    self.assertEqual(code, 200)
                    self.assertTrue(Path(res["backup_dir"]).is_dir())

                    # TimeoutError -> 503
                    timeout_cmds.add("anim_get")
                    code, err = self._request(base_url, "GET", "/api/animations")
                    self.assertEqual(code, 503)
                    self.assertFalse(err["ok"])
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2.0)

    def test_web_ui_dropdowns_and_enriched_labels(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ipc_dir = root / "mod_ipc"
            ipc_dir.mkdir(parents=True)
            (ipc_dir / "catalog_cache.json").write_text(
                json.dumps({"animations": [{"name": "shot_release", "options": {"17": "S. Curry"}}]}),
                encoding="utf-8",
            )
            real_client = IPCClient(ipc_dir)

            sent_ss_cmds: list[str] = []

            def fake_send_command(cmd: str, payload: dict | None = None, timeout_sec: float = 5.0) -> dict:
                sent_ss_cmds.append(cmd)
                if cmd == "anim_get":
                    return {
                        "ok": True,
                        "slots": [
                            {"name": "shot_timing", "category": "jumpshot", "value": 1, "max": 4},
                            {"name": "shot_release", "category": "jumpshot", "value": 17, "max": 20},
                        ],
                    }
                if cmd == "acc_get":
                    return {"ok": True, "accessories": {"headband": 1}, "colors": {"color_0_home": 2}}
                return {"ok": True}

            with patch.object(IPCClient, "send_command", side_effect=fake_send_command):
                server, thread, base_url = self._start_server(ipc_dir, root / "r", root / "b")
                try:
                    code, html = self._request(base_url, "GET", "/")
                    self.assertEqual(code, 200)
                    self.assertIn("slot-select", html)
                    self.assertNotIn('id="anim-val-${esc(s.name)}"', html)

                    code, anim_res = self._request(base_url, "GET", "/api/animations")
                    self.assertEqual(code, 200)
                    self.assertEqual(anim_res["slots"][0]["label"], "Release Timing")
                    self.assertEqual(anim_res["slots"][1]["label"], "Shooting Form")
                    self.assertEqual(anim_res["slots"][1]["options"][17]["label"], "S. Curry")

                    code, acc_res = self._request(base_url, "GET", "/api/accessories")
                    self.assertEqual(code, 200)
                    color_0 = [s for s in acc_res["slots"] if s["name"] == "color_0_home"][0]
                    self.assertEqual(color_0["label"], "Left Arm Item (Home Color)")
                    self.assertTrue(len(color_0["options"]) == 4)

                    # Superstar Packs tab & API
                    self.assertIn('data-tab="superstars"', html)
                    self.assertIn("superstar-grid", html)
                    self.assertNotIn('id="superstar-include-tattoos" type="checkbox" checked', html)
                    code, ss_res = self._request(base_url, "GET", "/api/superstars")
                    self.assertEqual(code, 200)
                    self.assertEqual(len(ss_res["packs"]), 10)

                    sent_ss_cmds.clear()
                    code, apply_full = self._request(
                        base_url,
                        "POST",
                        "/api/superstars/apply",
                        {"id": "michael_jordan", "include_tattoos": True},
                    )
                    self.assertEqual(code, 200)
                    self.assertEqual(apply_full["applied_animations"], 79)
                    self.assertGreater(apply_full["applied_accessories"], 0)
                    self.assertEqual(apply_full["applied_shoes"], 2)
                    self.assertEqual(apply_full["applied_tattoos"], 0)
                    self.assertNotIn("tattoo_clear", sent_ss_cmds)

                    sent_ss_cmds.clear()
                    code, apply_tat = self._request(
                        base_url,
                        "POST",
                        "/api/superstars/apply",
                        {"id": "lebron_james", "include_tattoos": True},
                    )
                    self.assertEqual(code, 200)
                    self.assertEqual(apply_tat["applied_animations"], 79)
                    self.assertEqual(apply_tat["applied_tattoos"], 4)
                    self.assertIn("tattoo_clear", sent_ss_cmds)

                    code, apply_anim = self._request(
                        base_url,
                        "POST",
                        "/api/superstars/apply",
                        {"id": "stephen_curry", "include_accessories": False, "include_shoes": False},
                    )
                    self.assertEqual(code, 200)
                    self.assertEqual(apply_anim["applied_animations"], 79)
                    self.assertEqual(apply_anim["applied_accessories"], 0)
                    self.assertEqual(apply_anim["applied_shoes"], 0)
                    self.assertEqual(apply_anim["applied_tattoos"], 0)

                    code, _ = self._request(base_url, "POST", "/api/superstars/apply", {"id": "nonexistent"})
                    self.assertEqual(code, 400)

                    # Tattoo Presets API & UI
                    self.assertIn("tattoo-presets-grid", html)
                    self.assertIn("/api/tattoos/presets/apply", html)
                    self.assertIn('data-tat-style="blackwork"', html)
                    self.assertIn('data-tat-scope="full_body"', html)
                    self.assertIn('data-tat-scope="legs_addon"', html)

                    code, tp_res = self._request(base_url, "GET", "/api/tattoos/presets")
                    self.assertEqual(code, 200)
                    self.assertTrue(tp_res["ok"])
                    self.assertEqual(tp_res["scope"], "upper_body")
                    self.assertEqual(set(tp_res["scopes"]), {"upper_body", "full_body", "sleeves_only", "legs_addon"})
                    self.assertEqual(len(tp_res["presets"]), 8)
                    self.assertEqual(tp_res["presets"][0]["id"], "japanese_irezumi_greyscale")
                    self.assertEqual(tp_res["presets"][0]["slot_count"], 65)

                    code, tp_sleeves = self._request(base_url, "GET", "/api/tattoos/presets?scope=sleeves_only")
                    self.assertEqual(code, 200)
                    self.assertEqual(tp_sleeves["scope"], "sleeves_only")
                    self.assertTrue(all(p["slot_count"] == 30 for p in tp_sleeves["presets"]))
                    self.assertTrue(all(p["zones"] == ["left_arm", "right_arm"] for p in tp_sleeves["presets"]))

                    code, _ = self._request(base_url, "GET", "/api/tattoos/presets?scope=bad_scope")
                    self.assertEqual(code, 400)

                    sent_ss_cmds.clear()
                    code, tp_apply = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/presets/apply",
                        {"id": "japanese_irezumi_greyscale"},
                    )
                    self.assertEqual(code, 200)
                    self.assertTrue(tp_apply["ok"])
                    self.assertEqual(tp_apply["applied_tattoos"], 65)
                    self.assertEqual(sent_ss_cmds[0], "tattoo_clear")
                    self.assertEqual(len(sent_ss_cmds), 66)

                    sent_ss_cmds.clear()
                    code, tp_keep = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/presets/apply",
                        {"id": "japanese_irezumi_greyscale", "clear_existing": False},
                    )
                    self.assertEqual(code, 200)
                    self.assertEqual(tp_keep["applied_tattoos"], 65)
                    self.assertNotIn("tattoo_clear", sent_ss_cmds)
                    self.assertEqual(len(sent_ss_cmds), 65)

                    sent_ss_cmds.clear()
                    code, tp_legs = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/presets/apply",
                        {"id": "tribal_geometry_blackwork", "scope": "legs_addon"},
                    )
                    self.assertEqual(code, 200)
                    self.assertEqual(tp_legs["scope"], "legs_addon")
                    self.assertEqual(tp_legs["applied_tattoos"], 30)
                    self.assertNotIn("tattoo_clear", sent_ss_cmds)
                    self.assertEqual(len(sent_ss_cmds), 30)

                    sent_ss_cmds.clear()
                    code, tp_full = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/presets/apply",
                        {"id": "japanese_irezumi_color", "scope": "full_body"},
                    )
                    self.assertEqual(code, 200)
                    self.assertEqual(tp_full["scope"], "full_body")
                    self.assertEqual(tp_full["applied_tattoos"], 95)
                    self.assertEqual(sent_ss_cmds[0], "tattoo_clear")
                    self.assertEqual(len(sent_ss_cmds), 96)

                    code, _ = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/presets/apply",
                        {"id": "nonexistent"},
                    )
                    self.assertEqual(code, 400)
                    code, _ = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/presets/apply",
                        {"id": "japanese_irezumi_greyscale", "scope": "bad_scope"},
                    )
                    self.assertEqual(code, 400)
                    code, _ = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/presets/apply",
                        {"id": "japanese_irezumi_greyscale", "clear_existing": "yes"},
                    )
                    self.assertEqual(code, 400)
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2.0)

    def test_web_ui_tattoo_preset_mid_apply_failure_returns_409(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ipc_dir = root / "mod_ipc"
            ipc_dir.mkdir(parents=True)
            inject_calls = 0

            def fake_send_command(cmd: str, payload: dict | None = None, timeout_sec: float = 5.0) -> dict:
                nonlocal inject_calls
                del payload, timeout_sec
                if cmd == "tattoo_clear":
                    return {"ok": True, "cleared": 1}
                if cmd == "tattoo_inject":
                    inject_calls += 1
                    if inject_calls >= 3:
                        return {"ok": False, "error": "slots_full"}
                    return {"ok": True, "slot": inject_calls - 1, "count": inject_calls}
                return {"ok": True}

            with patch.object(IPCClient, "send_command", side_effect=fake_send_command):
                server, thread, base_url = self._start_server(ipc_dir, root / "r", root / "b")
                try:
                    code, err = self._request(
                        base_url,
                        "POST",
                        "/api/tattoos/presets/apply",
                        {"id": "japanese_irezumi_greyscale"},
                    )
                    self.assertEqual(code, 409)
                    self.assertFalse(err["ok"])
                    self.assertEqual(err["error"], "slots_full")
                    self.assertEqual(err["applied_tattoos"], 2)
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2.0)


if __name__ == "__main__":
    unittest.main()
