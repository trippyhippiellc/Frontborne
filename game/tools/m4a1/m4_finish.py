"""Frontborne M4A1 production asset - finish stage (run inside Blender 4.5).

    blender -b --factory-startup -P game/tools/m4a1/m4_finish.py

Reads   game/assets/m4a1/m4a1_geometry.blend
Writes  game/assets/m4a1/m4a1.blend                 editable master (materials, PBR maps, rig, actions)
        game/assets/m4a1/textures/m4a1_*.png         basecolor / normal / roughness / metallic (2048)
        game/assets/m4a1/export/sf_a_g_m4a1.lma      engine gun mesh (multi-node, multi-bone)
        game/assets/m4a1/export/sf_a_g_m4a1_hi.png   engine diffuse atlas (2048)
        game/assets/m4a1/m4a1_manifest.json          stats for the checks / installer

Frame: modelling is Blender (X muzzle, Y left, Z up, mm).  The engine LMA frame is
X forward, Y up, Z left of the shooter (the shipped M4A1 convention: +Z is left, its
cartridge socket is at negative Z), so file = (x, z, y) / 2.33.  That mapping is a
reflection, so face winding is reversed on export.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import m4_common as C  # noqa: E402

ROOT = HERE.parents[2]
ASSETS = ROOT / 'game' / 'assets' / 'm4a1'
sys.path.insert(0, str(ROOT / 'game' / 'devconsole'))
import sfcore as sfc  # noqa: E402

MM = 0.001
U_PER_MM = 1.0 / 2.33            # engine native units per millimetre (0.233 cm per unit)
TEX = 2048
LAYER = 'sf_a_g_m4a1_hi'
LAYER_LEGACY = 'sf_a_g_m4a1_hi'

# component bones: name -> pivot (mm, Blender frame)
BONES = {
    'FB_M4_bolt': (100.0, -8.0, 0.0),        # bolt carrier + bolt, slides along X inside the upper
    'FB_M4_charge': (0.0, 0.0, 17.0),        # charging handle, slides along X behind the receiver
    'FB_M4_mag': (126.0, 0.0, -30.0),        # magazine, drops out of the magwell along Z
    'FB_M4_trigger': (60.0, 0.0, -37.0),     # trigger blade, swings about the pin axis (Y)
    'FB_M4_cover': (158.5, -16.2, -11.0),    # ejection port dust cover, hinge along X
    'FB_M4_selector': (42.0, 15.5, -34.0),   # fire selector, turns about Y
    'FB_M4_stock': (-105.0, 0.0, -11.0),     # collapsible stock, slides along the buffer tube (X)
}
SOCKETS = {
    'flame': (470.0, 0.0, 0.0),              # muzzle (front-most point, bore axis)
    'cartridge': (136.0, -16.5, 2.0),        # ejection port, shooter's right (Blender -Y)
    'sight': (29.0, 0.0, 66.0),              # rear-sight aperture, 66 mm above the bore axis
}

# procedural role materials: base sRGB-ish linear colour, roughness, metallic, wear amount
ROLES = {
    'anod':   dict(color=(0.041, 0.042, 0.046), rough=0.44, metal=0.78, wear=0.46, wear_col=(0.27, 0.28, 0.30), grain=0.55),
    'phos':   dict(color=(0.068, 0.067, 0.063), rough=0.64, metal=0.52, wear=0.42, wear_col=(0.22, 0.215, 0.205), grain=0.80),
    'poly':   dict(color=(0.050, 0.051, 0.055), rough=0.58, metal=0.00, wear=0.28, wear_col=(0.13, 0.13, 0.135), grain=1.00),
    'rubber': dict(color=(0.022, 0.022, 0.023), rough=0.84, metal=0.00, wear=0.22, wear_col=(0.10, 0.10, 0.105), grain=1.40),
    'steel':  dict(color=(0.21, 0.21, 0.215),   rough=0.33, metal=0.92, wear=0.24, wear_col=(0.36, 0.36, 0.37), grain=0.35),
    'mags':   dict(color=(0.064, 0.065, 0.070), rough=0.50, metal=0.70, wear=0.46, wear_col=(0.25, 0.25, 0.26), grain=0.70),
}


def log(*a):
    print('FB_M4_FINISH', *a, flush=True)


# ── role materials (procedural, kept in the .blend) ────────────────────────────
def build_role_material(role):
    p = ROLES[role]
    name = f'M4A1_role_{role}'
    m = bpy.data.materials.get(name)
    if m is not None:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new

    out = N('ShaderNodeOutputMaterial'); out.name = 'fb_out'
    bsdf = N('ShaderNodeBsdfPrincipled'); bsdf.name = 'fb_bsdf'
    emit = N('ShaderNodeEmission'); emit.name = 'fb_emit'
    emit.inputs['Strength'].default_value = 1.0
    L(bsdf.outputs['BSDF'], out.inputs['Surface'])

    geo = N('ShaderNodeNewGeometry')
    # edge wear: convex curvature band x broken noise
    edge = N('ShaderNodeMapRange')
    edge.inputs['From Min'].default_value = 0.504
    edge.inputs['From Max'].default_value = 0.56
    edge.inputs['To Min'].default_value = 0.0
    edge.inputs['To Max'].default_value = 1.0
    edge.clamp = True
    L(geo.outputs['Pointiness'], edge.inputs['Value'])
    n_edge = N('ShaderNodeTexNoise')
    n_edge.inputs['Scale'].default_value = 190.0
    n_edge.inputs['Detail'].default_value = 5.0
    n_edge.inputs['Roughness'].default_value = 0.62
    L(geo.outputs['Position'], n_edge.inputs['Vector'])
    e_mul = N('ShaderNodeMath'); e_mul.operation = 'MULTIPLY'
    L(edge.outputs['Result'], e_mul.inputs[0]); L(n_edge.outputs['Fac'], e_mul.inputs[1])
    wear_amt = N('ShaderNodeMath'); wear_amt.operation = 'MULTIPLY'
    wear_amt.inputs[1].default_value = p['wear'] * 1.6
    wear_amt.use_clamp = True
    L(e_mul.outputs['Value'], wear_amt.inputs[0])

    # surface breakup: large noise + fine grain
    n1 = N('ShaderNodeTexNoise')
    n1.inputs['Scale'].default_value = 38.0
    n1.inputs['Detail'].default_value = 6.0
    n1.inputs['Roughness'].default_value = 0.6
    L(geo.outputs['Position'], n1.inputs['Vector'])
    n2 = N('ShaderNodeTexNoise')
    n2.inputs['Scale'].default_value = 640.0
    n2.inputs['Detail'].default_value = 4.0
    n2.inputs['Roughness'].default_value = 0.55
    L(geo.outputs['Position'], n2.inputs['Vector'])
    r1 = N('ShaderNodeMapRange')
    r1.inputs['From Min'].default_value = 0.30; r1.inputs['From Max'].default_value = 0.72
    r1.inputs['To Min'].default_value = 0.80; r1.inputs['To Max'].default_value = 1.22
    r1.clamp = True
    L(n1.outputs['Fac'], r1.inputs['Value'])
    grain_mix = N('ShaderNodeMixRGB')
    grain_mix.inputs['Color1'].default_value = (1, 1, 1, 1)
    grain_mix.inputs['Color2'].default_value = (0.62, 0.62, 0.62, 1)
    gmap = N('ShaderNodeMapRange')
    gmap.inputs['From Min'].default_value = 0.35; gmap.inputs['From Max'].default_value = 0.72
    gmap.inputs['To Min'].default_value = 1.0; gmap.inputs['To Max'].default_value = 0.0
    L(n2.outputs['Fac'], gmap.inputs['Value'])
    grain_amt = N('ShaderNodeMath'); grain_amt.operation = 'MULTIPLY'
    grain_amt.inputs[1].default_value = p['grain'] * 0.55
    L(gmap.outputs['Result'], grain_amt.inputs[0])
    L(grain_amt.outputs['Value'], grain_mix.inputs['Fac'])

    # cavity dirt from ambient occlusion
    ao = N('ShaderNodeAmbientOcclusion')
    ao.samples = 8
    ao.inputs['Distance'].default_value = 0.022
    ao.only_local = False
    cav = N('ShaderNodeMapRange')
    cav.inputs['From Min'].default_value = 0.35; cav.inputs['From Max'].default_value = 0.95
    cav.inputs['To Min'].default_value = 0.45; cav.inputs['To Max'].default_value = 1.0
    cav.clamp = True
    L(ao.outputs['AO'], cav.inputs['Value'])

    base = N('ShaderNodeRGB'); base.outputs[0].default_value = (*p['color'], 1.0)
    tinted = N('ShaderNodeMixRGB'); tinted.blend_type = 'MULTIPLY'; tinted.inputs['Fac'].default_value = 1.0
    L(base.outputs[0], tinted.inputs['Color1']); L(r1.outputs['Result'], tinted.inputs['Color2'])
    grained = N('ShaderNodeMixRGB'); grained.blend_type = 'MULTIPLY'; grained.inputs['Fac'].default_value = 1.0
    L(tinted.outputs['Color'], grained.inputs['Color1']); L(grain_mix.outputs['Color'], grained.inputs['Color2'])
    worn = N('ShaderNodeMixRGB'); worn.name = 'fb_worn'
    worn.inputs['Color2'].default_value = (*p['wear_col'], 1.0)
    L(grained.outputs['Color'], worn.inputs['Color1']); L(wear_amt.outputs['Value'], worn.inputs['Fac'])
    cavity = N('ShaderNodeMixRGB'); cavity.blend_type = 'MULTIPLY'; cavity.inputs['Fac'].default_value = 1.0
    cavity.name = 'fb_cavity'
    L(worn.outputs['Color'], cavity.inputs['Color1']); L(cav.outputs['Result'], cavity.inputs['Color2'])

    # roughness: base + noise + wear + cavity
    r_noise = N('ShaderNodeMapRange')
    r_noise.inputs['From Min'].default_value = 0.25; r_noise.inputs['From Max'].default_value = 0.75
    r_noise.inputs['To Min'].default_value = p['rough'] - 0.09; r_noise.inputs['To Max'].default_value = p['rough'] + 0.11
    r_noise.clamp = True
    L(n1.outputs['Fac'], r_noise.inputs['Value'])
    r_add = N('ShaderNodeMath'); r_add.operation = 'ADD'; r_add.name = 'fb_rough_a'
    L(r_noise.outputs['Result'], r_add.inputs[0])
    w_rough = N('ShaderNodeMath'); w_rough.operation = 'MULTIPLY'; w_rough.inputs[1].default_value = 0.16
    L(wear_amt.outputs['Value'], w_rough.inputs[0])
    L(w_rough.outputs['Value'], r_add.inputs[1])
    r_clamp = N('ShaderNodeClamp'); r_clamp.name = 'fb_rough'
    r_clamp.inputs['Min'].default_value = 0.08; r_clamp.inputs['Max'].default_value = 0.97
    L(r_add.outputs['Value'], r_clamp.inputs['Value'])

    # metallic: base metal, reduced on worn / dirty areas
    inv_w = N('ShaderNodeMath'); inv_w.operation = 'MULTIPLY_ADD'
    inv_w.inputs[1].default_value = -0.55
    inv_w.inputs[2].default_value = 1.0
    L(wear_amt.outputs['Value'], inv_w.inputs[0])
    m_metal = N('ShaderNodeMath'); m_metal.operation = 'MULTIPLY'; m_metal.name = 'fb_metal'
    m_metal.inputs[1].default_value = p['metal']
    m_metal.use_clamp = True
    L(inv_w.outputs['Value'], m_metal.inputs[0])

    L(cavity.outputs['Color'], bsdf.inputs['Base Color'])
    L(r_clamp.outputs['Result'], bsdf.inputs['Roughness'])
    L(m_metal.outputs['Value'], bsdf.inputs['Metallic'])

    # fine surface relief (cast grain / orange peel) for the normal map and the .blend bump
    bump = N('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.22 if role in ('anod', 'poly', 'rubber') else 0.14
    bump.inputs['Distance'].default_value = 0.00035
    n_bump = N('ShaderNodeTexNoise')
    n_bump.inputs['Scale'].default_value = 1150.0
    n_bump.inputs['Detail'].default_value = 3.0
    n_bump.inputs['Roughness'].default_value = 0.5
    L(geo.outputs['Position'], n_bump.inputs['Vector'])
    L(n_bump.outputs['Fac'], bump.inputs['Height'])
    L(bump.outputs['Normal'], bsdf.inputs['Normal'])

    for sname in ('color', 'rough', 'metal', 'normal'):
        nt.nodes['fb_emit'].inputs['Color'].default_value = (0.5, 0.5, 0.5, 1)
    m['fb_color_out'] = 'fb_cavity'
    m.use_fake_user = True
    return m


def wire_channel(mats, ch):
    for m in mats:
        nt = m.node_tree
        out = nt.nodes['fb_out']; bsdf = nt.nodes['fb_bsdf']; em = nt.nodes['fb_emit']
        for l in list(out.inputs['Surface'].links):
            nt.links.remove(l)
        for l in list(em.inputs['Color'].links):
            nt.links.remove(l)
        if ch == 'normal':
            nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        else:
            if ch == 'color':
                nt.links.new(nt.nodes['fb_cavity'].outputs['Color'], em.inputs['Color'])
            elif ch == 'rough':
                nt.links.new(nt.nodes['fb_rough'].outputs['Result'], em.inputs['Color'])
            elif ch == 'metal':
                nt.links.new(nt.nodes['fb_metal'].outputs['Value'], em.inputs['Color'])
            em.inputs['Strength'].default_value = 1.0
            nt.links.new(em.outputs['Emission'], out.inputs['Surface'])


# ── UV unwrap + uniform texel density + shared atlas packing ───────────────────
def unwrap_and_pack(meshes):
    scene = bpy.context.scene
    for ob in meshes:
        C.activate(ob)
        if not ob.data.uv_layers:
            ob.data.uv_layers.new(name='UVMap')
        ob.data.uv_layers.active.name = 'UVMap'
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), margin_method='SCALED', island_margin=0.0,
                                 area_weight=0.0, correct_aspect=False, scale_to_bounds=False)
        bpy.ops.object.mode_set(mode='OBJECT')
    # measure 3D area and UV area, pick one texel density for every object
    stats = {}
    total_a3 = 0.0
    for ob in meshes:
        me = ob.data
        a3 = sum(p.area for p in me.polygons)
        uv = me.uv_layers.active.data
        auv = 0.0
        for p in me.polygons:
            vids = list(p.loop_indices)
            for k in range(1, len(vids) - 1):
                u0, v0 = uv[vids[0]].uv
                u1, v1 = uv[vids[k]].uv
                u2, v2 = uv[vids[k + 1]].uv
                auv += abs((u1 - u0) * (v2 - v0) - (u2 - u0) * (v1 - v0)) * 0.5
        stats[ob.name] = (a3, auv)
        total_a3 += a3
    c = 0.58 / max(total_a3, 1e-9)
    for ob in meshes:
        me = ob.data
        a3, auv = stats[ob.name]
        if auv <= 1e-12 or a3 <= 0:
            continue
        s = math.sqrt(c * a3 / auv)
        uv = me.uv_layers.active.data
        us = [d.uv[0] for d in uv]; vs = [d.uv[1] for d in uv]
        cu, cv = (min(us) + max(us)) * 0.5, (min(vs) + max(vs)) * 0.5
        for d in uv:
            d.uv = (cu + (d.uv[0] - cu) * s, cv + (d.uv[1] - cv) * s)
    # pack every island of every object into the shared 0..1 atlas
    for o in bpy.data.objects:
        o.select_set(False)
    for ob in meshes:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    scene.tool_settings.use_uv_select_sync = True
    bpy.ops.uv.select_all(action='SELECT')
    try:
        bpy.ops.uv.pack_islands(udim_source='CLOSEST_UDIM', rotate=True, rotate_method='ANY', scale=True,
                                merge_overlap=False, margin_method='FRACTION', margin=0.0014, pin=False,
                                shape_method='CONCAVE')
    except TypeError as e:
        log('pack_islands fallback', e)
        bpy.ops.uv.pack_islands(rotate=True, margin=0.0014)
    bpy.ops.object.mode_set(mode='OBJECT')
    # check UV range and coverage
    lo, hi = 1e9, -1e9
    for ob in meshes:
        for d in ob.data.uv_layers.active.data:
            lo = min(lo, d.uv[0], d.uv[1]); hi = max(hi, d.uv[0], d.uv[1])
    log(f'unwrap total_area_m2={total_a3:.4f} uv_range=({lo:.3f},{hi:.3f})')
    return lo, hi


# ── bake ───────────────────────────────────────────────────────────────────────
def make_bake_copy(meshes, role_mats, image):
    scene = bpy.context.scene
    copies = []
    for ob in meshes:
        role = ob['fb_role']
        d = ob.copy()
        d.data = ob.data.copy()
        scene.collection.objects.link(d)
        d.data.materials.clear()
        d.data.materials.append(role_mats[role])
        for p in d.data.polygons:
            p.material_index = 0
        copies.append(d)
    for o in bpy.data.objects:
        o.select_set(False)
    for d in copies:
        d.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    bake_ob = bpy.context.view_layer.objects.active
    bake_ob.name = 'fb_bake'
    # target image node in every role material
    for m in role_mats.values():
        nt = m.node_tree
        node = nt.nodes.get('fb_bake_target') or nt.nodes.new('ShaderNodeTexImage')
        node.name = 'fb_bake_target'
        node.image = image
        for n in nt.nodes:
            n.select = False
        node.select = True
        nt.nodes.active = node
    return bake_ob


def bake_pass(bake_ob, role_mats, ch, kind, path, samples):
    scene = bpy.context.scene
    img = bpy.data.images.new(f'bake_{ch}', TEX, TEX, alpha=False, float_buffer=False)
    img.colorspace_settings.name = 'sRGB' if ch == 'color' else 'Non-Color'
    wire_channel(role_mats.values(), ch)
    # (re)bind image nodes on the shared role materials to this pass image
    for m in role_mats.values():
        nt = m.node_tree
        node = nt.nodes['fb_bake_target']
        node.image = img
        for n in nt.nodes:
            n.select = False
        node.select = True
        nt.nodes.active = node
    for o in bpy.data.objects:
        o.select_set(False)
    bake_ob.select_set(True)
    bpy.context.view_layer.objects.active = bake_ob
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.bake.margin = 12
    scene.render.bake.margin_type = 'ADJACENT_FACES'
    scene.render.bake.use_clear = True
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.normal_space = 'TANGENT'
    scene.render.bake.normal_r = 'POS_X'; scene.render.bake.normal_g = 'POS_Y'; scene.render.bake.normal_b = 'POS_Z'
    bpy.ops.object.bake(type=kind)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.filepath_raw = str(path)
    img.file_format = 'PNG'
    img.save()
    px = list(img.pixels[:400])  # tiny sanity sample
    log(f'bake {ch}: samples={samples} path={path.name}')
    return img


# ── armature + actions ─────────────────────────────────────────────────────────
def build_rig(meshes):
    scene = bpy.context.scene
    arm = bpy.data.armatures.new('M4A1_Rig')
    rig = bpy.data.objects.new('M4A1_Rig', arm)
    scene.collection.objects.link(rig)
    C.activate(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    rb = arm.edit_bones.new('SF_B_root')
    rb.head = (0.0, 0.0, 0.0); rb.tail = (0.06, 0.0, 0.0)
    for name, (x, y, z) in BONES.items():
        eb = arm.edit_bones.new(name)
        eb.head = Vector((x, y, z)) * MM
        eb.tail = eb.head + Vector((0.05, 0.0, 0.0))
        eb.parent = rb
        eb.use_connect = False
    bpy.ops.object.mode_set(mode='OBJECT')
    for ob in meshes:
        bone = ob['fb_bone']
        vg = ob.vertex_groups.new(name=bone)
        vg.add(list(range(len(ob.data.vertices))), 1.0, 'REPLACE')
        mod = ob.modifiers.new('Armature', 'ARMATURE')
        mod.object = rig
        mod.use_vertex_groups = True
        ob.parent = rig
        ob.matrix_parent_inverse = Matrix.Identity(4)
    rig.show_in_front = True
    arm.display_type = 'STICK'
    return rig


def rest_inv(pb):
    return pb.bone.matrix_local.to_3x3().inverted()


def pose_bone(rig, name, rx=0.0, ry=0.0, rz=0.0, loc=(0.0, 0.0, 0.0)):
    """Rotate about WORLD X, Y, Z (degrees, applied X then Y then Z) and move by loc (world mm)."""
    pb = rig.pose.bones[name]
    pb.rotation_mode = 'QUATERNION'
    inv = rest_inv(pb)
    q = Quaternion()
    for axis, deg in ((Vector((1, 0, 0)), rx), (Vector((0, 1, 0)), ry), (Vector((0, 0, 1)), rz)):
        if abs(deg) > 1e-9:
            q = Quaternion(inv @ axis, math.radians(deg)) @ q
    pb.rotation_quaternion = q
    pb.location = inv @ (Vector(loc) * MM)
    return pb


def make_action(rig, name, frames):
    """frames: list of (frame, {bone: dict(rx,ry,rz,loc)}) - every listed bone is keyed each frame."""
    rig.animation_data_create()
    rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion()
        pb.location = (0, 0, 0)
    act = bpy.data.actions.new(name)
    rig.animation_data.action = act
    animated = sorted({b for _, pose in frames for b in pose})
    for fr, pose in frames:
        for b in animated:
            val = pose.get(b, {})
            pb = pose_bone(rig, b, val.get('rx', 0.0), val.get('ry', 0.0), val.get('rz', 0.0), val.get('loc', (0.0, 0.0, 0.0)))
            pb.keyframe_insert('rotation_quaternion', frame=fr)
            pb.keyframe_insert('location', frame=fr)
    act.use_fake_user = True
    rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.rotation_quaternion = Quaternion()
        pb.location = (0, 0, 0)
    return act


def build_actions(rig):
    R = 'SF_B_root'
    acts = {}

    # Idle: slow breathing hold, 3 s loop
    acts['Idle'] = make_action(rig, 'Idle', [
        (1,  {R: dict(ry=-0.30, rx=0.25, loc=(0, 0, 0.4))}),
        (23, {R: dict(ry=-0.10, rx=0.10, loc=(0.2, 0, 0.0))}),
        (46, {R: dict(ry=0.35, rx=-0.30, loc=(0, 0, -0.5))}),
        (68, {R: dict(ry=0.10, rx=-0.10, loc=(-0.2, 0, 0.0))}),
        (91, {R: dict(ry=-0.30, rx=0.25, loc=(0, 0, 0.4))}),
    ])
    # Walk: 1 s loop, two steps
    acts['Walk'] = make_action(rig, 'Walk', [
        (1,  {R: dict(ry=0.8, rx=1.4, rz=0.4, loc=(0.5, 0, 0.6))}),
        (9,  {R: dict(ry=-0.5, rx=0.0, rz=0.0, loc=(0.0, 0, 1.4))}),
        (16, {R: dict(ry=-0.8, rx=-1.4, rz=-0.4, loc=(-0.5, 0, 0.6))}),
        (24, {R: dict(ry=0.5, rx=0.0, rz=0.0, loc=(0.0, 0, -0.3))}),
        (31, {R: dict(ry=0.8, rx=1.4, rz=0.4, loc=(0.5, 0, 0.6))}),
    ])
    # Sprint: 0.6 s loop, muzzle down-left carry
    acts['Sprint'] = make_action(rig, 'Sprint', [
        (1,  {R: dict(ry=4.5, rx=2.8, rz=2.5, loc=(1.0, 2.0, 1.0))}),
        (6,  {R: dict(ry=3.0, rx=0.0, rz=1.0, loc=(0.0, 1.0, 2.6))}),
        (11, {R: dict(ry=4.5, rx=-2.8, rz=2.5, loc=(-1.0, 2.0, 1.0))}),
        (16, {R: dict(ry=3.0, rx=0.0, rz=1.0, loc=(0.0, 1.0, -0.2))}),
        (21, {R: dict(ry=4.5, rx=2.8, rz=2.5, loc=(1.0, 2.0, 1.0))}),
    ])
    # Equip: raise from low-ready, charging handle cycles on the way up
    acts['Equip'] = make_action(rig, 'Equip', [
        (1,  {R: dict(ry=34.0, rx=6.0, loc=(0, -10, -105)), 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (8,  {R: dict(ry=22.0, rx=4.0, loc=(0, -7, -70)),  'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (13, {R: dict(ry=10.0, rx=2.0, loc=(0, -3, -30)),  'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (16, {R: dict(ry=5.0, rx=1.0, loc=(0, -1, -12)),   'FB_M4_charge': dict(loc=(-46, 0, 0)), 'FB_M4_bolt': dict(loc=(-30, 0, 0))}),
        (20, {R: dict(ry=1.0, rx=0.0, loc=(0, 0, -2)),     'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (25, {R: dict(ry=-1.2, rx=0.0, loc=(0, 0, 0.8)),   'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (30, {R: dict(ry=0.0),                             'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
    ])
    # Unequip: lower to low-ready
    acts['Unequip'] = make_action(rig, 'Unequip', [
        (1,  {R: dict(ry=0.0)}),
        (8,  {R: dict(ry=8.0, rx=2.0, loc=(0, -2, -16))}),
        (18, {R: dict(ry=22.0, rx=5.0, loc=(0, -7, -66))}),
        (28, {R: dict(ry=34.0, rx=6.0, loc=(0, -10, -105))}),
    ])
    # Fire: recoil impulse, bolt carrier cycles, trigger breaks and resets
    acts['Fire'] = make_action(rig, 'Fire', [
        (1,  {R: {}, 'FB_M4_bolt': {}, 'FB_M4_trigger': {}, 'FB_M4_cover': {}}),
        (2,  {R: dict(ry=-2.6, rx=0.8, loc=(-5.0, 0, 0.9)), 'FB_M4_bolt': dict(loc=(-30, 0, 0)),
              'FB_M4_trigger': dict(ry=17.0), 'FB_M4_cover': dict(rx=3.0)}),
        (3,  {R: dict(ry=-3.4, rx=1.1, loc=(-8.0, 0, 1.3)), 'FB_M4_bolt': dict(loc=(-33, 0, 0)),
              'FB_M4_trigger': dict(ry=18.0), 'FB_M4_cover': dict(rx=3.6)}),
        (5,  {R: dict(ry=-1.9, rx=0.6, loc=(-5.0, 0, 0.7)), 'FB_M4_bolt': dict(loc=(-8, 0, 0)),
              'FB_M4_trigger': dict(ry=8.0), 'FB_M4_cover': dict(rx=1.4)}),
        (7,  {R: dict(ry=-0.7, rx=0.2, loc=(-2.0, 0, 0.2)), 'FB_M4_bolt': {},
              'FB_M4_trigger': dict(ry=1.0), 'FB_M4_cover': dict(rx=-0.8)}),
        (10, {R: {}, 'FB_M4_bolt': {}, 'FB_M4_trigger': {}, 'FB_M4_cover': {}}),
        (12, {R: {}, 'FB_M4_bolt': {}, 'FB_M4_trigger': {}, 'FB_M4_cover': {}}),
    ])
    # Reload: tilt, drop magazine, seat fresh magazine, rack charging handle, return
    tilt = dict(ry=11.0, rx=13.0, loc=(0, 2, -10))
    acts['Reload'] = make_action(rig, 'Reload', [
        (1,  {R: {}, 'FB_M4_mag': {}, 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (10, {R: dict(ry=8.0, rx=9.0, loc=(0, 1, -6)), 'FB_M4_mag': {}, 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (18, {R: tilt, 'FB_M4_mag': dict(loc=(4, 0, -105), rx=-14), 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (26, {R: tilt, 'FB_M4_mag': dict(loc=(16, 0, -330), rx=-26), 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (42, {R: tilt, 'FB_M4_mag': dict(loc=(16, 0, -330), rx=-26), 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (50, {R: tilt, 'FB_M4_mag': dict(loc=(4, 0, -105), rx=-14), 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (57, {R: tilt, 'FB_M4_mag': dict(loc=(0, 0, 2), rx=0), 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (61, {R: tilt, 'FB_M4_mag': {}, 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (66, {R: tilt, 'FB_M4_mag': {}, 'FB_M4_charge': dict(loc=(-48, 0, 0)), 'FB_M4_bolt': dict(loc=(-32, 0, 0))}),
        (70, {R: dict(ry=9.0, rx=10.0, loc=(0, 1, -7)), 'FB_M4_mag': {}, 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (78, {R: dict(ry=4.0, rx=4.0, loc=(0, 0, -2)), 'FB_M4_mag': {}, 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (86, {R: dict(ry=-1.0, loc=(0, 0, 0.5)), 'FB_M4_mag': {}, 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
        (96, {R: {}, 'FB_M4_mag': {}, 'FB_M4_charge': {}, 'FB_M4_bolt': {}}),
    ])
    # ADS: gun comes up and centres on the sight line
    acts['ADS'] = make_action(rig, 'ADS', [
        (1,  {R: {}}),
        (6,  {R: dict(loc=(10, 0, 6))}),
        (12, {R: dict(loc=(20, 0, 12))}),
        (16, {R: dict(loc=(22, 0, 14))}),
    ])
    return acts


# ── LMA export ─────────────────────────────────────────────────────────────────
def to_file(v_mm):
    """Blender mm (x muzzle, y left, z up) -> engine LMA units (x fwd, y up, z left).

    Matches the shipped guns: +Z is the shooter's left, -Z the right.  This mapping
    is a reflection, so export_lma() reverses the triangle winding.
    """
    return (v_mm[0] * U_PER_MM, v_mm[2] * U_PER_MM, v_mm[1] * U_PER_MM)


def export_lma(meshes, arm_actions):
    me_uv_cache = {}
    per_bone = {}
    for ob in meshes:
        per_bone.setdefault(ob['fb_bone'], []).append(ob)
    nodes = [
        {'name': 'SF_B_root', 'parent': '', 'pos': (0.0, 0.0, 0.0), 'rot': (0.0, 0.0, 0.0, 1.0), 'scale': (1.0, 1.0, 1.0)},
    ]
    for sname, sp in SOCKETS.items():
        nodes.append({'name': sname, 'parent': 'SF_B_root', 'pos': to_file(sp),
                      'rot': (0.0, 0.0, 0.0, 1.0), 'scale': (1.0, 1.0, 1.0)})
    node_index = {n['name']: i for i, n in enumerate(nodes)}
    for bname, piv in BONES.items():
        node_index[bname] = len(nodes)
        nodes.append({'name': bname, 'parent': 'SF_B_root', 'pos': to_file(piv),
                      'rot': (0.0, 0.0, 0.0, 1.0), 'scale': (1.0, 1.0, 1.0)})

    meshes_out = []
    bone_order = ['SF_B_root'] + list(BONES.keys())
    all_pos = []
    tri_total = 0
    for bone in bone_order:
        objs = per_bone.get(bone, [])
        if not objs:
            continue
        piv = (0.0, 0.0, 0.0) if bone == 'SF_B_root' else BONES[bone]
        piv_file = to_file(piv)
        verts_out = []
        idx_out = []
        cache = {}
        for ob in objs:
            me = ob.data
            me.calc_loop_triangles()
            uv = me.uv_layers.active.data
            corner = me.corner_normals
            for tri in me.loop_triangles:
                tri_idx = []
                for li, vi in zip(tri.loops, tri.vertices):
                    n = corner[li].vector.normalized()
                    u, v = uv[li].uv
                    key = (vi, round(n.x, 3), round(n.y, 3), round(n.z, 3), round(u, 5), round(v, 5))
                    out_i = cache.get(key)
                    if out_i is None:
                        co = me.vertices[vi].co
                        lx, ly, lz = co.x * 1000.0 - piv[0], co.y * 1000.0 - piv[1], co.z * 1000.0 - piv[2]
                        pos = to_file((lx, ly, lz))
                        nrm = (n.x, n.z, n.y)
                        out_i = len(verts_out)
                        cache[key] = out_i
                        verts_out.append({'original': out_i, 'pos': pos, 'normal': nrm, 'uv': (u, 1.0 - v)})
                        all_pos.append((pos[0] + piv_file[0], pos[1] + piv_file[1], pos[2] + piv_file[2]))
                    tri_idx.append(out_i)
                # (x, z, y) is a reflection: reverse the winding so faces stay outward.
                idx_out.extend((tri_idx[0], tri_idx[2], tri_idx[1]))
        tri_total += len(idx_out) // 3
        meshes_out.append({'node': node_index[bone], 'original_vertices': len(verts_out),
                           'submeshes': [{'material': 0, 'vertices': verts_out, 'indices': idx_out}]})
    model = {
        'kind': 'LMA', 'nodes': nodes,
        'materials': [{'name': 'EMFX Default', 'layers': [LAYER]}],
        'meshes': meshes_out, 'motion': [],
    }
    exp = ASSETS / 'export'
    exp.mkdir(parents=True, exist_ok=True)
    lma_path = exp / 'sf_a_g_m4a1.lma'
    blob = sfc.write_lma(model)
    lma_path.write_bytes(blob)
    log(f'export LMA {lma_path.name} bytes={len(blob)} nodes={len(nodes)} meshes={len(meshes_out)} tris={tri_total}')

    lo = [min(p[i] for p in all_pos) for i in range(3)]
    hi = [max(p[i] for p in all_pos) for i in range(3)]
    manifest = {
        'asset': 'M4A1', 'layer': LAYER, 'atlas': f'export/{LAYER}.png', 'atlas_size': TEX,
        'pbr_maps': ['export/' + LAYER + '.png', 'textures/m4a1_normal.png', 'textures/m4a1_roughness.png', 'textures/m4a1_metallic.png'],
        'master_blend': 'm4a1.blend',
        'lma': 'export/sf_a_g_m4a1.lma', 'lma_bytes': len(blob),
        'nodes': [n['name'] for n in nodes],
        'sockets': {n['name']: n['pos'] for n in nodes if n['name'] in SOCKETS},
        'component_bones': {k: [round(c, 4) for c in to_file(p)] for k, p in BONES.items()},
        'bounds_units': {'lo': [round(c, 4) for c in lo], 'hi': [round(c, 4) for c in hi],
                         'length_mm': round((hi[0] - lo[0]) * 2.33, 1), 'height_mm': round((hi[1] - lo[1]) * 2.33, 1)},
        'triangles': tri_total, 'part_meshes': len(meshes_out),
        'actions': sorted(arm_actions.keys()),
        'scale_mm_per_unit': 2.33,
        'renderer_texture_mode': 'single diffuse RGBA per draw (engine world.hlsl); PBR maps ship in the .blend and textures/',
    }
    (ASSETS / 'm4a1_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest


def main():
    bpy.ops.wm.open_mainfile(filepath=str(ASSETS / 'm4a1_geometry.blend'))
    scene = bpy.context.scene
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and 'fb_role' in o.keys()]
    log(f'objects={len(meshes)}')

    # 1. procedural role materials
    role_mats = {role: build_role_material(role) for role in ROLES}
    for ob in meshes:
        role = ob['fb_role']
        if role not in role_mats:
            raise SystemExit(f'unknown role {role} on {ob.name}')
        ob.data.materials.clear()
        ob.data.materials.append(role_mats[role])
        for p in ob.data.polygons:
            p.material_index = 0
    for m in role_mats.values():
        nt = m.node_tree
        node = nt.nodes.new('ShaderNodeTexImage')
        node.name = 'fb_bake_target'
        for n in nt.nodes:
            n.select = False
        node.select = True
        nt.nodes.active = node

    # 2. UVs shared atlas
    unwrap_and_pack(meshes)

    # 3. bake the single-object copy into the shared atlas
    tmp_img = bpy.data.images.new('bake_tmp', 16, 16)
    copies = []
    for ob in meshes:
        d = ob.copy(); d.data = ob.data.copy()
        scene.collection.objects.link(d)
        d.data.materials.clear(); d.data.materials.append(role_mats[ob['fb_role']])
        for p in d.data.polygons:
            p.material_index = 0
        copies.append(d)
    for o in bpy.data.objects:
        o.select_set(False)
    for d in copies:
        d.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    bake_ob = bpy.context.view_layer.objects.active
    bake_ob.name = 'fb_bake'

    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.world = scene.world or bpy.data.worlds.new('fb_world')
    TEXDIR = ASSETS / 'textures'
    TEXDIR.mkdir(parents=True, exist_ok=True)
    EXPDIR = ASSETS / 'export'
    EXPDIR.mkdir(parents=True, exist_ok=True)
    # the diffuse base colour IS the engine atlas (one copy, no duplicate); the other PBR maps
    # (normal / roughness / metallic) ship in textures/ for the .blend and engine upgrades
    passes = [('color', 'EMIT', 4, EXPDIR / f'{LAYER}.png'),
              ('rough', 'EMIT', 2, TEXDIR / 'm4a1_roughness.png'),
              ('metal', 'EMIT', 2, TEXDIR / 'm4a1_metallic.png'),
              ('normal', 'NORMAL', 2, TEXDIR / 'm4a1_normal.png')]
    for ch, kind, smp, path in passes:
        bake_pass(bake_ob, role_mats, ch, kind, path, smp)
    bpy.data.objects.remove(bake_ob, do_unlink=True)

    # 4. final PBR material for the .blend (images stay on disk next to the .blend)
    pbr = bpy.data.materials.new('M4A1_PBR')
    pbr.use_nodes = True
    nt = pbr.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    def tex(path, cs, x, y):
        n = nt.nodes.new('ShaderNodeTexImage')
        img = bpy.data.images.load(str(Path(path)), check_existing=True)
        img.colorspace_settings.name = cs
        n.image = img
        n.location = (x, y)
        return n

    n_col = tex(EXPDIR / f'{LAYER}.png', 'sRGB', -700, 300)
    n_rgh = tex(TEXDIR / 'm4a1_roughness.png', 'Non-Color', -700, 0)
    n_met = tex(TEXDIR / 'm4a1_metallic.png', 'Non-Color', -700, -300)
    n_nrm = tex(TEXDIR / 'm4a1_normal.png', 'Non-Color', -700, -600)
    nm = nt.nodes.new('ShaderNodeNormalMap'); nm.location = (-380, -600)
    nm.inputs['Strength'].default_value = 1.0
    nt.links.new(n_nrm.outputs['Color'], nm.inputs['Color'])
    nt.links.new(n_col.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(n_rgh.outputs['Color'], bsdf.inputs['Roughness'])
    nt.links.new(n_met.outputs['Color'], bsdf.inputs['Metallic'])
    nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    pbr.use_fake_user = True

    # 5. rig + actions
    rig = build_rig(meshes)
    acts = build_actions(rig)

    for ob in meshes:
        ob.data.materials.clear()
        ob.data.materials.append(pbr)
        for p in ob.data.polygons:
            p.material_index = 0

    # 6. export LMA + manifest (uses the baked atlas UVs on the meshes)
    manifest = export_lma(meshes, acts)
    log('manifest', json.dumps({k: manifest[k] for k in ('triangles', 'part_meshes', 'bounds_units')}))

    # 7. save the master .blend
    scene.frame_start = 1
    scene.frame_end = 96
    scene.frame_set(1)
    # images stay external (relative //textures/... and //export/...) so the .blend stays small
    for im in bpy.data.images:
        if im.source == 'FILE' and im.filepath:
            try:
                im.filepath = bpy.path.relpath(bpy.path.abspath(im.filepath))
            except Exception as e:
                log('relpath failed', im.name, e)
    bpy.ops.wm.save_as_mainfile(filepath=str(ASSETS / 'm4a1.blend'))
    log('saved', ASSETS / 'm4a1.blend')


if __name__ == '__main__':
    main()
