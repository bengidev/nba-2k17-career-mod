import unittest
from pathlib import Path

from mod_cli.catalog import extract_static_option_labels
from mod_cli.superstars import (
    SUPERSTAR_PACKS,
    get_superstar_pack,
    list_superstar_packs,
    validate_all_superstar_packs,
)

ROOT = Path(__file__).resolve().parent.parent


class TestSuperstars(unittest.TestCase):
    def test_all_10_packs_validate_and_match_real_player_labels(self):
        self.assertEqual(len(SUPERSTAR_PACKS), 10)
        self.assertEqual(len(list_superstar_packs()), 10)
        validate_all_superstar_packs()

        opts = extract_static_option_labels(
            exe_bak_path=ROOT / "NBA 2K17" / "NBA2K17.exe.bak",
            game_dir=ROOT / "NBA 2K17",
        )
        expected_releases = {
            "michael_jordan": "M. Jordan",
            "kobe_bryant": "K. Bryant",
            "stephen_curry": "S. Curry",
            "lebron_james": "L. James",
            "kevin_durant": "K. Durant",
            "kyrie_irving": "K. Irving",
            "russell_westbrook": "R. Westbrook",
            "james_harden": "J. Harden",
            "dwyane_wade": "D. Wade",
            "shaquille_oneal": "S. O'Neal",
        }
        for pack_id, expected_name in expected_releases.items():
            pack = get_superstar_pack(pack_id)
            rel_id = pack["animations"]["shot_release"]
            self.assertEqual(opts["shot_release"][rel_id], expected_name)

        with self.assertRaises(ValueError):
            get_superstar_pack("unknown_player")


if __name__ == "__main__":
    unittest.main()
