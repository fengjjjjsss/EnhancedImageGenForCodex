"""Prebuilt rigid neutral mesh parts driven by audited FK joint coordinates.

No skinning, inverse kinematics or identity model. Blender-only helper.
"""
import bpy
from mathutils import Matrix, Vector


def apply(objects, data, root):
    joints = {k: root @ Vector(v) for k, v in data['joints'].items()}
    for obj in objects:
        role = obj.get('rig_role')
        if not role:
            raise ValueError('Unbound mesh in standard humanoid template: ' + obj.name)
        if role == 'support':
            supports = data.get('supports', [])
            if len(supports) > 1: raise ValueError('Template supports one neutral seat')
            support = supports[0] if supports else None
            obj.hide_render = not bool(support)
            if support:
                lo, hi = Vector(support['min']), Vector(support['max'])
                obj.matrix_world = root @ Matrix.Translation((lo + hi) / 2) @ Matrix.Diagonal((*((hi - lo)), 1))
            continue
        a = joints[obj['joint_a']]
        b = joints[obj['joint_b']]
        if role == 'segment':
            direction = b - a
            if direction.length < 1e-6: raise ValueError('Degenerate skeleton segment')
            obj.matrix_world = Matrix.LocRotScale((a + b) / 2, direction.to_track_quat('Z', 'Y'), Vector((obj['radius'], obj['radius'], direction.length)))
        else:
            center = (a + b) / 2 + root.to_3x3() @ Vector((0, 0, obj.get('offset_z', 0)))
            obj.matrix_world = root @ Matrix.Identity(4)
            obj.matrix_world = Matrix.Translation(center) @ root.to_quaternion().to_matrix().to_4x4() @ Matrix.Diagonal((*obj['radii'], 1))
    return {k: list(v) for k, v in joints.items()}


def build(prefix, data, root, material):
    """One-time template construction; daily action calls only apply()."""
    objects = []
    def ball(name, a, b, radii, offset=0):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=1)
        obj = bpy.context.object; obj.name = prefix + name
        obj['rig_role'] = 'ball'; obj['joint_a'] = a; obj['joint_b'] = b
        obj['radii'] = radii; obj['offset_z'] = offset; objects.append(obj)
    for joint, parent in data['parents'].items():
        if not parent: continue
        radius = .057 if joint.startswith(('kn', 'an', 'hip')) else .035
        bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=1, radius2=.85, depth=1)
        obj = bpy.context.object; obj.name = prefix + 'segment_' + joint
        obj['rig_role'] = 'segment'; obj['joint_a'] = parent; obj['joint_b'] = joint; obj['radius'] = radius
        objects.append(obj)
        ball('joint_' + joint, joint, joint, [radius] * 3)
    ball('head', 'head', 'head', [.095, .10, .12], .07)
    ball('chest', 'spine', 'chest', [.16, .085, .15])
    ball('pelvis', 'root', 'root', [.13, .08, .09])
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object; obj.name = prefix + 'support'; obj['rig_role'] = 'support'; objects.append(obj)
    for obj in objects:
        obj.data.materials.clear(); obj.data.materials.append(material)
        for polygon in obj.data.polygons: polygon.use_smooth = True
    apply(objects, data, root)
    return objects
