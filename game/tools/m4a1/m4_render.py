"""Frontborne M4A1 production asset - Blender render script (Cycles, CPU, headless).

    blender -b game/assets/m4a1/m4a1.blend -P game/tools/m4a1/m4_render.py -- \
        --out game/assets/m4a1/renders [--res 1280x720] [--samples 48] [--only clay,side]
        [--blend path] [--frames 1,15,30]

Views (from the actual mesh, never from concept art):
    left_ortho, right_ortho, top_ortho, front_three_quarter, rear_three_quarter,
    wireframe, clay, textured, first_person_hip, first_person_ads,
    reload_preview, third_person_preview
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

MM = 0.001
SIGHT_Z = 66.0


def parse_args():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    opt = {'out': None, 'res': '1280x720', 'samples': '48', 'only': '', 'frames': '1', 'prefix': ''}
    i = 0
    while i < len(argv):
        k = argv[i].lstrip('-')
        if k in opt and i + 1 < len(argv):
            opt[k] = argv[i + 1]
            i += 2
        else:
            i += 1
    return opt


def setup_world(scene, textured=False):
    world = bpy.data.worlds.new('fb_world')
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    if textured:
        bg.inputs['Color'].default_value = (0.11, 0.125, 0.145, 1)
        bg.inputs['Strength'].default_value = 0.55
    else:
        bg.inputs['Color'].default_value = (0.16, 0.17, 0.19, 1)
        bg.inputs['Strength'].default_value = 0.45
    # remove old lights/cameras
    for ob in list(bpy.data.objects):
        if ob.type in ('LIGHT', 'CAMERA'):
            bpy.data.objects.remove(ob, do_unlink=True)
    # studio floor for perspective shots
    if 'fb_floor' not in bpy.data.objects:
        bpy.ops.mesh.primitive_plane_add(size=6.0, location=(0.05, 0.0, -0.30))
        floor = bpy.context.active_object
        floor.name = 'fb_floor'
        m = bpy.data.materials.new('fb_floor_mat')
        m.use_nodes = True
        bsdf = m.node_tree.nodes['Principled BSDF']
        bsdf.inputs['Base Color'].default_value = (0.08, 0.085, 0.095, 1)
        bsdf.inputs['Roughness'].default_value = 0.65
        floor.data.materials.append(m)

    def sun(name, rot, energy, color, angle=8.0):
        l = bpy.data.lights.new(name, 'SUN')
        l.energy = energy
        l.color = color
        l.angle = math.radians(angle)
        o = bpy.data.objects.new(name, l)
        scene.collection.objects.link(o)
        o.rotation_euler = Euler((math.radians(rot[0]), math.radians(rot[1]), math.radians(rot[2])), 'XYZ')
        return o

    # key from front-left-above, fill from the right, rim from behind-above
    sun('key', (52, 0, 128), 4.2 if textured else 3.4, (1.0, 0.97, 0.93))
    sun('fill', (62, 0, -70), 1.2, (0.82, 0.9, 1.0), angle=25)
    sun('rim', (118, 0, 10), 2.2 if textured else 1.6, (1.0, 0.98, 0.95), angle=12)


def new_camera(scene, name='fb_cam'):
    cam = bpy.data.cameras.new(name)
    ob = bpy.data.objects.new(name, cam)
    scene.collection.objects.link(ob)
    scene.camera = ob
    return ob


def aim(ob, loc, target, up='Y'):
    ob.location = Vector(loc)
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat('-Z', up).to_euler()


def ortho_cam(scene, loc, target, scale, up='Y'):
    ob = new_camera(scene)
    ob.data.type = 'ORTHO'
    ob.data.ortho_scale = scale
    ob.data.clip_start = 0.01
    ob.data.clip_end = 50
    aim(ob, loc, target, up)
    return ob


def persp_cam(scene, loc, target, lens=55, up='Y'):
    ob = new_camera(scene)
    ob.data.lens = lens
    ob.data.clip_start = 0.005
    ob.data.clip_end = 50
    aim(ob, loc, target, up)
    return ob


def setup_render(scene, res, samples):
    w, h = [int(v) for v in res.lower().split('x')]
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = int(samples)
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 0
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 70
    scene.render.threads_mode = 'AUTO'


# ── clay / wireframe / textured material overrides ─────────────────────────────
def clay_material():
    m = bpy.data.materials.get('fb_clay') or bpy.data.materials.new('fb_clay')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = (0.52, 0.53, 0.55, 1)
    bsdf.inputs['Roughness'].default_value = 0.52
    bsdf.inputs['Metallic'].default_value = 0.0
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.35
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return m


def set_clay(scene, on):
    clay = clay_material()
    vl = scene.view_layers[0]
    vl.material_override = clay if on else None


def make_wire_duplicates(scene):
    """Duplicate every visible mesh as a wire shell coloured for the wireframe view."""
    wire_mat = bpy.data.materials.get('fb_wire') or bpy.data.materials.new('fb_wire')
    wire_mat.use_nodes = True
    nt = wire_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (0.015, 0.02, 0.03, 1)
    em.inputs['Strength'].default_value = 1.0
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    made = []
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and 'fb_bone' in o.keys()]
    for o in meshes:
        dup = o.copy()
        dup.data = o.data.copy()
        dup.name = 'wire_' + o.name
        scene.collection.objects.link(dup)
        o.hide_render = True
        # keep original materials for the clay base: clay override only covers material slots,
        # so the wire shells need the wire material in every slot
        dup.data.materials.clear()
        dup.data.materials.append(wire_mat)
        mod = dup.modifiers.new('wire', 'WIREFRAME')
        mod.thickness = 0.00042
        mod.use_replace = True
        mod.use_even_offset = False
        made.append((o, dup))
    return made


def restore_wire(made):
    for o, dup in made:
        bpy.data.objects.remove(dup, do_unlink=True)
        o.hide_render = False


def hide_floor(scene, hidden):
    f = bpy.data.objects.get('fb_floor')
    if f:
        f.hide_render = hidden


def set_pose(scene, frame, action_name=None):
    arm = bpy.data.objects.get('M4A1_Rig')
    if arm is not None:
        if arm.animation_data is None:
            arm.animation_data_create()
        if action_name is not None and action_name in bpy.data.actions:
            act = bpy.data.actions[action_name]
            arm.animation_data.action = act
            if hasattr(arm.animation_data, 'action_slot') and getattr(act, 'slots', None):
                arm.animation_data.action_slot = act.slots[0]
    bpy.context.view_layer.update()
    scene.frame_set(frame)
    bpy.context.view_layer.update()


def clear_pose(scene):
    arm = bpy.data.objects.get('M4A1_Rig')
    if arm is not None:
        if arm.animation_data is None:
            arm.animation_data_create()
        arm.animation_data.action = None
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    scene.frame_set(1)
    bpy.context.view_layer.update()


def render_to(scene, path):
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print('FB_M4_RENDER', path)


def main():
    opt = parse_args()
    scene = bpy.context.scene
    out = Path(opt['out']) if opt['out'] else Path(bpy.path.abspath('//renders'))
    out.mkdir(parents=True, exist_ok=True)
    only = [s.strip() for s in opt['only'].split(',') if s.strip()]
    textured_scene = 'textured' in only or 'first_person_hip' in only or 'first_person_ads' in only or 'reload_preview' in only or 'third_person_preview' in only or not only
    setup_world(scene, textured=textured_scene)
    setup_render(scene, opt['res'], opt['samples'])
    clr = scene.render.film_transparent
    floor = bpy.data.objects.get('fb_floor')

    center_side = (0.050, 0.0, -0.036)   # mid-length, mid-height of the gun (m)
    prefix = opt['prefix']

    def want(name):
        return not only or name in only

    # 1-2. left / right orthographic
    if want('left_ortho'):
        clear_pose(scene); set_clay(scene, True); hide_floor(scene, True)
        ortho_cam(scene, (center_side[0], 2.0, center_side[2]), center_side, 0.96)
        render_to(scene, out / f'{prefix}left_ortho.png')
    if want('right_ortho'):
        clear_pose(scene); set_clay(scene, True); hide_floor(scene, True)
        ortho_cam(scene, (center_side[0], -2.0, center_side[2]), center_side, 0.96)
        render_to(scene, out / f'{prefix}right_ortho.png')
    if want('top_ortho'):
        clear_pose(scene); set_clay(scene, True); hide_floor(scene, True)
        ortho_cam(scene, (center_side[0], 0.0, 2.0), center_side, 0.96, up='Y')
        render_to(scene, out / f'{prefix}top_ortho.png')
    if want('front_three_quarter'):
        clear_pose(scene); set_clay(scene, True); hide_floor(scene, True)
        ortho_cam(scene, (1.10, 0.78, 0.48), center_side, 0.93)
        render_to(scene, out / f'{prefix}front_three_quarter.png')
    if want('rear_three_quarter'):
        clear_pose(scene); set_clay(scene, True); hide_floor(scene, True)
        ortho_cam(scene, (-1.02, -0.78, 0.42), center_side, 0.93)
        render_to(scene, out / f'{prefix}rear_three_quarter.png')
    if want('clay'):
        clear_pose(scene); set_clay(scene, True); hide_floor(scene, False)
        persp_cam(scene, (0.95, -0.72, 0.42), (0.10, 0.0, -0.04), lens=62)
        render_to(scene, out / f'{prefix}clay.png')
    if want('wireframe'):
        clear_pose(scene); set_clay(scene, True); hide_floor(scene, True)
        made = make_wire_duplicates(scene)
        ortho_cam(scene, (0.95, -0.78, 0.45), (0.06, 0.0, -0.03), 0.95)
        render_to(scene, out / f'{prefix}wireframe.png')
        restore_wire(made)
    if want('wireframe_side'):
        clear_pose(scene); set_clay(scene, True); hide_floor(scene, True)
        made = make_wire_duplicates(scene)
        ortho_cam(scene, (center_side[0], -2.0, center_side[2]), center_side, 0.96)
        render_to(scene, out / f'{prefix}wireframe_side.png')
        restore_wire(made)
    if want('textured'):
        clear_pose(scene); set_clay(scene, False); hide_floor(scene, False)
        persp_cam(scene, (0.95, -0.72, 0.42), (0.10, 0.0, -0.04), lens=62)
        render_to(scene, out / f'{prefix}textured.png')
    if want('textured_side'):
        clear_pose(scene); set_clay(scene, False); hide_floor(scene, True)
        ortho_cam(scene, (center_side[0], -2.0, center_side[2]), center_side, 0.96)
        render_to(scene, out / f'{prefix}textured_side.png')

    # first-person hip fire: camera 240 mm behind the receiver rear, 62 mm left, 52 mm above
    # the bore, looking straight down the gun axis (the engine draws the gun straight ahead)
    if want('first_person_hip'):
        clear_pose(scene); set_clay(scene, False); hide_floor(scene, True)
        cam = persp_cam(scene, (-0.355, 0.112, 0.082), (0.24, -0.070, -0.058), lens=36)
        cam.data.sensor_width = 36
        scene.render.resolution_x = 1280
        scene.render.resolution_y = 720
        render_to(scene, out / f'{prefix}first_person_hip.png')
    # aiming down the sights: the eye exactly on the sight line behind the rear aperture
    if want('first_person_ads'):
        clear_pose(scene); set_clay(scene, False); hide_floor(scene, True)
        cam = persp_cam(scene, (-0.210, 0.0, SIGHT_Z * MM), (-0.210 + 1.0, 0.0, SIGHT_Z * MM), lens=45)
        cam.data.sensor_width = 36
        render_to(scene, out / f'{prefix}first_person_ads.png')

    # reload animation preview: a strip of frames rendered from the reload action
    if want('reload_preview'):
        set_clay(scene, False); hide_floor(scene, True)
        frames = [int(f) for f in opt['frames'].split(',') if f.strip()]
        cam = persp_cam(scene, (0.98, -0.80, 0.46), (0.10, 0.0, -0.05), lens=52)
        for fr in frames:
            set_pose(scene, fr, 'Reload')
            render_to(scene, out / f'{prefix}reload_f{fr:03d}.png')
        clear_pose(scene)

    if want('third_person_preview'):
        clear_pose(scene); set_clay(scene, False); hide_floor(scene, True)
        cam = persp_cam(scene, (-0.62, -0.92, 0.42), (0.08, 0.0, -0.03), lens=68)
        render_to(scene, out / f'{prefix}third_person_preview.png')


if __name__ == '__main__':
    main()
