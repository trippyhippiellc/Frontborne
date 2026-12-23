"""M4A1 V3 Gunsmith data tests: GS174 Cross Reticle part, V3 module/socket table, budgets, skin.

Run from game/service:  python3 -m unittest test_gunsmith_v3
"""

import json
import sys
import unittest
from pathlib import Path

SERVICE = Path(__file__).resolve().parent
GAME = SERVICE.parent
if str(SERVICE) not in sys.path:
    sys.path.insert(0, str(SERVICE))

import catalog_attachments as ca  # noqa: E402
from catalog import WEAPON_BY_CODE  # noqa: E402

SLOTS = ("receiver", "barrel", "muzzle", "handguard", "underbarrel", "rear_grip", "stock",
         "magazine", "ammo", "optic", "reticle", "laser", "skin", "charm")
COPIED = ("price", "unlock_level", "colour", "starter", "zoom", "reticle", "sound", "changes")
BUDGETS = {"fp": 20000, "tp": 14000, "icon": 3000}


def all_parts():
    parts = {}
    files = [GAME / "data" / "gunsmith_parts.json"] + sorted((GAME / "data").glob("gunsmith_parts_*.json"))
    for f in files:
        for p in json.loads(f.read_text(encoding="utf-8")).get("parts", []):
            parts[p["code"]] = p
    return parts


class GunsmithV3Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v3 = json.loads((GAME / "data" / "gunsmith_parts_v3.json").read_text(encoding="utf-8"))
        cls.parts = all_parts()
        cls.mods = {m["module"]: m for m in cls.v3["modules"]}

    def test_catalog_has_50_parts_and_four_reticles(self):
        self.assertEqual(len(ca.ATTACHMENTS), 50)
        self.assertEqual(len(self.parts), 50)
        self.assertEqual(len({a["code"] for a in ca.ATTACHMENTS}), 50)
        self.assertEqual(len({a["id"] for a in ca.ATTACHMENTS}), 50)
        reticles = sorted(a["code"] for a in ca.ATTACHMENTS if a["slot"] == "reticle")
        self.assertEqual(reticles, ["GS171", "GS172", "GS173", "GS174"])
        self.assertEqual(ca.STARTER_ATTACHMENTS, ["GS101", "GS151", "GS171", "GS181"])

    def test_cross_reticle_part_gs174(self):
        raw = self.parts["GS174"]
        a = ca.ATTACHMENT_BY_CODE["GS174"]
        base = self.parts["GS173"]
        self.assertEqual(a["id"], 7174)
        self.assertEqual(a["name"], "Cross Reticle")
        self.assertEqual(a["slot"], "reticle")
        self.assertEqual(a["asset"], "gs_reticle_m4_cross")
        self.assertTrue(a["cosmetic"])
        self.assertEqual(a["change_count"], 0)
        self.assertTrue(all(v == 0.0 for v in a["changes"].values()))
        self.assertIn("m4a1", a["platforms"])
        self.assertTrue(ca.compatible(a, WEAPON_BY_CODE["A006"]))
        for f in ("price", "unlock_level", "colour", "starter", "zoom", "reticle", "sound"):
            self.assertEqual(raw[f], base[f], f)
        self.assertEqual(a["price"], 80)
        self.assertEqual(a["unlock_level"], 0)
        self.assertEqual(a["color"], "#8FE36A")
        self.assertFalse(a["starter"])
        self.assertEqual(a["zoom"], 1.0)
        self.assertEqual(raw["changes"], base["changes"])
        self.assertEqual(ca.ATTACHMENT_BY_ID[7174]["code"], "GS174")

    def test_cross_reticle_selectable_in_kit(self):
        owned = set(self.parts)
        slots = {"receiver": "GS101", "barrel": "GS111", "muzzle": "AT204", "handguard": "GS121",
                 "underbarrel": "AT301", "rear_grip": "GS131", "stock": "GS141", "magazine": "AT401",
                 "optic": "AT101", "reticle": "GS174", "laser": "GS161", "skin": "GS182", "charm": "GS191"}
        clean = ca.normalize_kit(WEAPON_BY_CODE["A006"], slots, owned)
        # 8 gameplay parts in the kit, limit 5: receiver..underbarrel stay, the rest in slot order go.
        self.assertEqual(ca.gameplay_count(clean), 5)
        for slot in ("receiver", "barrel", "muzzle", "handguard", "underbarrel"):
            self.assertEqual(clean.get(slot), slots[slot], slot)
        for slot in ("rear_grip", "stock", "magazine", "optic", "laser"):
            self.assertNotIn(slot, clean, slot)
        # reticle/skin/charm are cosmetic: kept and do not count toward the limit of 5.
        self.assertEqual(clean.get("reticle"), "GS174")
        self.assertEqual(clean.get("skin"), "GS182")
        self.assertEqual(clean.get("charm"), "GS191")
        # Not owned: dropped like any other part.
        self.assertNotIn("reticle", ca.normalize_kit(WEAPON_BY_CODE["A006"], {"reticle": "GS174"}, set()))

    def test_v3_module_and_socket_table(self):
        sockets = self.v3["sockets"]
        self.assertEqual(len(sockets), 14)
        for name, pos in sockets.items():
            self.assertTrue(name.startswith("Socket_"))
            self.assertEqual(len(pos), 3)
        self.assertEqual(len(self.v3["modules"]), 17)
        self.assertEqual(self.v3["unmapped_modules"], [])
        self.assertEqual(self.v3["errors"], [])
        self.assertEqual(self.v3["covers_weapon"], "A006")
        self.assertEqual(self.v3["slots"], list(SLOTS))
        seen = set()
        for m in self.v3["modules"]:
            self.assertNotIn(m["module"], seen)
            seen.add(m["module"])
            self.assertIn(m["slot"], SLOTS)
            p = self.parts[m["gunsmith_code"]]
            self.assertEqual(p["id"], m["gunsmith_part_id"], m["module"])
            self.assertEqual(p["slot"], m["slot"], m["module"])
            self.assertEqual(p["asset"], m["gunsmith_asset"], m["module"])
            self.assertIn("m4a1", p["platforms"])
            self.assertTrue(m["mapped"])
            self.assertTrue(m["socket"] == "M4A1_ROOT" or m["socket"] in sockets, m["module"])
            self.assertTrue(m["files"]["lma"].endswith(".lma") and m["files"]["dds"].endswith(".dds"))
            self.assertGreater(m["tris"], 0)
            self.assertRegex(m["texture_stem"], r"^m4v3_")
            self.assertEqual(m["part_values"]["changes"], p["changes"])
            for f in COPIED[1:]:
                self.assertEqual(m["part_values"][f], p[f], f"{m['module']}.{f}")

    def test_module_sockets_follow_their_slot(self):
        expect = {"receiver": "M4A1_ROOT", "muzzle": "Socket_Muzzle", "underbarrel": "Socket_Underbarrel",
                  "rear_grip": "Socket_RearGrip", "stock": "Socket_Stock", "magazine": "Socket_Magazine",
                  "optic": "Socket_Optic", "reticle": "Socket_Reticle"}
        for m in self.v3["modules"]:
            self.assertEqual(m["socket"], expect[m["slot"]], m["module"])
        by_slot = {}
        for m in self.v3["modules"]:
            by_slot.setdefault(m["slot"], []).append(m["gunsmith_code"])
        self.assertEqual(sorted(by_slot["reticle"]), ["GS171", "GS172", "GS173", "GS174"])

    def test_new_part_entry_and_values_copy(self):
        self.assertEqual([p["code"] for p in self.v3["parts"]], ["GS174"])
        cross = self.mods["reticle_CROSS"]
        self.assertEqual(cross["gunsmith_code"], "GS174")
        self.assertEqual(cross["gunsmith_part_id"], 7174)
        self.assertTrue(cross["new_part"])
        self.assertEqual(cross["uses_part_values_of"], "GS173")
        self.assertEqual(cross["part_values"], {f: self.parts["GS173"][f] for f in COPIED})
        self.assertEqual(self.parts["GS174"]["asset"], "gs_reticle_m4_cross")
        self.assertEqual(self.parts["GS174"]["name"], "Cross Reticle")

    def test_skin_is_one_finish_gs182(self):
        skin = self.v3["skin"]
        self.assertEqual(skin["part_code"], "GS182")
        self.assertEqual(skin["part_id"], 7182)
        self.assertEqual(skin["asset"], "gs_skin_m4_desert_tan")
        self.assertEqual(self.parts["GS182"]["slot"], "skin")
        self.assertNotIn("skin", [m["slot"] for m in self.v3["modules"]])
        self.assertIn("new bake", skin["note"].lower())
        self.assertNotIn("skin", self.v3["slots_without_v3_geometry"])

    def test_budgets_and_tp_decimation(self):
        self.assertEqual(self.v3["budgets"], BUDGETS)
        assets = self.v3["assets"]
        self.assertEqual(sorted(assets), ["default", "fp", "icon", "tp"])
        self.assertLessEqual(assets["fp"]["tris"], 20000)
        self.assertLessEqual(assets["tp"]["tris"], 14000)
        self.assertLessEqual(assets["icon"]["tris"], 3000)
        self.assertEqual(assets["fp"]["tris"], 20000)
        self.assertEqual(assets["tp"]["tris"], 14000)
        self.assertEqual(assets["icon"]["tris"], 3000)
        self.assertEqual(assets["fp"]["atlas_size"], 2048)
        self.assertEqual(assets["tp"]["atlas_size"], 1024)
        self.assertEqual(assets["icon"]["atlas_size"], 256)
        self.assertGreater(assets["tp"]["tris_before_budget"], assets["tp"]["tris"])
        self.assertTrue(all(a["validate_ok"] for a in assets.values()))
        self.assertTrue(all(m["validate_ok"] for m in self.v3["modules"]))


if __name__ == "__main__":
    unittest.main()
