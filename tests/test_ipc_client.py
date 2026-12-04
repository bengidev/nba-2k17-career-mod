#!/usr/bin/env python3
"""Unit tests for mod_cli.ipc_client."""

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from mod_cli.ipc_client import IPCClient


class TestIPCClient(unittest.TestCase):
    def test_send_command_matches_req_id_and_ignores_stale_response(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ipc_dir = Path(td) / "mod_ipc"
            ipc_dir.mkdir(parents=True)
            response_path = ipc_dir / "response.json"
            command_path = ipc_dir / "command.json"

            # Pre-seed stale response with an old req_id.
            response_path.write_text(
                json.dumps({"req_id": "stale-old-id", "ok": True, "value": "stale"}),
                encoding="utf-8",
            )

            client = IPCClient(ipc_dir, timeout_sec=2.0)
            errors: list[BaseException] = []

            def responder() -> None:
                try:
                    deadline = time.monotonic() + 1.5
                    while time.monotonic() < deadline:
                        if command_path.exists():
                            cmd_data = json.loads(command_path.read_text(encoding="utf-8"))
                            req_id = cmd_data["req_id"]
                            # Slight delay to ensure client polls while stale response is still present.
                            time.sleep(0.08)
                            tmp = response_path.with_name("response.json.tmp")
                            tmp.write_text(
                                json.dumps(
                                    {
                                        "req_id": req_id,
                                        "ok": True,
                                        "cmd": cmd_data["cmd"],
                                        "payload": cmd_data["payload"],
                                    }
                                ),
                                encoding="utf-8",
                            )
                            os.replace(tmp, response_path)
                            return
                        time.sleep(0.01)
                except BaseException as exc:  # pragma: no cover
                    errors.append(exc)

            worker = threading.Thread(target=responder, daemon=True)
            worker.start()

            resp = client.send_command("anim_get", {"slot": 0})
            worker.join(timeout=2.0)

            self.assertEqual(errors, [])
            self.assertTrue(resp["ok"])
            self.assertEqual(resp["cmd"], "anim_get")
            self.assertEqual(resp["payload"], {"slot": 0})
            self.assertNotEqual(resp["req_id"], "stale-old-id")
            self.assertEqual([p.name for p in ipc_dir.iterdir() if p.name.endswith(".tmp")], [])

    def test_send_command_timeout_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ipc_dir = Path(td) / "mod_ipc"
            ipc_dir.mkdir(parents=True)
            (ipc_dir / "response.json").write_text(
                json.dumps({"req_id": "old-req-id", "ok": True}),
                encoding="utf-8",
            )

            client = IPCClient(ipc_dir, timeout_sec=0.2)
            with self.assertRaises(TimeoutError) as ctx:
                client.send_command("status")
            self.assertIn("status", str(ctx.exception))

    def test_default_config_and_myplayer_not_loaded_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ipc_dir = Path(td) / "mod_ipc"
            client = IPCClient(ipc_dir, timeout_sec=1.0)

            default_cfg = client.load_config()
            self.assertEqual(
                default_cfg,
                {
                    "bypass_accessory_restrictions": True,
                    "bypass_shoe_restrictions": True,
                    "unlock_tattoos_menu": True,
                    "unlock_career_menus": True,
                    "unlock_animations": True,
                    "enable_park_anims_in_nba": False,
                },
            )

            updated_cfg = dict(default_cfg)
            updated_cfg["bypass_shoe_restrictions"] = False
            client.save_config(updated_cfg)
            self.assertEqual(client.load_config(), updated_cfg)
            self.assertEqual([p.name for p in ipc_dir.iterdir() if p.name.endswith(".tmp")], [])

            command_path = ipc_dir / "command.json"
            response_path = ipc_dir / "response.json"

            def respond_not_loaded() -> None:
                deadline = time.monotonic() + 1.0
                while time.monotonic() < deadline:
                    if command_path.exists():
                        req_id = json.loads(command_path.read_text(encoding="utf-8"))["req_id"]
                        response_path.write_text(
                            json.dumps({"req_id": req_id, "ok": False, "error": "myplayer_not_loaded"}),
                            encoding="utf-8",
                        )
                        return
                    time.sleep(0.01)

            worker = threading.Thread(target=respond_not_loaded, daemon=True)
            worker.start()
            resp = client.send_command("acc_get")
            worker.join(timeout=1.0)

            self.assertEqual(resp["ok"], False)
            self.assertEqual(resp["error"], "myplayer_not_loaded")

    def test_preset_save_load_list(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ipc_dir = Path(td) / "mod_ipc"
            client = IPCClient(ipc_dir)

            self.assertEqual(client.list_presets(), [])

            curry_data = {"animations": {"shot_form": 17}, "shoes": {"id": 42}}
            kobe_data = {"animations": {"shot_form": 8}, "accessories": {"arm_sleeve": 1}}

            curry_path = client.save_preset("steph_curry", curry_data)
            client.save_preset("kobe_bryant", kobe_data)

            self.assertEqual(curry_path, ipc_dir / "presets" / "steph_curry.json")
            self.assertTrue(curry_path.is_file())
            self.assertEqual(client.load_preset("steph_curry"), curry_data)
            self.assertEqual(client.load_preset("kobe_bryant"), kobe_data)
            self.assertEqual(client.list_presets(), ["kobe_bryant", "steph_curry"])
            self.assertEqual(
                [p.name for p in (ipc_dir / "presets").iterdir() if p.name.endswith(".tmp")],
                [],
            )

            with self.assertRaises(FileNotFoundError):
                client.load_preset("nonexistent")
            with self.assertRaises(ValueError):
                client.save_preset("../escape", {})

    def test_read_status_missing_and_present(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ipc_dir = Path(td) / "mod_ipc"
            client = IPCClient(ipc_dir)

            self.assertIsNone(client.read_status())

            ipc_dir.mkdir(parents=True)
            status_payload = {"state": "career_loaded", "myplayer_name": "Freq"}
            (ipc_dir / "status.json").write_text(json.dumps(status_payload), encoding="utf-8")

            self.assertEqual(client.read_status(), status_payload)


if __name__ == "__main__":
    unittest.main()
