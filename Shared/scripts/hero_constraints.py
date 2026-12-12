"""Registered local rotation bounds and geometric contact constraints (Blender)."""
from functools import lru_cache
import json
import math
from pathlib import Path

LIMITS = Path(__file__).resolve().parents[1] / 'assets/rigs/hero_motion_limits.json'


@lru_cache(maxsize=1)
def motion_profile():
    """Load local limits on first solve or verification, never for intent parsing."""
    return json.loads(LIMITS.read_text(encoding='utf-8-sig'))


def bounds(a):
    profile = motion_profile()
    rules = {**profile['common'], **profile['creature' if a.get('species_id') else 'humanoid']}
    if 'wing_root.L' in a.data.bones:
        rules.update(profile['winged'])
    return {b.name: value for b in a.data.bones for prefix, value in rules.items()
            if b.name.startswith(prefix)}


def angle(q):
    return math.degrees(min(q.angle, math.tau - q.angle))


def enforce(bone, limits, *, project=False):
    from mathutils import Quaternion
    q = bone.matrix_basis.to_quaternion()
    q.make_compatible(Quaternion())
    limit = limits.get(bone.name, 180)
    if angle(q) > limit + 0.001:
        if not project:
            raise ValueError(f'{bone.name} local rotation {angle(q):.2f} exceeds {limit} degrees')
        q = Quaternion().slerp(q, limit / angle(q))
    euler = q.to_euler('XYZ')
    for i, axis in enumerate('xyz'):
        if getattr(bone, 'use_ik_limit_' + axis):
            low, high = (getattr(bone, 'ik_' + key + '_' + axis) for key in ('min', 'max'))
            if not project and not low - 1e-6 <= euler[i] <= high + 1e-6:
                raise ValueError('Registered axis limit exceeded: ' + bone.name)
            euler[i] = min(high, max(low, euler[i]))
    if project:
        bone.rotation_euler = euler


def endpoint_chain(end, active):
    """Walk real ancestry up to this appendage's origin. Ignore joint marker bones."""
    if end.name.startswith('tail.'):
        prefixes, root = ('tail.',), ('tail.01',)
    elif end.name.startswith('wing_'):
        prefixes, root = ('wing_',), ('wing_root.',)
    else:
        root = ('upper_arm.', 'thigh.', 'upper.')
        prefixes = (*root, 'forearm.', 'hand.', 'shin.', 'foot.', 'lower.', 'paw.')
    chain = []
    for bone in [end, *end.parent_recursive]:
        if not active(bone.bone):
            raise ValueError('Disabled ancestor: ' + bone.name)
        if bone.name.startswith(prefixes) and '.twist.' not in bone.name:
            chain.append(bone)
        if bone.name.startswith(root):
            break
    if not chain or chain[0] != end or not chain[-1].name.startswith(root):
        raise ValueError('Unsupported endpoint: ' + end.name)
    return chain


def support_delta(point, points):
    """Shortest horizontal correction from a pelvis proxy to a support polygon."""
    from mathutils import Vector
    from mathutils.geometry import convex_hull_2d
    pts = [Vector(p) for p in sorted(set((p[0], p[1]) for p in points))]
    if len(pts) == 1:
        return pts[0] - point
    hull = [pts[i] for i in convex_hull_2d(pts)]
    offsets, signs = [], []
    for a, b in zip(hull, hull[1:] + hull[:1]):
        edge = b - a
        if edge.length_squared < 1e-14:
            continue
        signs.append(edge.cross(point - a))
        t = min(1., max(0., (point - a).dot(edge) / edge.length_squared))
        offsets.append(a + edge * t - point)
    if len(hull) > 2 and (min(signs) >= 0 or max(signs) <= 0):
        return Vector((0., 0.))
    return min(offsets, key=lambda v: v.length_squared)


def balance(bones, contacts):
    """Least-squares common translation for coupled foot plants, then support projection."""
    import bpy
    from mathutils import Vector
    feet = {n: Vector(p) for n, p in contacts.items() if n.startswith(('foot.', 'paw.'))}
    if len(feet) < 2:
        return {}
    if max(p.z for p in feet.values()) - min(p.z for p in feet.values()) > 1e-4:
        raise ValueError('Foot contacts require a common horizontal support plane')
    root = bones['root']
    delta = sum((p - bones[n].tail for n, p in feet.items()), Vector()) / len(feet)
    pelvis = bones['pelvis'].head
    xy = support_delta((pelvis + delta).xy, feet.values())
    delta += Vector((xy.x, xy.y, 0))
    root.location += root.bone.matrix_local.to_3x3().inverted() @ delta
    bpy.context.view_layer.update()
    return dict(supports=sorted(feet), root_delta_m=list(delta),
                pelvis_outside_m=support_delta(bones['pelvis'].head.xy, feet.values()).length)


def segment_distance(a, b, c, d):
    """Minimum distance on finite segments, including parallel and end-cap cases."""
    u, v, w = b - a, d - c, a - c
    x, y, z = u.dot(u), u.dot(v), v.dot(v)
    h, k = u.dot(w), v.dot(w)
    det = x*z - y*y
    candidates = [(0., k/z), (1., (k+y)/z), (-h/x, 0.), ((y-h)/x, 1.)]
    if det > 1e-10*x*z:
        candidates.append(((y*k-z*h)/det, (x*k-y*h)/det))
    return min((w + u*min(1., max(0., s)) - v*min(1., max(0., t))).length for s, t in candidates)


def collisions(a, active):
    """Interior capsule intersections between distinct major chains, using rest proxy radii."""
    import bpy
    from render_hero_rig_preview import proxy_radii
    proxies = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.get('proxy_group')]
    radii = proxy_radii(proxies, a.data.bones)
    parts = []
    for b in a.pose.bones:
        n = b.name
        if not active(b.bone) or n not in radii or '.twist.' in n:
            continue
        if n.startswith(('upper_arm.', 'forearm.', 'hand.', 'upper.fore.', 'lower.fore.', 'paw.fore.')):
            group = 'front.' + n[-1]
        elif n.startswith(('thigh.', 'shin.', 'foot.', 'upper.hind.', 'lower.hind.', 'paw.hind.')):
            group = 'rear.' + n[-1]
        elif n.startswith(('wing_upper.', 'wing_forearm.', 'wing_wrist.', 'wing_palm.')):
            group = 'wing.' + n[-1]
        elif n.startswith('tail.'):
            group = 'tail'
        elif n.startswith(('spine.', 'chest', 'neck.')):
            group = 'trunk'
        else:
            continue
        parts.append((group, b, radii[n]))
    hits = []
    for i, (g, b, r) in enumerate(parts):
        for f, c, s in parts[:i]:
            if f == g:
                continue
            clearance = (r + s) * 0.65
            # Ignore anatomical overlap already present at registered attachments.
            rest = segment_distance(b.bone.head_local, b.bone.tail_local,
                                    c.bone.head_local, c.bone.tail_local)
            gap = segment_distance(b.head, b.tail, c.head, c.tail)
            depth = min(rest, clearance) - gap
            # At an already overlapping socket the proxy is approximate. Permit a
            # small relative skin margin, never a full additional capsule radius.
            margin = .1 * min(r, s) if rest < clearance else 0.
            if depth > margin + 1e-4:
                hits.append(dict(pair=[b.name, c.name], penetration_m=depth))
    return hits


def separate(a, rotations, active):
    """Shorten angular excursions on the colliding branch only. Preserve the best trial."""
    import bpy
    from mathutils import Quaternion
    applied = {}
    hits = collisions(a, active)
    for _ in range(4):
        if not hits:
            break
        names = []
        for hit in hits:
            for name in hit['pair']:
                b = a.pose.bones[name]
                if name.startswith(('spine.', 'neck.', 'chest')):
                    continue
                for joint in endpoint_chain(b, active):
                    if joint.name in rotations and joint.name not in names:
                        names.append(joint.name)
        best = sum(h['penetration_m'] for h in hits)
        choice = None
        for name in names:
            b = a.pose.bones[name]
            original = b.rotation_euler.copy()
            for scale in (.9, .7, .5, .25, 0.):
                b.rotation_euler = Quaternion().slerp(original.to_quaternion(), scale).to_euler('XYZ')
                bpy.context.view_layer.update()
                trial = collisions(a, active)
                cost = sum(h['penetration_m'] for h in trial)
                if cost < best - 1e-6:
                    best = cost
                    choice = name, b.rotation_euler.copy(), trial
                if not trial:
                    break
            b.rotation_euler = original
            bpy.context.view_layer.update()
            if best == 0:
                break
        if not choice:
            break
        name, rotation, hits = choice
        applied.setdefault(name, list(rotations[name]))
        a.pose.bones[name].rotation_euler = rotation
        rotations[name] = [math.degrees(x) for x in rotation]
        bpy.context.view_layer.update()
    return applied
