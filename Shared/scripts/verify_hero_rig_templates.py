"""Fresh-process Blender verification for every shared detailed Hero rig."""
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pose_matrix_snapshot(armature, bone_names):
    return {
        name: [list(row) for row in armature.pose.bones[name].matrix]
        for name in bone_names if name in armature.pose.bones
    }


def evaluated_armature(armature):
    armature.update_tag()
    bpy.context.scene.frame_set(bpy.context.scene.frame_current + 1)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    return armature.evaluated_get(depsgraph)


def verify_template(root, template_record):
    template = Path(root) / template_record['template_path']
    spec_path = Path(root) / template_record['spec_path']
    spec = json.loads(spec_path.read_text(encoding='utf-8'))
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE']
    if len(armatures) != 1:
        raise ValueError(template_record['body_type_id'] + ': expected exactly one armature')
    armature = armatures[0]
    actual_bones = [bone.name for bone in armature.data.bones]
    missing = sorted(set(spec['required_bones']) - set(actual_bones))
    extra = sorted(set(actual_bones) - set(spec['required_bones']))
    if missing or extra:
        raise ValueError(
            template_record['body_type_id'] +
            f': bone set mismatch missing={missing} extra={extra}'
        )
    if len(actual_bones) != spec['bone_count']:
        raise ValueError(template_record['body_type_id'] + ': bone count mismatch')
    if armature.data.pose_position != 'POSE':
        raise ValueError(template_record['body_type_id'] + ': armature is not in Pose position')
    if not armature.show_in_front:
        raise ValueError(template_record['body_type_id'] + ': armature is not shown in front')
    missing_proxy = [name for name in spec['proxy_objects'] if bpy.data.objects.get(name) is None]
    if missing_proxy:
        raise ValueError(template_record['body_type_id'] + ': missing proxies ' + str(missing_proxy))
    if 'RIG_README' not in bpy.data.texts:
        raise ValueError(template_record['body_type_id'] + ': missing RIG_README')

    for constraint_spec in spec['ik_constraints']:
        pose_bone = armature.pose.bones.get(constraint_spec['bone'])
        if pose_bone is None:
            raise ValueError('Missing IK host bone: ' + constraint_spec['bone'])
        constraint = pose_bone.constraints.get(constraint_spec['constraint'])
        if constraint is None:
            raise ValueError('Missing IK constraint: ' + constraint_spec['constraint'])
        if abs(constraint.influence) > 1e-6:
            raise ValueError('IK must be disabled by default')
    ik_driver_behavior = None
    if spec['ik_constraints']:
        armature['use_limb_ik'] = True
        evaluated = evaluated_armature(armature)
        enabled_values = [
            evaluated.pose.bones[item['bone']].constraints[item['constraint']].influence
            for item in spec['ik_constraints']
        ]
        if any(abs(value - 1.0) > 1e-4 for value in enabled_values):
            raise ValueError(template_record['body_type_id'] + ': use_limb_ik driver did not enable IK')
        armature['use_limb_ik'] = False
        evaluated = evaluated_armature(armature)
        disabled_values = [
            evaluated.pose.bones[item['bone']].constraints[item['constraint']].influence
            for item in spec['ik_constraints']
        ]
        if any(abs(value) > 1e-4 for value in disabled_values):
            raise ValueError(template_record['body_type_id'] + ': use_limb_ik driver did not disable IK')
        ik_driver_behavior = {'enabled': enabled_values, 'disabled': disabled_values}

    pose_bones = sorted(spec['test_pose'])
    before = pose_matrix_snapshot(evaluated_armature(armature), pose_bones)
    for bone_name, rotation in spec['test_pose'].items():
        pose_bone = armature.pose.bones.get(bone_name)
        if pose_bone is None:
            raise ValueError('Test pose references missing bone: ' + bone_name)
        pose_bone.rotation_mode = 'XYZ'
        pose_bone.rotation_euler = tuple(math.radians(value) for value in rotation)
    after = pose_matrix_snapshot(evaluated_armature(armature), pose_bones)
    changed = [
        name for name in pose_bones
        if max(abs(a - b) for row_a, row_b in zip(before[name], after[name])
               for a, b in zip(row_a, row_b)) > 1e-6
    ]
    if set(changed) != set(pose_bones):
        raise ValueError(
            template_record['body_type_id'] +
            ': test pose did not move every target bone: ' + str(sorted(set(pose_bones) - set(changed)))
        )
    for pose_bone in armature.pose.bones:
        pose_bone.rotation_euler = (0, 0, 0)
        pose_bone.location = (0, 0, 0)
    evaluated_armature(armature)

    joint_control_pair = None
    for parent_name, child_name in (
        ('joint.elbow.L', 'forearm.L'),
        ('joint.wing_elbow.L', 'wing_upper.L'),
        ('joint.elbow.fore.L', 'lower.fore.L'),
    ):
        parent_bone = armature.data.bones.get(parent_name)
        child_bone = armature.data.bones.get(child_name)
        if parent_bone and child_bone and child_bone.parent == parent_bone:
            joint_control_pair = (parent_name, child_name)
            break
    if joint_control_pair is None:
        raise ValueError(template_record['body_type_id'] + ': no verified joint-control chain')
    joint_parent, joint_child = joint_control_pair
    before_joint = pose_matrix_snapshot(evaluated_armature(armature), [joint_child])[joint_child]
    armature.pose.bones[joint_parent].rotation_mode = 'XYZ'
    armature.pose.bones[joint_parent].rotation_euler = (0, 0, math.radians(9))
    after_joint = pose_matrix_snapshot(evaluated_armature(armature), [joint_child])[joint_child]
    joint_changed = max(
        abs(a - b)
        for row_a, row_b in zip(before_joint, after_joint)
        for a, b in zip(row_a, row_b)
    ) > 1e-6
    if not joint_changed:
        raise ValueError(template_record['body_type_id'] + ': joint control did not move child chain')
    armature.pose.bones[joint_parent].rotation_euler = (0, 0, 0)
    evaluated_armature(armature)

    spine_bones = [
        pose_bone for pose_bone in armature.pose.bones
        if pose_bone.name.startswith('spine.') or pose_bone.name == 'chest'
    ]
    if not spine_bones or any(pose_bone.rotation_mode != 'XYZ' for pose_bone in spine_bones):
        raise ValueError(template_record['body_type_id'] + ': spine controls are not XYZ poseable')

    optional_visibility = {
        collection.name: collection.is_visible
        for collection in armature.data.collections
        if collection.name.startswith('OPTIONAL_') or collection.name in {'CONTROL_IK', 'DISABLED_ANATOMY'}
    }
    return {
        'body_type_id': template_record['body_type_id'],
        'label': template_record['label'],
        'template_path': template_record['template_path'],
        'template_sha256': sha256(template),
        'spec_sha256': sha256(spec_path),
        'blender_version': bpy.app.version_string,
        'bone_count': len(actual_bones),
        'deform_bone_count': sum(1 for bone in armature.data.bones if bone.use_deform),
        'control_bone_count': sum(1 for bone in armature.data.bones if not bone.use_deform),
        'proxy_objects': spec['proxy_objects'],
        'optional_visibility_default': optional_visibility,
        'ik_constraints_verified': len(spec['ik_constraints']),
        'ik_driver_behavior': ik_driver_behavior,
        'test_pose_bones': pose_bones,
        'test_pose_changed_all': True,
        'joint_control_pair': list(joint_control_pair),
        'joint_control_moves_child': True,
        'spine_xyz_bones': [pose_bone.name for pose_bone in spine_bones],
        'verified': True,
    }


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    output = Path(config['output'])
    result = verify_template(config['root'], config['template'])
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
