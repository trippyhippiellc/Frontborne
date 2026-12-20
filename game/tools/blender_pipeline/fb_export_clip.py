"""Export a Blender armature action as a Frontborne LMA motion clip.

Run inside Blender 4.x (headless):
  blender -b gun.blend --python fb_export_clip.py -- --out clips/sf_a_m_idle.lma --action idle
  blender -b gun.blend --python fb_export_clip.py -- --out clips/sf_a_m_fire.lma --action fire --fps 30

The clip holds one motion part per armature bone (the pipeline writes node names as bone
names, so parts resolve to the rig's bones by name in Shared/SF/Model.cpp convert_clip).
Each part carries:
  * its pose at the first frame (position, rotation, scale 1),
  * a position track (16-byte keys, seconds) when the bone translates,
  * a rotation track (20-byte keys, x y z w, seconds) when the bone rotates.
Tracks are sampled at --fps (30 fps, like the shipped clips) from the action's frame range.
Times are seconds from the first frame.  Coordinates are native file units in the weapon
file frame (+X muzzle, +Y up, +Z shooter's left / -Z right), the same frame the model
exporter writes; positions use fc.to_file_point and rotations fc.quat_from_blender.

Limits: this exporter assumes bind nodes are translation-only, like the nodes written by
fb_export.py (and the shipped weapons' SF_B_root / flame / cartridge / part nodes).  Clips
for the shipped 3ds Max character biped, whose bind nodes carry rotations, need the game's
own bone axes and bind rotations; the 51-bone biped is out of scope for this pipeline.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

try:
    import bpy
    from mathutils import Matrix, Vector
except ImportError:  # pragma: no cover
    bpy = None

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import fb_common as fc  # noqa: E402
import fb_lma as fl  # noqa: E402


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Export a Blender action as a Frontborne LMA motion clip")
    ap.add_argument("--out", required=True, help="output .lma clip path")
    ap.add_argument("--action", default="", help="action name (default: the armature's active action)")
    ap.add_argument("--armature", default="", help="armature object name (default: the only/first armature)")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--cm-per-unit", type=float, default=None)
    ap.add_argument("--static-all", action="store_true", help="write every bone even if it never moves")
    return ap.parse_args(argv)


def _quat_close(a, b):
    return abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]) > 0.99995


def export_clip(out_path, action_name="", armature_name="", fps=30.0, cm_per_unit=None, static_all=False):
    scene = bpy.context.scene
    arms = [o for o in scene.objects if o.type == "ARMATURE"]
    if armature_name:
        arms = [o for o in arms if o.name == armature_name]
    if not arms:
        raise SystemExit("fb_export_clip: no armature in this .blend")
    arm = arms[0]
    act = None
    if action_name:
        act = bpy.data.actions.get(action_name)
        if act is None:
            raise SystemExit(f"fb_export_clip: no action named '{action_name}'")
        if arm.animation_data is None:
            arm.animation_data_create()
        arm.animation_data.action = act
        try:
            if arm.animation_data.action_slot is None and getattr(act, "slots", None):
                arm.animation_data.action_slot = act.slots[0]
        except Exception:
            pass
    elif arm.animation_data is not None:
        act = arm.animation_data.action
    if act is None:
        raise SystemExit("fb_export_clip: the armature has no action (pass --action or keyframe bones first)")
    if cm_per_unit is None:
        cm_per_unit = float(scene.get("fb_cm_per_unit", fc.WEAPON_CM_PER_UNIT) or fc.WEAPON_CM_PER_UNIT)
    metres_per_unit = fc.cm_to_metres(cm_per_unit)
    f0, f1 = act.frame_range
    # sampled frames across the action range
    fps = float(fps)
    start_t = round(f0 / fps, 4)
    frames = []
    f = f0
    while f <= f1 + 1e-4:
        frames.append(int(round(f)))
        f += fps / fps  # one sample per scene frame
    # scene fps may differ from --fps; treat action frames as 1/--fps seconds
    times = [(fr - frames[0]) / fps for fr in frames]
    arm_world = arm.matrix_world.copy()

    # bones parents-first
    bones = []

    def visit(b):
        bones.append(b)
        for ch in b.children:
            visit(ch)

    for b in arm.data.bones:
        if b.parent is None:
            visit(b)

    rest_local = {}
    rest_bone_world = {}
    for b in bones:
        rw = arm_world @ b.matrix_local
        rest_bone_world[b.name] = rw
        if b.parent is not None:
            rest_local[b.name] = rest_bone_world[b.parent.name].inverted() @ rw
        else:
            rest_local[b.name] = rw

    samples = {b.name: {"pos": [], "rot": []} for b in bones}
    if arm.animation_data is not None:
        arm.animation_data.action = act
    for fr in frames:
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        for b in bones:
            pb = arm.pose.bones[b.name]
            pose_world = arm_world @ pb.matrix
            if pb.parent is not None:
                parent_pose_world = arm_world @ pb.parent.matrix
                pose_local = parent_pose_world.inverted() @ pose_world
            else:
                pose_local = pose_world
            rl = rest_local[b.name]
            delta = rl.inverted() @ pose_local
            # channel: bind local translation (rest head offset) then the pose delta
            bind_pos = rl.translation
            ch = Matrix.Translation(bind_pos) @ delta
            loc_b = ch.translation
            quat_b = ch.to_quaternion()
            pos_f = fc.to_file_point((loc_b.x, loc_b.y, loc_b.z), metres_per_unit)
            qf = fc.quat_from_blender((quat_b.x, quat_b.y, quat_b.z, quat_b.w))
            qf = fc.quat_normalize(qf)
            samples[b.name]["pos"].append(pos_f)
            samples[b.name]["rot"].append(qf)

    parts = []
    moved_parts = 0
    for b in bones:
        ps = samples[b.name]["pos"]
        qs = samples[b.name]["rot"]
        p0 = ps[0]
        q0 = qs[0]
        pos_var = max(max(abs(p[k] - p0[k]) for k in range(3)) for p in ps)
        rot_var = any(not _quat_close(q, q0) for q in qs)
        if not static_all and pos_var < 1e-4 and not rot_var:
            continue
        moved_parts += 1
        # keep quaternion hemisphere continuous for slerp
        fixed = [q0]
        for q in qs[1:]:
            prev = fixed[-1]
            dot = sum(q[k] * prev[k] for k in range(4))
            fixed.append(tuple(-c for c in q) if dot < 0 else q)
        part = {"name": b.name, "pos": tuple(p0), "rot": tuple(q0), "scale": (1.0, 1.0, 1.0),
                "pos_times": [], "positions": [], "rot_times": [], "rotations": []}
        if pos_var >= 1e-4:
            part["pos_times"] = list(times)
            part["positions"] = [tuple(p) for p in ps]
        if rot_var:
            part["rot_times"] = list(times)
            part["rotations"] = [tuple(q) for q in fixed]
        parts.append(part)

    model = {"kind": "LMA", "nodes": [], "materials": [], "meshes": [], "motion": parts}
    report = fl.validate_model(model, profile="clip")
    if not report["ok"]:
        print("[fb_export_clip] validation FAILED:")
        for e in report["errors"]:
            print("  ERROR:", e)
        raise SystemExit(1)
    out = Path(out_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    blob = fl.write_lma(model)
    out.write_bytes(blob)
    back = fl.read_lma(blob)
    clip = fl.validate_model(back, profile="clip")
    print(f"[fb_export_clip] wrote {out} ({len(blob)} bytes): action '{act.name}', {len(parts)} parts "
          f"of {len(bones)} bones, {len(frames)} frames, {report['info'].get('duration_s')} s ({report['info'].get('frames_at_30fps')} frames at 30 fps)")
    return {"clip": str(out), "action": act.name, "parts": len(parts), "bones": len(bones),
            "frames": len(frames), "duration_s": report["info"].get("duration_s"), "bytes": len(blob)}


def main():
    args = parse_args()
    export_clip(args.out, args.action, args.armature, args.fps, args.cm_per_unit, args.static_all)


if __name__ == "__main__":
    if bpy is None:
        print("fb_export_clip.py must run inside Blender (blender -b rig.blend --python fb_export_clip.py -- --out clip.lma --action name)")
        sys.exit(2)
    main()
