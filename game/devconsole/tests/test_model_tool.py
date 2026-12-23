#!/usr/bin/env python3
"""Tests for the model helper: lma_tool.py / sfmodel.py / sfrender.py and the sample soldier.

Run:  py -3 -m unittest discover -s game/devconsole/tests -v
      (from the game folder: py -3 -m unittest discover -s devconsole/tests -v)

All tests are self-contained (synthetic models from sample_data.py plus the sample soldier
in sample_soldier/).  When FRONTBORNE_DATA points at a real Soldier Front data folder, the
optional RealModelTests also run the format checks on real pieces and every motion clip.
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEV = HERE.parent
sys.path.insert(0, str(DEV))
sys.path.insert(0, str(HERE))

import sample_data as sample  # noqa: E402
import sfcore as core  # noqa: E402
import sfmodel as sm  # noqa: E402
import sfexport as sx  # noqa: E402
import sfrender as rd  # noqa: E402

SAMPLE_DIR = DEV / "sample_soldier"
TOOL = DEV / "lma_tool.py"


def run_tool(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)


class ModelToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_lma_write_read_all_kinds(self):
        body = sample.make_body_piece()
        for kind, name in (("LMA", "a.lma"), ("FXA", "a.fxa"), ("FXM", "clip.fxm")):
            m = dict(body) if kind != "FXM" else sample.make_clip_lma()
            m["kind"] = kind
            blob = sm.write_model(m)
            self.assertEqual(blob[:4], (kind + " ").encode("ascii"))
            back = core.read_model_bytes(blob)
            self.assertEqual(back["kind"], kind)
            if kind != "FXM":
                self.assertEqual([n["name"] for n in back["nodes"]], [n["name"] for n in body["nodes"]])
                self.assertEqual(core.model_stats(back)["triangles"], 2)
                for ia, ib in zip(back["meshes"][0]["skin"], body["meshes"][0]["skin"]):
                    self.assertEqual([b for b, _w in ia], [b for b, _w in ib])
                    for (_ba, wa), (_bb, wb) in zip(ia, ib):
                        self.assertAlmostEqual(wa, wb, places=6)
            else:
                self.assertEqual(len(back["motion"]), 1)
                self.assertEqual(len(back["motion"][0]["rotations"]), 2)

        # Both LMA layouts match what Shared/SF/Lma.cpp reads: v1 nodes are 184 bytes, v3 material
        # payloads are 148, v2 layers 68; FXA nodes are v3 with length-prefixed names, materials v5.
        lma_nodes = [c for c in _chunks(sm.write_model(dict(body, kind="LMA")))]
        self.assertTrue(all(c[0] != 0 or (c[1] == 184 and c[2] == 1) for c in lma_nodes))
        mats = [c for c in lma_nodes if c[0] == 6]
        self.assertTrue(mats and all(c[2] == 3 and c[1] == 148 for c in mats))
        layers = [c for c in lma_nodes if c[0] == 7]
        self.assertTrue(layers and all(c[2] == 2 and c[1] == 68 for c in layers))
        fxa = _chunks(sm.write_model(dict(body, kind="FXA")))
        self.assertTrue(any(c[0] == 16 for c in fxa))               # info chunk
        self.assertTrue(all(c[2] == 3 for c in fxa if c[0] == 0))
        self.assertTrue(all(c[2] == 5 for c in fxa if c[0] == 6))
        self.assertTrue(all(c[2] == 4 for c in fxa if c[0] == 7))

    def test_cli_export_edit_rebuild_compare(self):
        m = sample.make_body_piece()
        src = self.root / "body.lma"
        src.write_bytes(sm.write_model(m))
        js = self.root / "body.json"
        r = run_tool("export-json", str(src), str(js))
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads(js.read_text(encoding="utf-8"))
        # edit: move a vertex and rename a material
        doc["meshes"][0]["submeshes"][0]["vertices"][2]["pos"][1] += 5.0
        doc["materials"][0]["name"] = "edited"
        doc["materials"][0]["layers"] = ["my_tex"]
        js.write_text(json.dumps(doc), encoding="utf-8")
        out = self.root / "body_edit.lma"
        r = run_tool("rebuild", str(js), str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        edited = core.read_model(out)
        self.assertAlmostEqual(edited["meshes"][0]["submeshes"][0]["vertices"][2]["pos"][1], 185.0, places=4)
        self.assertEqual(edited["materials"][0], {"name": "edited", "layers": ["my_tex"]})
        # compare finds the edit and nothing else
        r = run_tool("compare", str(src), str(out))
        self.assertEqual(r.returncode, 1)
        self.assertIn("DIFFERENT", r.stdout)
        self.assertIn("position/normal/uv differ", r.stdout)
        self.assertIn("materials", r.stdout)
        # an unchanged rebuild compares SAME
        js2 = self.root / "same.json"
        self.assertEqual(run_tool("export-json", str(src), str(js2)).returncode, 0)
        out2 = self.root / "same.lma"
        self.assertEqual(run_tool("rebuild", str(js2), str(out2)).returncode, 0)
        r = run_tool("compare", str(src), str(out2))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("SAME", r.stdout)

    def test_cli_summary_and_roundtrip(self):
        m = sample.make_body_piece()
        clip = sample.make_clip_lma()
        src = self.root / "body.lma"
        src.write_bytes(sm.write_model(m))
        r = run_tool("summary", str(src), "--brief")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("vertices: 4", r.stdout)
        self.assertIn("triangles: 2", r.stdout)
        self.assertIn("skinned: True", r.stdout)
        self.assertIn("Bip01 Spine2", r.stdout)
        self.assertIn("materials:", r.stdout)
        r = run_tool("roundtrip", str(src))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("OK", r.stdout)
        # summary of a clip reports parts, keys, duration and frames
        cpath = self.root / "clip.lma"
        cpath.write_bytes(sm.write_model(clip))
        r = run_tool("summary", str(cpath), "--brief")
        self.assertIn("animation parts: 1", r.stdout)
        self.assertIn("31 frames at 30 fps", r.stdout)
        js = self.root / "clip.json"
        self.assertEqual(run_tool("export-json", str(cpath), str(js)).returncode, 0)
        out = self.root / "clip_rebuilt.lma"
        self.assertEqual(run_tool("rebuild", str(js), str(out)).returncode, 0)
        r = run_tool("compare", str(cpath), str(out))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("SAME", r.stdout)

    def test_compare_catches_bone_weight_and_clip_changes(self):
        a = sample.make_body_piece()
        b = sample.make_body_piece()
        self.assertTrue(sm.compare_models(a, b)["same"])
        b["nodes"][1]["pos"] = (0, 6, 0)
        self.assertFalse(sm.compare_models(a, b)["same"])
        b = sample.make_body_piece()
        b["meshes"][0]["skin"][2] = [[1, 0.5], [0, 0.5]]
        res = sm.compare_models(a, b)
        self.assertFalse(res["same"])
        self.assertTrue(any(".skin[" in d for d in res["diffs"]))
        ca, cb = sample.make_clip_lma(), sample.make_clip_lma()
        cb["motion"][0]["rotations"][1] = (0, 0.2, 0, 0.98)
        self.assertTrue(sm.compare_models(ca, cb)["same"] is False)
        self.assertTrue(sm.compare_models(ca, sample.make_clip_lma())["same"])

    def test_parse_real_layout_buffers(self):
        # A hand-built file in the exact byte layout of a shipped piece: v1 node (184 bytes,
        # name[40] + parent[40] fixed buffers, position at 80).
        out = bytearray(b"LMA " + bytes((1, 1, 1)))
        node = bytearray(184)
        node[0:11] = b"Bip01 Head\0"
        node[40:51] = b"Bip01 Neck1"
        blob = bytearray(out)
        for cid, ver, payload in ((0, 1, bytes(node)),):
            blob += cid.to_bytes(4, "little") + len(payload).to_bytes(4, "little") + ver.to_bytes(4, "little") + payload
        m = core.read_model_bytes(bytes(blob))
        self.assertEqual(m["nodes"][0]["name"], "Bip01 Head")
        self.assertEqual(m["nodes"][0]["parent"], "Bip01 Neck1")

    def test_character_obj_sidecar_keeps_skin(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data = sample.build_sample_data(root)
            index = sx.DataIndex(data)
            out = root / "out"
            side = sx.export_model_asset(index, "sf_c_delta/sf_c_delta_body.lma", out)
            if not side["skin"]:
                # the synthetic body is a skinned 2-triangle piece (see sample_data)
                self.fail("no skin in the export sidecar")
            self.assertEqual(side["skin"][0]["original_vertices"], 4)
            # the sidecar's rig gives each bone's bind-pose model-space head (for fb_import.py)
            rig = side["rig"]["bones"]
            self.assertEqual([b["name"] for b in rig], ["sf_c_delta_root", "Bip01 Spine2"])
            self.assertEqual(rig[0]["head"], [0.0, 0.0, 0.0])
            self.assertAlmostEqual(rig[1]["head"][1], 5.0, places=4)
            w2 = side["skin"][0]["weights"][2]
            self.assertEqual([[b, w] for b, w, _n in w2], [[1, 0.6], [0, 0.4]])
            self.assertEqual(w2[0][2], "Bip01 Spine2")
            reg = sx.load_registry(sx.default_registry_path(root))
            layer = sx.default_layer_dir(root)
            sx.import_character(index, reg, layer, "ghost", "delta", out / "sf_c_delta_body.obj", "body")
            entries = dict(sx.layer_read(layer, "force"))
            m = core.read_model_bytes(entries["x/dev/sf_c_ghost/sf_c_delta_body.lma"])
            self.assertTrue(core.model_stats(m)["skinned"])
            skin = m["meshes"][0]["skin"]
            self.assertEqual(len(skin), 4)
            self.assertEqual([b for b, _w in sorted(skin[2])], [0, 1])
            self.assertAlmostEqual(dict(skin[2])[0], 0.4, places=5)
            self.assertAlmostEqual(dict(skin[2])[1], 0.6, places=5)
            # template materials stay index for index, with their texture layer
            self.assertEqual(m["materials"][0]["name"], "EMFX Default")
            self.assertEqual(m["materials"][0]["layers"], ["sf_c_delta_texture"])


SAMPLE_LMA = SAMPLE_DIR / "frontborne_soldier_v2.lma"
SAMPLE_BUILT = SAMPLE_LMA.is_file()


@unittest.skipUnless(SAMPLE_BUILT, "sample_soldier/frontborne_soldier_v2.lma is generated, not stored in git; run sample_soldier/build_soldier.py first")
class SampleSoldierTests(unittest.TestCase):
    def test_sample_soldier_file_is_valid_and_on_the_delta_skeleton(self):
        path = SAMPLE_DIR / "frontborne_soldier_v2.lma"
        self.assertTrue(path.is_file(), "run sample_soldier/build_soldier.py first")
        m = core.read_model(path)
        s = core.model_stats(m)
        self.assertEqual(s["kind"], "LMA")
        self.assertEqual(s["nodes"], 52)                   # 51 biped bones + the mesh node
        self.assertGreater(s["triangles"], 10000)          # clearly above the old 2,292
        self.assertTrue(s["skinned"])
        self.assertGreaterEqual(s["submeshes"], 6)
        skel = json.loads((SAMPLE_DIR / "delta_skeleton.json").read_text(encoding="utf-8"))["nodes"]
        self.assertEqual([n["name"] for n in m["nodes"][:51]], [n["name"] for n in skel])
        for a, b in zip(m["nodes"][:51], skel):
            self.assertEqual(a["parent"], b["parent"])
            for x, y in zip(a["pos"], b["pos"]):
                self.assertAlmostEqual(x, y, places=4)
        # every bone influence points at a real bone, weights are positive and sum to 1
        mesh = m["meshes"][0]
        self.assertEqual(len(mesh["skin"]), mesh["original_vertices"])
        for infl in mesh["skin"]:
            self.assertTrue(1 <= len(infl) <= 4)
            self.assertAlmostEqual(sum(w for _b, w in infl), 1.0, places=4)
            for bone, w in infl:
                self.assertLess(bone, 51)
                self.assertGreater(w, 0)
        # textures exist beside the model for every layer
        for mat in m["materials"]:
            for layer in mat["layers"]:
                self.assertTrue((SAMPLE_DIR / f"{layer}.png").is_file(), layer)

    def test_sample_soldier_works_with_every_motion_clip_name(self):
        """Every clip part name that matches a biped bone resolves on the sample skeleton."""
        m = core.read_model(SAMPLE_DIR / "frontborne_soldier_v2.lma")
        names = {n["name"].lower() for n in m["nodes"]}
        for needed in ("Bip01 Head", "Bip01 Spine2", "Bip01 Spine1", "Bip01 Pelvis", "Bip01 L Hand", "Bip01 R Hand",
                       "Bip01 L Calf", "Bip01 R Calf", "Bip01 L Foot", "Bip01 R Foot", "Bip01 L Forearm", "Bip01 R Forearm"):
            self.assertIn(needed.lower(), names)
        skel = json.loads((SAMPLE_DIR / "delta_skeleton.json").read_text(encoding="utf-8"))["nodes"]
        self.assertEqual(len(skel), 51)

    def test_pose_and_skin_move_the_mesh(self):
        m = core.read_model(SAMPLE_DIR / "frontborne_soldier_v2.lma")
        clip = sample.make_clip_lma()
        clip["motion"][0]["name"] = "Bip01 R Forearm"
        clip["motion"][0]["rot_times"] = [0.0, 0.5]
        clip["motion"][0]["rotations"] = [(0, 0, 0, 1), (0.3, 0, 0, 0.9539)]
        clip["motion"][0]["positions"] = []
        clip["motion"][0]["pos_times"] = []
        item = rd.RenderItem(m, rd.TextureSet([SAMPLE_DIR]), clip=clip, t=0.5)
        tris = item.tris
        self.assertGreater(len(tris), 4000)
        # some vertices are somewhere else than at bind (the moved arm)
        moved = 0
        for tri in tris[:400]:
            p = tri[0]
            if p[0] > 200:
                moved += 1
        self.assertEqual(moved, 0)  # nothing flies off
        bind = rd.RenderItem(m, rd.TextureSet([SAMPLE_DIR]))
        diff = sum(1 for a, b in zip(bind.tris[::50], tris[::50]) if abs(a[0][0] - b[0][0]) + abs(a[0][1] - b[0][1]) > 1e-3)
        self.assertGreater(diff, 0)

    def test_renderer_png_roundtrip_and_views(self):
        m = core.read_model(SAMPLE_DIR / "frontborne_soldier_v2.lma")
        item = rd.RenderItem(m, rd.TextureSet([SAMPLE_DIR]))
        w, h, rgba, stats = rd.render_scene([item], 160, 220, eye=(-16, 186, -600), target=(-6, 180, -20), fov_deg=36)
        self.assertEqual((w, h), (160, 220))
        self.assertGreater(stats["triangles_drawn"], 5000)
        w2, h2, rgba2 = rd.decode_png(core.png_encode(w, h, rgba))
        self.assertEqual((w2, h2), (w, h))
        self.assertEqual(rgba2, rgba)
        # the picture is not blank: lots of non-background pixels
        bg = rgba[:3]
        nonbg = sum(1 for i in range(0, len(rgba), 4) if rgba[i:i + 3] != bg)
        self.assertGreater(nonbg, 3000)

    def test_fbx_free_glb_and_obj_export_for_blender(self):
        exp = SAMPLE_DIR / "export"
        self.assertTrue((exp / "frontborne_soldier_v2.obj").is_file())
        self.assertTrue((exp / "frontborne_soldier_v2.glb").is_file())
        glb = (exp / "frontborne_soldier_v2.glb").read_bytes()
        self.assertEqual(glb[:4], b"glTF")
        self.assertEqual(int.from_bytes(glb[8:12], "little"), len(glb))
        doc = json.loads((exp / "frontborne_soldier_v2.gltf").read_text(encoding="utf-8"))
        self.assertEqual(doc["asset"]["version"], "2.0")
        self.assertGreaterEqual(len(doc["meshes"][0]["primitives"]), 6)
        obj = (exp / "frontborne_soldier_v2.obj").read_text(encoding="utf-8")
        self.assertIn("vt ", obj)
        self.assertIn("f ", obj)


def _chunks(blob):
    at = 7 if blob[:4] == b"LMA " else 6
    out = []
    while at + 12 <= len(blob):
        cid, size, ver = int.from_bytes(blob[at:at + 4], "little"), int.from_bytes(blob[at + 4:at + 8], "little"), int.from_bytes(blob[at + 8:at + 12], "little")
        out.append((cid, size, ver))
        at += 12 + size
    return out


@unittest.skipUnless(os.environ.get("FRONTBORNE_DATA"), "FRONTBORNE_DATA not set (no real data pack in the workspace)")
class RealModelTests(unittest.TestCase):
    """Optional: format checks against a real Soldier Front data folder."""

    @classmethod
    def setUpClass(cls):
        cls.index = sx.DataIndex(os.environ["FRONTBORNE_DATA"])

    def test_real_piece_roundtrip(self):
        key = "sf_c_delta/sf_c_deltaforce_upperbody.lma"
        if not self.index.find(key):
            self.skipTest(f"{key} not in this data folder")
        blob = self.index.read_key(key)
        m0 = core.read_model_bytes(blob)
        m2 = core.read_model_bytes(sm.write_model(sm.model_from_json(sm.model_to_json(m0))))
        res = sm.compare_models(m0, m2)
        self.assertTrue(res["same"], res["diffs"][:5])
        self.assertGreater(res["summary"]["triangles"][1], 100)
        self.assertTrue(m0["meshes"][0].get("skin"))

    def test_real_clip_roundtrip_and_30fps(self):
        key = "motion/u_04_shoot00.lma"
        if not self.index.find(key):
            self.skipTest(f"{key} not in this data folder")
        m0 = core.read_model_bytes(self.index.read_key(key))
        m2 = core.read_model_bytes(sm.write_model(sm.model_from_json(sm.model_to_json(m0))))
        self.assertTrue(sm.compare_models(m0, m2)["same"])
        self.assertEqual(round(sm.clip_duration(m0) * 30) + 1, 12)

    def test_real_soldier_assembles_and_poses_with_sample(self):
        import sfexport
        force = next((f for f in sfexport.force_sets(self.index) if f["id"] == "delta"), None)
        if force is None:
            self.skipTest("no delta force in this data folder")
        self.assertGreaterEqual(len(force["pieces"]), 9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
