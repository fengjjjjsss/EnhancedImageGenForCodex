"""Verify one loaded three-layer base file from a fresh Blender process."""
import json
import math
from pathlib import Path
import sys

import bpy


LAYER_NAMES = ('L1_RIG', 'L2_BODY', 'L3_IDENTITY')


def matrix_distance(a, b):
    return max(
        abs(a[row][column] - b[row][column])
        for row in range(4)
        for column in range(4)
    )


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    record = config['record']
    scene = bpy.context.scene
    collections = {name: bpy.data.collections.get(name) for name in LAYER_NAMES}
    missing = [name for name, collection in collections.items() if collection is None]
    if missing:
        raise ValueError('Missing layer collections: ' + ', '.join(missing))
    layer_objects = {name: list(collections[name].objects) for name in LAYER_NAMES}
    all_objects = [obj for name in LAYER_NAMES for obj in layer_objects[name]]
    if len(all_objects) != len(set(all_objects)):
        raise ValueError('An object belongs to more than one three-layer collection')
    if not layer_objects['L1_RIG']:
        raise ValueError('L1_RIG is empty')
    if not layer_objects['L2_BODY']:
        raise ValueError('L2_BODY is empty')
    if not layer_objects['L3_IDENTITY']:
        raise ValueError('L3_IDENTITY has no anchors')
    for obj in layer_objects['L1_RIG']:
        if obj.get('layer_role') not in {'L1_RIG', 'L1_RIG_HELPER'}:
            raise ValueError(obj.name + ': invalid L1 layer role')
    for obj in layer_objects['L2_BODY']:
        if obj.get('layer_role') != 'L2_BODY':
            raise ValueError(obj.name + ': invalid L2 layer role')
        if obj.type != 'MESH' or obj.name.startswith('ID_'):
            raise ValueError(obj.name + ': identity object joined into body layer')
    for obj in layer_objects['L3_IDENTITY']:
        if obj.get('layer_role') != 'L3_IDENTITY_ANCHOR':
            raise ValueError(obj.name + ': invalid L3 layer role')
        if obj.type != 'EMPTY' or not obj.hide_render:
            raise ValueError(obj.name + ': invalid identity anchor object')
    for obj in bpy.data.objects:
        if obj.type not in {'ARMATURE', 'MESH', 'EMPTY', 'CURVE'}:
            continue
        if obj not in all_objects:
            raise ValueError(obj.name + ': scene object escaped the three-layer contract')

    if record['kind'] == 'human':
        rig = bpy.data.objects.get(record['rig_object'])
        if rig is None or rig.type != 'ARMATURE':
            raise ValueError('Human rig is missing')
        pose_targets = ['upper_arm_fk.L', 'thigh_fk.L']
        if record['body_object'] not in bpy.data.objects:
            raise ValueError('Human body is missing')
        body = bpy.data.objects[record['body_object']]
        modifiers = [modifier for modifier in body.modifiers if modifier.type == 'ARMATURE']
        if not any(modifier.object == rig for modifier in modifiers):
            raise ValueError('Human body is not skinned to the L1 rig')
    else:
        rig = bpy.data.objects.get(record['rig_object'])
        if rig is None or rig.type != 'ARMATURE':
            raise ValueError('Dragon rig is missing')
        pose_targets = (
            ['upper_arm.L', 'thigh.L']
            if record.get('wingless')
            else ['wing_large.01.L', 'upper_arm.L']
        )

    for name in pose_targets:
        if name not in rig.pose.bones:
            raise ValueError('Missing pose test bone: ' + name)
    before = {name: rig.pose.bones[name].matrix.copy() for name in pose_targets}
    for name in pose_targets:
        pose_bone = rig.pose.bones[name]
        pose_bone.rotation_mode = 'XYZ'
        pose_bone.rotation_euler.z += math.radians(8)
    rig.update_tag()
    bpy.context.scene.frame_set(bpy.context.scene.frame_current + 1)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    evaluated = rig.evaluated_get(depsgraph)
    distances = {
        name: matrix_distance(before[name], evaluated.pose.bones[name].matrix)
        for name in pose_targets
    }
    if any(distance < 1e-6 for distance in distances.values()):
        raise ValueError('Pose test did not move every target control')
    for name in pose_targets:
        rig.pose.bones[name].rotation_euler.z -= math.radians(8)

    result = {
        'body_type_id': record['body_type_id'],
        'kind': record['kind'],
        'blend_path': record['blend_path'],
        'blender_version': bpy.app.version_string,
        'layer_counts': {name: len(layer_objects[name]) for name in LAYER_NAMES},
        'body_meshes': [obj.name for obj in layer_objects['L2_BODY']],
        'identity_anchors': [obj.name for obj in layer_objects['L3_IDENTITY']],
        'rig_bones': len(rig.data.bones),
        'pose_test_bones': pose_targets,
        'pose_matrix_distances': distances,
        'layers_are_disjoint': True,
        'scene_objects_are_layer_scoped': True,
        'verified': True,
    }
    Path(config['output']).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
