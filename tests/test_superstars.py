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
            anims = pack["animations"]
            self.assertEqual(len(anims), 79)
            rel_id = anims["shot_release"]
            self.assertEqual(opts["shot_release"][rel_id], expected_name)
            for key, val in anims.items():
                if key.startswith(("dunk_", "park_dunk_")):
                    self.assertNotEqual(val, 0, f"{pack_id}.{key} must use 92 (None) instead of 0")
            self.assertIn(anims["park_walk"], opts["park_walk"])
            self.assertIn(anims["park_jog"], opts["park_jog"])
            self.assertIn(anims["park_flop"], opts["park_flop"])
            self.assertIn(anims["jumpshot_landing"], opts["jumpshot_landing"])
            self.assertIn(anims["park_idle_1"], opts["park_idle_1"])
            self.assertIn(anims["flashy_pass_1"], opts["flashy_pass_1"])
            self.assertIn(anims["postgame_celeb_1"], opts["postgame_celeb_1"])

        mj = get_superstar_pack("michael_jordan")
        self.assertEqual(mj["animations"]["contact_dunk_1"], 1)
        self.assertEqual(mj["animations"]["contact_dunk_2"], 1)
        self.assertEqual(mj["animations"]["contact_dunk_3"], 1)

        shaq = get_superstar_pack("shaquille_oneal")
        self.assertGreater(shaq["animations"]["rhythm_dribble"], 0)
        self.assertGreater(shaq["animations"]["post_hook"], 0)
        self.assertGreater(shaq["animations"]["park_dunk_1"], 0)
        self.assertEqual(shaq["animations"]["contact_dunk_bigman"], 1)
        self.assertEqual(opts["dunk_1"][92], "None")

        with self.assertRaises(ValueError):
            get_superstar_pack("unknown_player")


if __name__ == "__main__":
    unittest.main()
