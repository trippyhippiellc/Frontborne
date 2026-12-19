"""Frontborne M4A1 production asset - Blender modelling helpers.

Run inside Blender 4.5 (``blender -b --factory-startup -P m4_build.py``).

Model space (Blender, millimetres):
    +X  toward the muzzle (bore axis is the X axis through Y = 0, Z = 0)
    +Y  the shooter's LEFT   (the ejection port, forward assist, mag release and
                              brass deflector are on the right = -Y)
    +Z  up

The engine's LMA file frame is +X forward, +Y up, +Z left; ``m4_export.py``
turns these coordinates into it.
"""
from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

MM = 0.001  # modelling is in millimetres; the .blend keeps true scale in metres


# ── scene / object basics ───────────────────────────────────────────────────────
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    return scene


def mesh_object(name, verts, faces):
    """Build a mesh object from raw vertex/face lists (metres) and fix normals."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def activate(ob):
    for o in list(bpy.data.objects):
        try:
            o.select_set(False)
        except Exception:
            pass
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    return ob


def apply_modifier(ob, mod):
    activate(ob)
    bpy.ops.object.modifier_apply(modifier=mod.name)


def bevel(ob, width_mm=0.6, segments=2, angle_deg=32.0, profile=0.5):
    """Angle-limited bevel modifier (supporting loops for smooth highlights)."""
    m = ob.modifiers.new('bevel', 'BEVEL')
    m.width = width_mm * MM
    m.segments = segments
    m.limit_method = 'ANGLE'
    m.angle_limit = math.radians(angle_deg)
    m.profile = profile
    m.miter_outer = 'MITER_ARC'
    m.use_clamp_overlap = True
    apply_modifier(ob, m)
    return ob


def boolean(target, cutter, op='DIFFERENCE', delete_cutter=True):
    m = target.modifiers.new('bool', 'BOOLEAN')
    m.operation = op
    m.solver = 'EXACT'
    m.object = cutter
    apply_modifier(target, m)
    if delete_cutter:
        bpy.data.objects.remove(cutter, do_unlink=True)
    return target


def smooth(ob, angle_deg=34.0):
    """Smooth shading with sharp edges kept where the angle exceeds angle_deg."""
    activate(ob)
    try:
        bpy.ops.object.shade_auto_smooth(use_auto_smooth=True, angle=math.radians(angle_deg), keep_sharp_edges=True)
    except Exception:
        for p in ob.data.polygons:
            p.use_smooth = True
    return ob


def join(objs, name):
    for o in list(bpy.data.objects):
        try:
            o.select_set(False)
        except Exception:
            pass
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.data.name = name
    return ob


def transform(ob, matrix):
    ob.data.transform(matrix)
    ob.data.update()
    return ob


# ── 2D outlines ────────────────────────────────────────────────────────────────
def rounded_rect(hw, hh, r, seg=3):
    """Counter-clockwise rounded rectangle centred on (0,0). hw/hh are half sizes."""
    r = max(0.0, min(r, hw, hh))
    pts = []
    corners = [(hw - r, hh - r, 0.0), (-(hw - r), hh - r, 90.0), (-(hw - r), -(hh - r), 180.0), (hw - r, -(hh - r), 270.0)]
    for cx, cy, a0 in corners:
        if r <= 1e-6:
            pts.append((cx, cy))
            continue
        for i in range(seg + 1):
            a = math.radians(a0 + 90.0 * i / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def superellipse(hw, hh, n=2.6, count=28):
    """Rounded-rectangle-like closed outline (CCW)."""
    pts = []
    for i in range(count):
        t = 2.0 * math.pi * i / count
        c, s = math.cos(t), math.sin(t)
        pts.append((hw * math.copysign(abs(c) ** (2.0 / n), c), hh * math.copysign(abs(s) ** (2.0 / n), s)))
    return pts


def circle(r, count=24, phase=0.0):
    return [(r * math.cos(phase + 2 * math.pi * i / count), r * math.sin(phase + 2 * math.pi * i / count)) for i in range(count)]


def fillet_polyline(points, radius, seg=4):
    """Round the corners of a 2D polyline (list of (x, z)) with arcs."""
    pts = [Vector(p) for p in points]
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        v1 = (a - b)
        v2 = (c - b)
        l1, l2 = v1.length, v2.length
        if l1 < 1e-9 or l2 < 1e-9:
            continue
        v1.normalize()
        v2.normalize()
        ang = v1.angle(v2)
        if ang > math.pi - 0.05:
            out.append(b)
            continue
        d = min(radius, l1 * 0.45, l2 * 0.45)
        tan = d / math.tan(ang / 2.0)
        p1 = b + v1 * tan
        p2 = b + v2 * tan
        bis = (v1 + v2)
        if bis.length < 1e-9:
            out.append(b)
            continue
        bis.normalize()
        center = b + bis * (d / math.sin(ang / 2.0))
        a1 = math.atan2(p1.y - center.y, p1.x - center.x)
        a2 = math.atan2(p2.y - center.y, p2.x - center.x)
        da = a2 - a1
        while da > math.pi:
            da -= 2 * math.pi
        while da < -math.pi:
            da += 2 * math.pi
        for k in range(seg + 1):
            t = a1 + da * k / seg
            out.append(center + Vector((math.cos(t), math.sin(t))) * d)
    out.append(pts[-1])
    return [(p.x, p.y) for p in out]


# ── solids ─────────────────────────────────────────────────────────────────────
def prism_x(name, poly_yz, x0, x1):
    """Extrude a closed (y, z) outline along X from x0 to x1 (mm)."""
    n = len(poly_yz)
    verts = [(x0, y, z) for y, z in poly_yz] + [(x1, y, z) for y, z in poly_yz]
    faces = [list(range(n))[::-1], list(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, n + j, n + i])
    return mesh_object(name, [(v[0] * MM, v[1] * MM, v[2] * MM) for v in verts], faces)


def prism_z(name, poly_xy, z0, z1):
    """Extrude a closed (x, y) outline along Z from z0 to z1 (mm)."""
    n = len(poly_xy)
    verts = [(x, y, z0) for x, y in poly_xy] + [(x, y, z1) for x, y in poly_xy]
    faces = [list(range(n))[::-1], list(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, n + j, n + i])
    return mesh_object(name, [(v[0] * MM, v[1] * MM, v[2] * MM) for v in verts], faces)


def prism_y(name, poly_xz, y0, y1):
    """Extrude a closed (x, z) outline along Y from y0 to y1 (mm)."""
    n = len(poly_xz)
    verts = [(x, y0, z) for x, z in poly_xz] + [(x, y1, z) for x, z in poly_xz]
    faces = [list(range(n))[::-1], list(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, n + j, n + i])
    return mesh_object(name, [(v[0] * MM, v[1] * MM, v[2] * MM) for v in verts], faces)


def box(name, x0, x1, y0, y1, z0, z1):
    return prism_y(name, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y0, y1)


def lathe_x(name, profile, y0=0.0, z0=0.0, seg=32, a0=0.0, a1=2.0 * math.pi, closed=False):
    """Revolve an (x, radius) profile around an axis parallel to X through (y0, z0)."""
    full = abs((a1 - a0) - 2 * math.pi) < 1e-6
    cols = seg if full else seg + 1
    verts = []
    faces = []
    rings = []
    for (x, r) in profile:
        if r <= 1e-6:
            rings.append([len(verts)])
            verts.append((x, y0, z0))
        else:
            ring = []
            for i in range(cols):
                a = a0 + (a1 - a0) * i / seg
                ring.append(len(verts))
                verts.append((x, y0 + r * math.cos(a), z0 + r * math.sin(a)))
            rings.append(ring)
    pairs = [(rings[k], rings[k + 1]) for k in range(len(rings) - 1)]
    if closed:
        pairs.append((rings[-1], rings[0]))
    for ra, rb in pairs:
        if len(ra) == 1 and len(rb) == 1:
            continue
        for i in range(seg):
            j = (i + 1) % cols if full else i + 1
            if len(ra) == 1:
                faces.append([ra[0], rb[j], rb[i]])
            elif len(rb) == 1:
                faces.append([ra[i], ra[j], rb[0]])
            else:
                faces.append([ra[i], ra[j], rb[j], rb[i]])
    # end caps (n-gons) when the profile ends with a radius
    if not closed:
        if len(rings[0]) > 1:
            faces.append(rings[0][::-1])
        if len(rings[-1]) > 1:
            faces.append(rings[-1])
    return mesh_object(name, [(v[0] * MM, v[1] * MM, v[2] * MM) for v in verts], faces)


def lathe_axis(name, profile, origin, axis, seg=24, closed=False):
    """Revolve a (t, radius) profile along an arbitrary axis starting at origin (mm)."""
    o = Vector(origin)
    d = Vector(axis).normalized()
    ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((0, 1, 0))
    u = d.cross(ref).normalized()
    v = d.cross(u).normalized()
    rings = []
    verts = []
    for (t, r) in profile:
        c = o + d * t
        if r <= 1e-6:
            rings.append([len(verts)])
            verts.append(c)
        else:
            ring = []
            for i in range(seg):
                a = 2 * math.pi * i / seg
                ring.append(len(verts))
                verts.append(c + u * (r * math.cos(a)) + v * (r * math.sin(a)))
            rings.append(ring)
    faces = []
    pairs = [(rings[k], rings[k + 1]) for k in range(len(rings) - 1)]
    if closed:
        pairs.append((rings[-1], rings[0]))
    for ra, rb in pairs:
        if len(ra) == 1 and len(rb) == 1:
            continue
        for i in range(seg):
            j = (i + 1) % seg
            if len(ra) == 1:
                faces.append([ra[0], rb[j], rb[i]])
            elif len(rb) == 1:
                faces.append([ra[i], ra[j], rb[0]])
            else:
                faces.append([ra[i], ra[j], rb[j], rb[i]])
    if not closed:
        if len(rings[0]) > 1:
            faces.append(rings[0][::-1])
        if len(rings[-1]) > 1:
            faces.append(rings[-1])
    return mesh_object(name, [(p.x * MM, p.y * MM, p.z * MM) for p in verts], faces)


def torus(name, center, axis, R, r, seg_major=24, seg_minor=10):
    """A ring of major radius R and tube radius r around `axis` at `center` (mm)."""
    prof = [(R * math.sin(2 * math.pi * k / seg_minor), R * math.cos(2 * math.pi * k / seg_minor) + 0.0) for k in range(seg_minor)]
    # profile is (t along axis, radius from axis); shift so the ring sits at t = 0
    prof = [(t, R + dr) for (t, dr) in prof]
    return lathe_axis(name, prof, center, axis, seg=seg_major, closed=True)


def lobes_lathe_x(name, profile, lobes=8, depth=2.5, seg_per_lobe=4, y0=0.0, z0=0.0):
    """Revolve an (x, r) profile with `lobes` shallow radial lobes (star cap, knurled collar)."""
    seg = lobes * seg_per_lobe
    ob = lathe_x(name, profile, y0=y0, z0=z0, seg=seg)
    me = ob.data
    # outer columns are profile rings 1 and 2 of a 4-point closed profile
    n_rings = len(profile)
    for ring_idx in range(1, n_rings - 1):
        for i in range(seg):
            phase = (i % seg_per_lobe) / seg_per_lobe
            vi = ring_idx * seg + i
            if vi >= len(me.vertices):
                continue
            v = me.vertices[vi].co
            dy, dz = v.y * 1000 - y0, v.z * 1000 - z0
            l = math.hypot(dy, dz)
            if l < 1e-6:
                continue
            k = (l - depth * (1.0 - abs(2.0 * phase - 1.0))) / l
            me.vertices[vi].co.y = (y0 + dy * k) * MM
            me.vertices[vi].co.z = (z0 + dz * k) * MM
    me.update()
    return ob


def loft_x(name, sections, cap0=True, cap1=True):
    """Skin a list of cross-sections. sections: (x, [(y, z), ...]) all the same count."""
    verts = []
    n = len(sections[0][1])
    for x, pts in sections:
        for (y, z) in pts:
            verts.append((x, y, z))
    faces = []
    for k in range(len(sections) - 1):
        a, b = k * n, (k + 1) * n
        for i in range(n):
            j = (i + 1) % n
            faces.append([a + i, a + j, b + j, b + i])
    if cap0:
        faces.append(list(range(0, n))[::-1])
    if cap1:
        base = (len(sections) - 1) * n
        faces.append(list(range(base, base + n)))
    return mesh_object(name, [(v[0] * MM, v[1] * MM, v[2] * MM) for v in verts], faces)


def loft_sections(name, rings, cap=True):
    """Skin a list of rings (each a list of Vector mm points, same count)."""
    n = len(rings[0])
    if any(len(r) != n for r in rings):
        raise ValueError(f'loft_sections({name}): ring sizes differ: {[len(r) for r in rings]}')
    verts = [p for ring in rings for p in ring]
    faces = []
    for k in range(len(rings) - 1):
        a, b = k * n, (k + 1) * n
        for i in range(n):
            j = (i + 1) % n
            faces.append([a + i, a + j, b + j, b + i])
    if cap:
        faces.append(list(range(0, n))[::-1])
        base = (len(rings) - 1) * n
        faces.append(list(range(base, base + n)))
    return mesh_object(name, [(v.x * MM, v.y * MM, v.z * MM) for v in verts], faces)


def sweep_bar(name, path, width, thick, up_hint=(0.0, 1.0, 0.0), bevel_mm=0.6):
    """Sweep a rectangular bar (width across `up_hint`, thick across the path normal) along a 3D path."""
    pts = [Vector(p) for p in path]
    up = Vector(up_hint).normalized()
    rings = []
    n = len(pts)
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0])
        elif i == n - 1:
            t = (pts[-1] - pts[-2])
        else:
            t = (pts[i + 1] - pts[i - 1])
        t.normalize()
        side = up.cross(t)
        if side.length < 1e-6:
            side = Vector((1, 0, 0)).cross(t)
        side.normalize()
        u = t.cross(side).normalized()
        hw, ht = width * 0.5, thick * 0.5
        c = [(-hw, -ht), (hw, -ht), (hw, ht), (-hw, ht)]
        rings.append([p + u * a + side * b for a, b in c])
    ob = loft_sections(name, rings, cap=True)
    if bevel_mm > 0:
        bevel(ob, bevel_mm, 2, 40.0)
    return ob


# ── small part helpers ─────────────────────────────────────────────────────────
def bolt_head(name, center, axis, radius=3.0, height=1.6, socket=True):
    """A socket-head cap screw head (mm)."""
    c = Vector(center)
    d = Vector(axis).normalized()
    ob = lathe_axis(name, [(-1.0, radius), (0.0, radius), (height * 0.55, radius), (height, radius * 0.86), (height, 0.0)], c, d, seg=18)
    if socket:
        cut = lathe_axis(name + '_cut', [(-0.5, radius * 0.52), (height * 0.75, radius * 0.52), (height * 0.75, 0.0)], c, d, seg=6)
        boolean(ob, cut)
    return ob


def knurl_ring(name, x0, x1, r_in, r_out, teeth=28, y0=0.0, z0=0.0, depth=0.0):
    """A toothed collar around the X axis (delta ring, castle nut, windage knobs)."""
    prof = [(x0, r_in), (x0, r_out), (x1, r_out), (x1, r_in)]
    base = lathe_x(name, prof, y0=y0, z0=z0, seg=teeth * 2, closed=True)
    # push every other outer column inward to form straight knurls
    me = base.data
    verts = me.vertices
    xm0 = (x0 + (x1 - x0) * 0.0)
    cols = teeth * 2
    # outer-surface columns are the second and third profile rings (index 1 and 2)
    for ring_idx in (1, 2):
        for i in range(cols):
            vi = ring_idx * cols + i
            if i % 2 == 1 and vi < len(verts):
                v = verts[vi].co
                dy, dz = v.y * 1000 - y0, v.z * 1000 - z0
                l = math.hypot(dy, dz)
                if l > 1e-6:
                    k = (l - depth) / l
                    verts[vi].co.y = (y0 + dy * k) * MM
                    verts[vi].co.z = (z0 + dz * k) * MM
    me.update()
    return base
