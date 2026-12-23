"""Tests for the Dev Console registry validation (content pipeline diagnostics)."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import app as console_app  # noqa: E402
import sfexport as sx  # noqa: E402


class ValidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.layer = self.root / "devdata"
        self.reg_path = self.root / "dev_registry.json"
        sx.layer_put_file(self.layer, "force", "x/dev/props/crate.lma", b"LMA ")
        sx.layer_put_file(self.layer, "sound", "x/dev/sound/boom.wav", b"RIFF")
        sx.layer_put_file(self.layer, "weapon", "x/dev/bhw/sf_a_test/sf_a_g_test.lma", b"LMA ")

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_registry_is_valid(self):
        out = sx.validate_registry(sx.new_registry(), self.layer)
        self.assertTrue(out["ok"], out["errors"])

    def test_not_an_object_is_an_error(self):
        out = sx.validate_registry([], self.layer)
        self.assertFalse(out["ok"])

    def test_missing_sections_must_be_lists(self):
        out = sx.validate_registry({"version": 1, "props": {}}, self.layer)
        self.assertFalse(out["ok"])
        self.assertTrue(any("props" in e for e in out["errors"]))

    def test_prop_errors_and_warnings(self):
        reg = sx.new_registry()
        reg["props"] = [
            {"id": "p1", "name": "p1", "model": "x/dev/props/crate", "behaviour": "weapon_spawn", "weapon": "", "map": "kabul"},
            {"id": "p2", "name": "p2", "model": "x/dev/props/missing", "behaviour": "teleport", "map": "kabul"},
            {"id": "p3", "name": "p3", "model": "x/dev/props/crate.lma", "behaviour": "static", "map": "", "x": "bad"},
        ]
        out = sx.validate_registry(reg, self.layer)
        self.assertFalse(out["ok"])
        errs = " | ".join(out["errors"])
        self.assertIn("unknown behaviour 'teleport'", errs)
        self.assertIn("missing.lma", errs)
        self.assertIn("x is not a number", errs)
        warn = " | ".join(out["warnings"])
        self.assertIn("no weapon code", warn)
        self.assertIn("no map", warn)
        self.assertIn("should not have an extension", warn)

    def test_duplicate_names_warn(self):
        reg = sx.new_registry()
        reg["props"] = [
            {"id": "dup", "name": "a", "model": "x/dev/props/crate", "behaviour": "static", "map": "m"},
            {"id": "dup", "name": "b", "model": "x/dev/props/crate", "behaviour": "static", "map": "m"},
        ]
        out = sx.validate_registry(reg, self.layer)
        self.assertTrue(any("duplicate id" in w for w in out["warnings"]), out["warnings"])

    def test_assets_must_reference_existing_entries(self):
        reg = sx.new_registry()
        reg["assets"] = [{"name": "ghost", "type": "weapon"}]
        out = sx.validate_registry(reg, self.layer)
        self.assertFalse(out["ok"])
        self.assertTrue(any("weapon entry does not exist" in e for e in out["errors"]))

    def test_texture_and_sound_layer_references(self):
        reg = sx.new_registry()
        reg["textures"] = [{"name": "t1", "file": "x/dev/bhw/t1.png", "pack": "weapon"}]
        reg["sounds"] = [{"name": "s1", "output": {"file": "x/dev/sound/boom.wav"}},
                         {"name": "s2", "output": {"file": "x/dev/sound/none.wav"}}]
        out = sx.validate_registry(reg, self.layer)
        errs = " | ".join(out["errors"])
        self.assertIn("t1.png", errs)
        self.assertIn("none.wav", errs)
        self.assertNotIn("boom.wav", errs)

    def test_weapon_model_folder_check(self):
        reg = sx.new_registry()
        reg["weapons"] = [
            {"name": "test", "code": "x:dev:test", "model": "x/dev/bhw/sf_a_test", "template": "ak74"},
            {"name": "gone", "code": "x:dev:gone", "model": "x/dev/bhw/sf_a_gone", "template": "ak74"},
        ]
        out = sx.validate_registry(reg, self.layer)
        self.assertFalse(out["ok"])
        self.assertTrue(any("sf_a_gone" in e for e in out["errors"]))

    def test_future_version_only_warns(self):
        reg = sx.new_registry()
        reg["version"] = 9
        out = sx.validate_registry(reg, self.layer)
        self.assertTrue(out["ok"])
        self.assertTrue(any("newer than this console" in w for w in out["warnings"]))

    def test_http_validate_endpoint(self):
        console = console_app.Console(data_dir="", out_dir=str(self.root), registry=str(self.reg_path),
                                      layer=str(self.layer), inbox=str(self.root / "inbox"))
        console_app.CONSOLE = console
        server = ThreadingHTTPServer(("127.0.0.1", 0), console_app.Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            reg = sx.new_registry()
            reg["props"] = [{"id": "p1", "name": "p1", "model": "x/dev/props/none", "behaviour": "static", "map": "m"}]
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/registry", data=json.dumps(reg).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=10) as r:
                saved = json.loads(r.read())
            self.assertTrue(saved["saved"])
            self.assertFalse(saved["validation"]["ok"])
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/validate", timeout=10) as r:
                out = json.loads(r.read())
            self.assertFalse(out["ok"])
            self.assertTrue(any("none.lma" in e for e in out["errors"]))
            self.assertEqual(out["layer_dir"], str(self.layer))
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
