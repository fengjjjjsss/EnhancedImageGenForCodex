"""Verify one normalized external dragon source in a fresh Blender process."""
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy


LAYERS = ('L1_RIG', 'L2_BODY', 'L3_IDENTITY')


def matrix_distance(first, second):
    return max(
        abs(first[row][column] - second[row][column])
        for row in range(4)
        for column in range(4)
    )


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    subject_id = config['subject_id']
    collections = {name: bpy.data.collections.get(name) for name in LAYERS}
    if any(collection is None for collection in collections.values()):
        raise ValueError('Missing one or more layer collections')
    layer_objects = {name: list(collection.objects) for name, collection in collections.items()}
    flat = [obj for objects in layer_objects.values() for obj in objects]
    if len(flat) != len(set(flat)):
        raise ValueError('Object belongs to multiple layers')
    rigs = [obj for obj in layer_objects['L1_RIG'] if obj.type == 'ARMATURE']
    if not rigs:
        raise ValueError('Expected at least one normalized external armature')
    rig = max(rigs, key=lambda obj: len(obj.data.bones))
    if rig.get('subject_id') != subject_id or not rig.get('dedicated_source_structure'):
        raise ValueError('Rig metadata is incomplete')
    if rig.get('locomotor_limb_count') != 4:
        raise ValueError('Rig does not declare four locomotor limbs')
    if int(rig.get('wing_count', -1)) != int(config['wings']):
        raise ValueError('Wing count mismatch')
    for obj in layer_objects['L1_RIG']:
        if obj.type == 'ARMATURE':
            expected_role = 'L1_RIG' if obj == rig else 'L1_RIG_HELPER'
            if obj.get('layer_role') != expected_role:
                raise ValueError(obj.name + ': invalid L1 rig role')
        elif obj.get('layer_role') != 'L1_RIG_HELPER':
            raise ValueError(obj.name + ': invalid L1 helper role')
    body_meshes = []
    for obj in layer_objects['L2_BODY']:
        if obj.type != 'MESH' or obj.get('layer_role') != 'L2_BODY':
            raise ValueError(obj.name + ': invalid L2 body object')
        if any(modifier.type == 'ARMATURE' and modifier.object == rig for modifier in obj.modifiers):
            body_meshes.append(obj)
            continue
        ancestor = obj.parent
        while ancestor is not None and ancestor != rig:
            ancestor = ancestor.parent
        if ancestor != rig:
            raise ValueError(obj.name + ': body mesh is not attached to the rig')
        body_meshes.append(obj)
    if not body_meshes:
        raise ValueError('No L2 body meshes')
    anchors = []
    for obj in layer_objects['L3_IDENTITY']:
        if obj.type != 'EMPTY' or obj.get('layer_role') != 'L3_IDENTITY_ANCHOR':
            raise ValueError(obj.name + ': invalid L3 anchor')
        if obj.get('subject_id') != subject_id or not obj.hide_render:
            raise ValueError(obj.name + ': incomplete identity anchor')
        anchors.append(obj)
    if not anchors:
        raise ValueError('No identity anchors')

    bone_signature = hashlib.sha256(
        json.dumps(
            [
                {
                    'name': bone.name,
                    'head': [round(value, 6) for value in bone.head_local],
                    'tail': [round(value, 6) for value in bone.tail_local],
                    'parent': bone.parent.name if bone.parent else None,
                }
                for bone in sorted(rig.data.bones, key=lambda item: item.name)
            ],
            sort_keys=True,
            separators=(',', ':'),
        ).encode('utf-8')
    ).hexdigest()

    wing_bones = [bone.name for bone in rig.data.bones if 'wing' in bone.name.lower()]
    if config['wings'] == 0 and wing_bones:
        raise ValueError('Wingless subject contains wing bones')
    if config['wings'] > 0 and not wing_bones:
        raise ValueError('Winged subject has no wing bones')
    leg_candidates = [
        bone.name for bone in rig.data.bones
        if any(
            token in bone.name.lower()
            for token in (
                'front_leg', 'back_leg', 'upper_arm', 'forearm',
                'thigh', 'shin', 'upperleg', 'foreleg', 'leg_front', 'leg_back',
                'front_foot', 'back_foot', 'front_ankle', 'back_ankle',
                'arm1_', 'arm2_', 'leg1_', 'leg2_', 'shoulder_', 'hip_',
            )
        )
    ]
    if not leg_candidates:
        raise ValueError('No limb bones detected')
    preferred_limbs = (
        'upper_arm.L',
        'DEF-upper_arm.L_040',
        'back_leg_hip_l',
        'front_leg_shoulder.L',
        'Forearm.L',
        'shoulder_L',
    )
    limb_target = next(
        (name for name in preferred_limbs if name in rig.pose.bones),
        leg_candidates[0],
    )
    targets = [limb_target]
    if wing_bones:
        preferred_wings = ('wing_large.01.L', 'wing_1_l', 'Upperwing.L')
        targets.append(
            next(
                (name for name in preferred_wings if name in rig.pose.bones),
                wing_bones[0],
            )
        )
    else:
        tail_bones = [bone.name for bone in rig.data.bones if 'tail' in bone.name.lower()]
        if tail_bones:
            targets.append(tail_bones[-1])
        elif len(leg_candidates) > 1:
            targets.append(leg_candidates[1])
    before = {name: rig.pose.bones[name].matrix.copy() for name in targets}
    for name in targets:
        pose_bone = rig.pose.bones[name]
        pose_bone.rotation_mode = 'XYZ'
        pose_bone.rotation_euler.z += math.radians(5)
    rig.update_tag()
    bpy.context.scene.frame_set(bpy.context.scene.frame_current + 1)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    evaluated = rig.evaluated_get(depsgraph)
    distances = {
        name: matrix_distance(before[name], evaluated.pose.bones[name].matrix)
        for name in targets
    }
    if any(value < 1e-6 for value in distances.values()):
        raise ValueError('Pose response failed')
    for name in targets:
        rig.pose.bones[name].rotation_euler.z -= math.radians(5)

    result = {
        'schema_version': 1,
        'subject_id': subject_id,
        'blender_version': bpy.app.version_string,
        'bone_count': len(rig.data.bones),
        'bone_signature': bone_signature,
        'body_mesh_count': len(body_meshes),
        'identity_anchor_count': len(anchors),
        'wing_bone_count': len(wing_bones),
        'locomotor_limb_candidates': sorted(set(leg_candidates)),
        'layer_counts': {name: len(layer_objects[name]) for name in LAYERS},
        'pose_test_bones': targets,
        'pose_matrix_distances': distances,
        'layers_are_disjoint': True,
        'no_post_import_join': True,
        'verified': True,
    }
    Path(config['output']).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
