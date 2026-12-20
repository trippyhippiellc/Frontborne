"""Modular weapon (Gunsmith) shop, ownership, loadout picking and server profile tests.

Run from game/service:  python3 -m unittest test_attachments
"""

import base64
import hashlib
import json
import secrets
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

import ed25519
import frontborne_service as svc
from catalog import WEAPON_BY_CODE
from catalog_attachments import (ATTACHMENTS, ATTACH_SLOTS, ATTACHMENT_BY_CODE, PART_LIMIT, STARTER_ATTACHMENTS,
                                 compatible, gameplay_count, normalize_kit, part_limit)

EXPECTED_SLOTS = ("receiver", "barrel", "muzzle", "handguard", "underbarrel", "rear_grip", "stock",
                  "magazine", "ammo", "optic", "reticle", "laser", "skin", "charm")
COSMETIC_SLOTS = ("reticle", "skin", "charm")
STAT_KEYS = ("damage", "accuracy", "recoil_control", "mobility", "handling", "ads_time", "reload_time", "magazine_capacity")


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")

    def call(self, method, path, body=None, token=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, json.loads(res.read().decode("utf-8")), dict(res.headers)
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8")), dict(err.headers)


def server_headers(seed, server_id, method, path, raw_body):
    t = str(int(svc.now()))
    nonce = secrets.token_hex(8)
    sha = hashlib.sha256(raw_body).hexdigest()
    message = "\n".join([method, path, t, nonce, sha]).encode("utf-8")
    sig = ed25519.sign(message, seed)
    return {
        "X-TVAS-Server": str(server_id),
        "X-TVAS-Time": t,
        "X-TVAS-Nonce": nonce,
        "X-TVAS-Sig": base64.b64encode(sig).decode("ascii"),
    }


class AttachmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.httpd = svc.make_service("127.0.0.1", 0, self.tmp.name, register_code="secret-code", verbose=False)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.c = Client("http://127.0.0.1:%d/" % self.port)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def register(self, name="alice", coins=3000):
        code, body, _ = self.c.call("POST", "/v1/account/create", {"username": name, "password": "secret1"})
        self.assertEqual(code, 200, body)
        aid = body["me"]["id"]
        with self.httpd.store.lock:
            self.httpd.store.db["accounts"][str(aid)]["coins"] = coins
            self.httpd.store.save()
        return body["token"], aid

    def buy(self, token, code):
        return self.c.call("POST", "/v1/shop/buy", {"item": code}, token=token)

    def test_catalog_has_fourteen_slots_and_data_parts(self):
        self.assertEqual(tuple(ATTACH_SLOTS), EXPECTED_SLOTS)
        self.assertEqual(len(ATTACH_SLOTS), 14)
        for slot in ATTACH_SLOTS:
            items = [a for a in ATTACHMENTS if a["slot"] == slot]
            self.assertGreaterEqual(len(items), 1, slot)
        codes = [a["code"] for a in ATTACHMENTS]
        ids = [a["id"] for a in ATTACHMENTS]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ATTACHMENTS), 40)
        for a in ATTACHMENTS:
            self.assertTrue(a["name"] and a["color"].startswith("#") and a["asset"], a["code"])
            self.assertTrue(a["platforms"], a["code"])
            self.assertEqual(set(a["changes"]), set(STAT_KEYS))
            self.assertGreaterEqual(a["unlock_level"], 0)
            if a["slot"] in COSMETIC_SLOTS:
                self.assertTrue(a["cosmetic"], a["code"])
                self.assertEqual(a["change_count"], 0, a["code"])
                self.assertEqual(a["price"] >= 0, True)
            else:
                self.assertFalse(a["cosmetic"], a["code"])
        # The M4A1 reference platform has parts in every slot, and the base parts are free starters.
        m4 = WEAPON_BY_CODE["A006"]
        for slot in ATTACH_SLOTS:
            fits = [a for a in ATTACHMENTS if a["slot"] == slot and compatible(a, m4)]
            self.assertTrue(fits, "m4a1 has no part for " + slot)
        self.assertEqual(sorted(STARTER_ATTACHMENTS), ["GS101", "GS151", "GS171", "GS181"])
        # A zero-stat gameplay part exists (standard receiver) and cosmetic parts change nothing.
        self.assertEqual(ATTACHMENT_BY_CODE["GS101"]["change_count"], 0)
        self.assertEqual(ATTACHMENT_BY_CODE["GS191"]["changes"]["damage"], 0)
        self.assertEqual(PART_LIMIT, 5)
        self.assertEqual(part_limit("Battle Royale"), 5)

    def test_shop_buy_own_and_duplicate(self):
        token, _ = self.register()
        code, shop, _ = self.c.call("GET", "/v1/shop", token=token)
        self.assertEqual(code, 200)
        by_code = {i["code"]: i for i in shop["items"]}
        for a in ATTACHMENTS:
            entry = by_code[a["code"]]
            self.assertEqual(entry["kind"], "attachment")
            self.assertEqual(entry["slot"], a["slot"])
            self.assertEqual(entry["price"], a["price"])
            self.assertEqual(entry["color"], a["color"])
            self.assertEqual(entry["platforms"], a["platforms"])
            self.assertEqual(entry["mods"]["damage"], a["changes"]["damage"])
            self.assertEqual(entry["asset"], a["asset"])
            self.assertEqual(entry["owned"], a["starter"])
        # Starter parts are already owned.
        code, body, _ = self.buy(token, "GS101")
        self.assertEqual(code, 409, body)
        code, body, _ = self.c.call("POST", "/v1/account/create", {"username": "bob", "password": "secret1"})
        self.assertEqual(code, 200, body)
        self.assertIn("GS101", body["me"]["owned_attachments"])
        self.assertIn("GS171", body["me"]["owned_attachments"])
        code, body, _ = self.buy(token, "AT204")
        self.assertEqual(code, 200, body)
        self.assertIn("AT204", body["me"]["owned_attachments"])
        self.assertNotIn("AT204", body["me"]["owned_items"])
        self.assertEqual(body["me"]["coins"], 3000 - by_code["AT204"]["price"])
        self.assertIn("AT204", body["me"]["record"]["owned_attachments"])
        code, body, _ = self.buy(token, "AT204")
        self.assertEqual(code, 409, body)
        # Buying by numeric id also resolves to the part.
        code, body, _ = self.buy(token, "7001")
        self.assertEqual(code, 200, body)
        self.assertIn("AT101", body["me"]["owned_attachments"])
        code, body, _ = self.buy(token, "7102")
        self.assertEqual(code, 200, body)
        self.assertIn("GS102", body["me"]["owned_attachments"])
        # Not enough coins.
        with self.httpd.store.lock:
            self.httpd.store.db["accounts"][str(body["me"]["id"])]["coins"] = 1
            self.httpd.store.save()
        code, body, _ = self.buy(token, "AT105")
        self.assertEqual(code, 402, body)

    def test_equip_validation_limit_and_persistence(self):
        token, aid = self.register(coins=5000)
        # Not owned yet.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"receiver": "GS102"}}}, token=token)
        self.assertEqual(code, 400, body)
        for c in ("GS102", "GS111", "GS172", "GS191", "AT101", "AT201", "AT204", "AT303", "AT401"):
            code, body, _ = self.buy(token, c)
            self.assertEqual(code, 200, body)
        # Wrong slot.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"optic": "AT201"}}}, token=token)
        self.assertEqual(code, 400, body)
        # Incompatible platform: the sniper-only scope does not fit the M4A1.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"optic": "AT104"}}}, token=token)
        self.assertEqual(code, 400, body)
        # A part that fits only the M4A1 does not fit the AWP (owned weapon needed first).
        code, body, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A006", "A002", "K001", "A010", "", ""]}, token=token)
        self.assertEqual(code, 200, body)
        # Unknown slot name.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"sight": "AT101"}}}, token=token)
        self.assertEqual(code, 400, body)
        # Six gameplay parts is over the limit of 5.
        six = {"A006": {"receiver": "GS102", "barrel": "GS111", "muzzle": "AT204", "underbarrel": "AT303",
                        "magazine": "AT401", "optic": "AT101"}}
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": six}, token=token)
        self.assertEqual(code, 400, body)
        # Five gameplay parts plus three cosmetic parts is accepted (cosmetics do not count).
        valid = {"A006": {"receiver": "GS102", "barrel": "GS111", "muzzle": "AT204", "underbarrel": "AT303",
                          "magazine": "AT401", "reticle": "GS172", "skin": "GS181", "charm": "GS191"},
                 "A002": {"muzzle": "AT201"}}
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": valid}, token=token)
        self.assertEqual(code, 200, body)
        self.assertEqual(body["attachments"]["A006"]["muzzle"], "AT204")
        self.assertEqual(body["attachments"]["A006"]["reticle"], "GS172")
        self.assertEqual(body["attachments"]["A002"]["muzzle"], "AT201")
        self.assertEqual(body["me"]["record"]["attachments"], body["attachments"])
        self.assertEqual(gameplay_count(body["attachments"]["A006"]), 5)
        # Saving the weapons alone keeps the parts.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"weapons": ["A006", "A002", "K001", "A010", "", ""]}, token=token)
        self.assertEqual(code, 200, body)
        self.assertIn("A006", body["me"]["attachments"])
        # Clearing one slot.
        code, body, _ = self.c.call("POST", "/v1/loadout", {"attachments": {"A006": {"muzzle": ""}}}, token=token)
        self.assertEqual(code, 200, body)
        self.assertNotIn("muzzle", body["me"]["attachments"]["A006"])
        self.assertEqual(body["me"]["attachments"]["A006"]["receiver"], "GS102")
        self.assertEqual(body["me"]["attachments"]["A006"]["reticle"], "GS172")
        # The signed game-server profile carries the parts for the match.
        seed = b"\x51" * 32
        pub = ed25519.public_key(seed).hex()
        code, body, _ = self.c.call("POST", "/v1/server/redeem", {"code": "secret-code", "pubkey": pub})
        self.assertEqual(code, 200, body)
        raw = json.dumps({"account": aid}).encode("utf-8")
        headers = server_headers(seed, body["server_id"], "POST", "/v1/server/profile", raw)
        req = urllib.request.Request(self.c.base + "/v1/server/profile", data=raw, method="POST")
        req.add_header("Content-Type", "application/json")
        for k, v in headers.items():
            req.add_header(k, v)
        with urllib.request.urlopen(req, timeout=10) as res:
            prof = json.loads(res.read().decode("utf-8"))
        rec = prof["record"]
        self.assertEqual(rec["attachments"]["A006"]["receiver"], "GS102")
        self.assertEqual(rec["attachments"]["A006"]["reticle"], "GS172")
        self.assertNotIn("muzzle", rec["attachments"]["A006"])
        self.assertEqual(rec["attachments"]["A002"]["muzzle"], "AT201")
        self.assertIn("GS102", rec["owned_attachments"])
        self.assertIn("GS101", rec["owned_attachments"])

    def test_normalize_cleans_saved_kits(self):
        m4 = WEAPON_BY_CODE["A006"]
        owned = ["GS101", "GS102", "GS111", "GS151", "AT204"]
        slots = {"receiver": "GS102", "barrel": "GS111", "ammo": "GS151", "muzzle": "AT204",
                 "optic": "AT101", "skin": "GS181"}
        clean = normalize_kit(m4, slots, owned)
        self.assertEqual(clean, {"receiver": "GS102", "barrel": "GS111", "ammo": "GS151", "muzzle": "AT204"})
        self.assertEqual(gameplay_count(clean), 4)

    def test_compatibility_helper(self):
        optic_sniper = ATTACHMENT_BY_CODE["AT104"]
        self.assertTrue(compatible(optic_sniper, WEAPON_BY_CODE["B301"]))
        self.assertFalse(compatible(optic_sniper, WEAPON_BY_CODE["A006"]))
        choke = ATTACHMENT_BY_CODE["AT206"]
        self.assertTrue(compatible(choke, WEAPON_BY_CODE["A022"]))
        self.assertFalse(compatible(choke, WEAPON_BY_CODE["A006"]))
        m4_part = ATTACHMENT_BY_CODE["GS102"]
        self.assertTrue(compatible(m4_part, WEAPON_BY_CODE["A006"]))
        self.assertFalse(compatible(m4_part, WEAPON_BY_CODE["A013"]))
        self.assertFalse(compatible(m4_part, WEAPON_BY_CODE["K001"]))


if __name__ == "__main__":
    unittest.main()
