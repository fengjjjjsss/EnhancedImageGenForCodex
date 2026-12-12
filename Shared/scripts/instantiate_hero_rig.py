"""Blender-only Hero rig instantiation with subject traits and optional pose."""
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pose_retarget as retarget


FEATURE_CHANNELS = {
    'tail': {'collection': 'OPTIONAL_TAIL', 'proxy': 'PROXY_tail'},
    'ears': {'collection': 'OPTIONAL_EARS', 'proxy': 'PROXY_ear'},
    'horns': {'collection': 'OPTIONAL_HORNS', 'proxy': 'PROXY_horn'},
    'head_fin': {'collection': 'OPTIONAL_HEAD_FIN', 'proxy': 'PROXY_head_fin'},
    'halo': {'collection': 'OPTIONAL_HALO', 'proxy': None},
}

# Limits on the change from rest. The rest neck can already be curved.
DRAGON_CHAIN_LIMITS = {
    'spine': ('chest', 15.0, 45.0),
    'neck': ('head', 18.0, 55.0),
}

def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_pose(pose):
    if pose is None:
        return None
    if not isinstance(pose, dict) or pose.get('schema_version') != 1:
        raise ValueError('Pose JSON requires schema_version 1')
    if set(pose) - {
        'schema_version', 'bones', 'locations', 'use_limb_ik', 'note',
        'chain_validation',
    }:
        raise ValueError('Unknown pose fields')
    if 'use_limb_ik' in pose and type(pose['use_limb_ik']) is not bool:
        raise ValueError('use_limb_ik must be boolean')
    for field in ('bones', 'locations'):
        values = pose.get(field, {})
        if not isinstance(values, dict):
            raise ValueError(field + ' must be a mapping')
        for name, value in values.items():
            if not isinstance(name, str) or not name:
                raise ValueError(field + ' bone names must be non-empty')
            if not isinstance(value, list) or len(value) != 3:
                raise ValueError(f'{field}.{name} requires three finite numbers')
            if any(type(number) not in (int, float) or not math.isfinite(number) for number in value):
                raise ValueError(f'{field}.{name} requires three finite numbers')
    chain_validation = pose.get('chain_validation', {})
    if not isinstance(chain_validation, dict):
        raise ValueError('chain_validation must be a mapping')
    for chain_name, spec in chain_validation.items():
        if not isinstance(chain_name, str) or not chain_name:
            raise ValueError('chain_validation names must be non-empty')
        if not isinstance(spec, dict):
            raise ValueError(f'chain_validation.{chain_name} must be a mapping')
        unknown = set(spec) - {
            'prefix', 'end',
            'max_joint_angle_deg', 'max_total_turn_deg',
            'max_joint_delta_deg', 'max_total_turn_delta_deg',
        }
        if unknown:
            raise ValueError(f'Unknown chain_validation.{chain_name} fields')
        if not isinstance(spec.get('prefix'), str) or not spec['prefix']:
            raise ValueError(f'chain_validation.{chain_name}.prefix is required')
        if not isinstance(spec.get('end'), str) or not spec['end']:
            raise ValueError(f'chain_validation.{chain_name}.end is required')
        for limit in (
            'max_joint_angle_deg', 'max_total_turn_deg',
            'max_joint_delta_deg', 'max_total_turn_delta_deg',
        ):
            if limit not in spec:
                continue
            value = spec[limit]
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(
                    f'chain_validation.{chain_name}.{limit} must be positive'
                )
    return pose


def audit_pose_chains(armature, pose, applied_bones):
    records = {}
    validations = dict(pose.get('chain_validation', {}))
    if armature.get('species_id'):
        for name, (end, joint_limit, total_limit) in DRAGON_CHAIN_LIMITS.items():
            prefix = name + '.'
            affected = {bone.name for bone in armature.data.bones if bone.name.startswith(prefix)} | {end}
            if affected.intersection(pose.get('locations', {})):
                raise ValueError(f'{name} chain uses rotations only; move the root to translate the dragon')
            if not any(any(applied_bones.get(bone, ())) for bone in affected):
                continue
            spec = validations.get(name, {})
            if spec and (spec['prefix'] != prefix or spec['end'] != end):
                raise ValueError(f'Invalid canonical {name} chain')
            validations[name] = {
                **spec,
                'prefix': prefix,
                'end': end,
                'max_joint_delta_deg': min(joint_limit, spec.get('max_joint_delta_deg', joint_limit)),
                'max_total_turn_delta_deg': min(total_limit, spec.get('max_total_turn_delta_deg', total_limit)),
            }
            # A twist about the bone axis need not move its head or tail.
            for bone in sorted(affected.intersection(applied_bones)):
                rotation = armature.pose.bones[bone].rotation_euler.to_quaternion()
                rotation_deg = math.degrees(min(rotation.angle, math.tau - rotation.angle))
                if rotation_deg > joint_limit:
                    raise ValueError(f'{bone} local rotation {rotation_deg:.1f}° exceeds {joint_limit}°')
    for chain_name, spec in validations.items():
        prefix = spec['prefix']
        chain = [
            bone.name for bone in armature.data.bones
            if bone.name.startswith(prefix)
        ]
        chain.sort(key=lambda name: int(name.rsplit('.', 1)[-1]))
        chain.append(spec['end'])
        missing = [name for name in chain if name not in applied_bones]
        if missing:
            raise ValueError(
                f'chain_validation.{chain_name} requires explicit pose on '
                + ', '.join(missing)
            )
        if any(name not in armature.pose.bones for name in chain):
            raise ValueError(f'chain_validation.{chain_name} references missing bones')

        vectors = []
        rest_vectors = []
        path_length = 0.0
        first_head = None
        last_tail = None
        for name in chain:
            pose_bone = armature.pose.bones[name]
            vector = pose_bone.tail - pose_bone.head
            if vector.length < 1e-8:
                raise ValueError(f'chain_validation.{chain_name}.{name} has zero length')
            vectors.append(vector.normalized())
            data_bone = armature.data.bones[name]
            rest_vector = data_bone.tail_local - data_bone.head_local
            if rest_vector.length < 1e-8:
                raise ValueError(f'chain_validation.{chain_name}.{name} has zero rest length')
            rest_vectors.append(rest_vector.normalized())
            path_length += vector.length
            first_head = pose_bone.head.copy() if first_head is None else first_head
            last_tail = pose_bone.tail.copy()
        joint_angles = []
        for before, after in zip(vectors, vectors[1:]):
            dot = max(-1.0, min(1.0, before.dot(after)))
            joint_angles.append(math.degrees(math.acos(dot)))
        max_joint_angle = max(joint_angles, default=0.0)
        total_turn = sum(joint_angles)
        rest_joint_angles = []
        for before, after in zip(rest_vectors, rest_vectors[1:]):
            dot = max(-1.0, min(1.0, before.dot(after)))
            rest_joint_angles.append(math.degrees(math.acos(dot)))
        joint_delta_angles = [
            abs(posed - rest)
            for posed, rest in zip(joint_angles, rest_joint_angles)
        ]
        max_joint_delta = max(joint_delta_angles, default=0.0)
        total_turn_delta = abs(total_turn - sum(rest_joint_angles))
        max_joint_limit = spec.get('max_joint_angle_deg')
        total_turn_limit = spec.get('max_total_turn_deg')
        max_joint_delta_limit = spec.get('max_joint_delta_deg')
        total_turn_delta_limit = spec.get('max_total_turn_delta_deg')
        if max_joint_limit is not None and max_joint_angle > max_joint_limit + 1e-6:
            raise ValueError(
                f'chain_validation.{chain_name} max joint angle '
                f'{max_joint_angle:.3f} exceeds {max_joint_limit:.3f}'
            )
        if total_turn_limit is not None and total_turn > total_turn_limit + 1e-6:
            raise ValueError(
                f'chain_validation.{chain_name} total turn '
                f'{total_turn:.3f} exceeds {total_turn_limit:.3f}'
            )
        if (
            max_joint_delta_limit is not None
            and max_joint_delta > max_joint_delta_limit + 1e-6
        ):
            raise ValueError(
                f'chain_validation.{chain_name} max joint delta '
                f'{max_joint_delta:.3f} exceeds {max_joint_delta_limit:.3f}'
            )
        if (
            total_turn_delta_limit is not None
            and total_turn_delta > total_turn_delta_limit + 1e-6
        ):
            raise ValueError(
                f'chain_validation.{chain_name} total turn delta '
                f'{total_turn_delta:.3f} exceeds {total_turn_delta_limit:.3f}'
            )
        chord = (last_tail - first_head).length
        records[chain_name] = {
            'chain': chain,
            'path_length': path_length,
            'chord_length': chord,
            'straightness': chord / max(path_length, 1e-8),
            'joint_angles_deg': joint_angles,
            'rest_joint_angles_deg': rest_joint_angles,
            'joint_delta_angles_deg': joint_delta_angles,
            'max_joint_angle_deg': max_joint_angle,
            'total_turn_deg': total_turn,
            'max_joint_delta_deg': max_joint_delta,
            'total_turn_delta_deg': total_turn_delta,
            'max_joint_angle_limit_deg': max_joint_limit,
            'max_total_turn_limit_deg': total_turn_limit,
            'max_joint_delta_limit_deg': max_joint_delta_limit,
            'max_total_turn_delta_limit_deg': total_turn_delta_limit,
        }
    return records


def move_bones_to_disabled(armature, bone_names):
    disabled = armature.data.collections.get('DISABLED_ANATOMY')
    if disabled is None:
        disabled = armature.data.collections.new('DISABLED_ANATOMY')
    disabled.is_visible = False
    for bone_name in bone_names:
        data_bone = armature.data.bones.get(bone_name)
        if data_bone is None:
            raise ValueError('Missing bone to disable: ' + bone_name)
        for collection in armature.data.collections:
            if collection != disabled and bone_name in collection.bones:
                collection.unassign(data_bone)
        disabled.assign(data_bone)
        data_bone.use_deform = False
        data_bone.hide = True
        pose_bone = armature.pose.bones.get(bone_name)
        if pose_bone:
            for constraint in list(pose_bone.constraints):
                pose_bone.constraints.remove(constraint)


def apply_subject_channels(armature, subject):
    enabled = set(subject.get('optional_features', []))
    body_id = subject['body_type_id']
    for feature, channel in FEATURE_CHANNELS.items():
        collection = armature.data.collections.get(channel['collection'])
        if collection:
            collection.is_visible = feature in enabled
        proxy_name = channel['proxy']
        if proxy_name and proxy_name in bpy.data.objects:
            obj = bpy.data.objects[proxy_name]
            visible = feature in enabled
            obj.hide_viewport = not visible
            obj.hide_render = not visible
    if 'right_arm' in set(subject.get('disabled_limbs', [])):
        right_arm_bones = [
            'clavicle.R', 'upper_arm.R', 'upper_arm.twist.R', 'forearm.R',
            'forearm.twist.R', 'hand.R', 'palm.R', 'IK_hand.R', 'POLE_hand.R',
            'joint.shoulder.R', 'joint.elbow.R', 'joint.wrist.R',
        ]
        right_arm_bones += [bone.name for bone in armature.data.bones if bone.name.endswith('.R') and (
            bone.name.startswith('finger.') or bone.name.startswith('thumb.')
        )]
        move_bones_to_disabled(armature, sorted(set(right_arm_bones)))
        proxy = bpy.data.objects.get('PROXY_arm.R')
        if proxy:
            proxy.hide_viewport = True
            proxy.hide_render = True
    armature['subject_id'] = subject['subject_id']
    armature['subject_name'] = subject.get('subject_name', subject['subject_id'])
    armature['body_type_id'] = body_id
    armature['optional_features_enabled'] = ','.join(sorted(enabled))
    armature['disabled_limbs'] = ','.join(subject.get('disabled_limbs', []))
    armature['instance_status'] = 'candidate_unapproved'


def apply_pose(armature, pose):
    pose, channels = retarget.compile_intent(pose, armature.data.bones)
    pose = validate_pose(pose)
    if pose is None:
        return {'bones': {}, 'locations': {}, 'use_limb_ik': bool(armature.get('use_limb_ik', False))}
    for bone in armature.pose.bones:
        for constraint in bone.constraints:
            if constraint.type == 'IK':
                constraint.use_stretch = False
    if 'use_limb_ik' in pose:
        armature['use_limb_ik'] = bool(pose['use_limb_ik'])
        bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    applied_bones = {}
    for bone_name, rotation in pose.get('bones', {}).items():
        pose_bone = armature.pose.bones.get(bone_name)
        if pose_bone is None:
            raise ValueError('Pose references missing bone: ' + bone_name)
        if not retarget.active(armature.data.bones[bone_name]):
            raise ValueError('Pose references disabled bone: ' + bone_name)
        pose_bone.rotation_mode = 'XYZ'
        pose_bone.rotation_euler = tuple(math.radians(value) for value in rotation)
        applied_bones[bone_name] = list(rotation)
    applied_locations = {}
    for bone_name, location in pose.get('locations', {}).items():
        pose_bone = armature.pose.bones.get(bone_name)
        if pose_bone is None:
            raise ValueError('Pose references missing bone: ' + bone_name)
        retarget.resolve(bone_name, armature.data.bones)
        if bone_name != 'root' and not bone_name.startswith(('IK_', 'POLE_')):
            if any(location):
                raise ValueError('Only root and IK controls may translate: ' + bone_name)
            continue
        pose_bone.location = tuple(location)
        applied_locations[bone_name] = list(location)
    bpy.context.view_layer.update()
    requested = applied_bones.copy()
    residuals = retarget.solve(armature, channels, applied_bones)
    if residuals['balance']:
        applied_locations['root'] = list(armature.pose.bones['root'].location)
    from mathutils import Euler
    residuals['rotation_deg'] = {
        name: math.degrees(Euler(tuple(map(math.radians, angles)), 'XYZ').to_quaternion()
                           .rotation_difference(armature.pose.bones[name].matrix_basis.to_quaternion()).angle)
        for name, angles in requested.items()
    }
    for name, angle in residuals['rotation_deg'].items():
        residuals['rotation_deg'][name] = min(angle, abs(360 - angle))
    if armature.get('use_limb_ik'):
        for b in armature.pose.bones:
            for c in b.constraints:
                if c.type == 'IK' and c.influence:
                    residuals['endpoint_m'][b.name] = (b.tail - armature.pose.bones[c.subtarget].head).length
    chain_validation = audit_pose_chains(armature, pose, applied_bones)
    return {
        'residuals': residuals,
        'bones': applied_bones,
        'locations': applied_locations,
        'use_limb_ik': bool(armature.get('use_limb_ik', False)),
        'chain_validation': chain_validation,
    }


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    input_template = Path(config['input_template'])
    output = Path(config['output'])
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() and not config.get('force'):
        raise FileExistsError('Refusing to overwrite existing instance: ' + str(output))
    bpy.context.preferences.filepaths.use_scripts_auto_execute = True
    # Only project-authored `.blend` templates are opened here. Trusted drivers
    # provide the optional IK toggle; FK remains usable even when drivers are off.
    bpy.ops.wm.open_mainfile(filepath=str(input_template), load_ui=False, use_scripts=True)
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE']
    if len(armatures) != 1:
        raise ValueError('Shared template must contain exactly one armature')
    armature = armatures[0]
    subject = config['subject']
    if armature.get('body_type_id') != subject['body_type_id']:
        raise ValueError('Template/body type mismatch')
    if sha256(input_template) != subject['built']['template_sha256']:
        raise ValueError('Template hash mismatch')
    apply_subject_channels(armature, subject)
    original = retarget.topology(armature)
    applied_pose = apply_pose(armature, config.get('pose'))
    save_instance(armature, subject, input_template, output, config.get('pose'), original, applied_pose)


def save_instance(armature, subject, input_template, output, source, original, applied_pose):
    audit = retarget.audit_instance(armature, subject, source, original, applied_pose)
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    sidecar = output.with_suffix('.instance.json')
    sidecar.write_text(json.dumps({
        'schema_version': 1,
        'subject_id': subject['subject_id'],
        'subject_name': subject.get('subject_name', subject['subject_id']),
        'body_type_id': subject['body_type_id'],
        'source_template': str(input_template),
        'source_template_sha256': sha256(input_template),
        'output_sha256': sha256(output),
        'blender_version': bpy.app.version_string,
        'optional_features': subject.get('optional_features', []),
        'disabled_limbs': subject.get('disabled_limbs', []),
        'applied_pose': applied_pose,
        'retarget_audit': audit,
        'status': 'candidate_unapproved',
        'limitations': [
            'No production skin weights, contact solve, balance, physics or gaze solve',
            'Identity, clothing, weapon and species anatomy remain visual constraints',
        ],
    }, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
