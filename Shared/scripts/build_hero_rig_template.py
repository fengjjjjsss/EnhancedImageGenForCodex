"""Blender-only generator for one reusable detailed Hero body-type armature."""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector


def V(value):
    return Vector(tuple(float(v) for v in value))


def add_bone(bones, name, head, tail, parent=None, *, deform=True, collection='CORE_BODY'):
    if any(item['name'] == name for item in bones):
        raise ValueError('Duplicate bone: ' + name)
    head, tail = V(head), V(tail)
    if (tail - head).length < 1e-6:
        raise ValueError('Degenerate bone: ' + name)
    bones.append({
        'name': name,
        'head': list(head),
        'tail': list(tail),
        'parent': parent,
        'deform': deform,
        'collection': collection,
    })


def add_capsule(primitives, bone, head, tail, radius0, radius1, group):
    primitives.append({
        'type': 'capsule',
        'bone': bone,
        'head': list(V(head)),
        'tail': list(V(tail)),
        'radius0': float(radius0),
        'radius1': float(radius1),
        'group': group,
    })


def add_ellipsoid(primitives, bone, center, radii, group):
    primitives.append({
        'type': 'ellipsoid',
        'bone': bone,
        'center': list(V(center)),
        'radii': [float(v) for v in radii],
        'group': group,
    })


def add_segment(bones, primitives, name, head, tail, parent, *, deform=True,
                collection='CORE_BODY', group='body', radius0=0.03, radius1=0.025):
    add_bone(bones, name, head, tail, parent, deform=deform, collection=collection)
    if primitives is not None and group:
        add_capsule(primitives, name, head, tail, radius0, radius1, group)


def add_joint_marker(bones, name, head, toward, parent, *, length=0.035):
    start = V(head)
    direction = V(toward) - start
    if direction.length < 1e-6:
        raise ValueError('Degenerate joint marker direction: ' + name)
    tail = start + direction.normalized() * min(length, direction.length * 0.45)
    add_bone(
        bones, name, start, tail, parent,
        deform=False, collection='CONTROL_JOINTS',
    )


def add_finger_chain(bones, primitives, parent, prefix, base, direction, lengths, radii, group,
                     side_label=None):
    current = V(base)
    parent_name = parent
    for index, (length, radius) in enumerate(zip(lengths, radii), 1):
        tail = current + V(direction).normalized() * length
        name = f'{prefix}.{index:02d}' + (f'.{side_label}' if side_label else '')
        add_segment(
            bones, primitives, name, current, tail, parent_name,
            group=group, radius0=radius, radius1=radius * 0.88,
        )
        parent_name = name
        current = tail


def add_toe_chain(bones, primitives, parent, prefix, base, direction, lengths, radius, group,
                  side_label=None):
    add_finger_chain(
        bones, primitives, parent, prefix, base, direction, lengths,
        [radius, radius * 0.84], group, side_label=side_label,
    )


def build_humanoid(params):
    bones, primitives = [], []
    required_features = {
        'hands', 'five_digits_per_hand', 'feet', 'five_toes_per_foot',
        'palm_and_finger_chains', 'jaw', 'eyes', 'facial_controls',
        'limb_ik_targets', 'optional_tail', 'optional_ears',
        'optional_horns', 'optional_head_fins', 'optional_halo',
        'pelvis_and_joint_controls', 'three_axis_spine',
        'spherical_head_proxy',
    }
    h = float(params['height'])
    pelvis_z = float(params['pelvis_z'])
    shoulder_width = float(params['shoulder_width'])
    hip_width = float(params['hip_width'])
    chest_depth = float(params['chest_depth'])
    head_width = float(params['head_width'])
    head_depth = float(params['head_depth'])
    head_height = float(params['head_height'])
    arm_scale = float(params.get('arm_length_scale', 1.0))
    leg_scale = float(params.get('leg_length_scale', 1.0))
    hand_scale = float(params.get('hand_scale', 1.0))
    foot_scale = float(params.get('foot_scale', 1.0))

    z_spine1 = h * 0.585
    z_spine2 = h * 0.620
    z_spine3 = h * 0.655
    z_spine4 = h * 0.690
    z_chest0 = h * 0.725
    z_chest1 = h * 0.775
    z_neck0 = h * 0.792
    z_neck1 = h * 0.824
    z_head0 = h * 0.860
    z_neck2 = z_head0
    z_head1 = min(h * 0.985, z_head0 + head_height)
    z_shoulder = h * 0.790
    z_elbow = h * 0.625
    z_wrist = h * 0.485
    z_knee = h * 0.285 * leg_scale
    z_ankle = h * 0.065
    shoulder_x = shoulder_width / 2
    hip_x = hip_width / 2

    add_bone(bones, 'root', (0, 0, 0), (0, 0, pelvis_z * 0.72), deform=False, collection='CONTROL_ROOT')
    add_segment(
        bones, primitives, 'pelvis', (0, 0, pelvis_z - 0.045), (0, 0, pelvis_z + 0.045),
        'root', radius0=hip_width * 0.62, radius1=hip_width * 0.58,
    )
    add_segment(
        bones, primitives, 'spine.01', (0, 0, pelvis_z + 0.045), (0, 0, z_spine1),
        'pelvis', radius0=hip_width * 0.54, radius1=hip_width * 0.48,
    )
    add_segment(
        bones, primitives, 'spine.02', (0, 0, z_spine1), (0, 0, z_spine2),
        'spine.01', radius0=hip_width * 0.48, radius1=chest_depth * 0.38,
    )
    add_segment(
        bones, primitives, 'spine.03', (0, 0, z_spine2), (0, 0, z_spine3),
        'spine.02', radius0=chest_depth * 0.38, radius1=chest_depth * 0.44,
    )
    add_segment(
        bones, primitives, 'spine.04', (0, 0, z_spine3), (0, 0, z_spine4),
        'spine.03', radius0=chest_depth * 0.44, radius1=chest_depth * 0.48,
    )
    add_segment(
        bones, primitives, 'chest', (0, 0, z_spine4), (0, 0, z_chest1),
        'spine.04', radius0=chest_depth * 0.46, radius1=chest_depth * 0.50,
    )
    add_segment(
        bones, primitives, 'neck.01', (0, 0, z_chest1), (0, -0.008, z_neck0),
        'chest', radius0=0.043, radius1=0.039,
    )
    add_segment(
        bones, primitives, 'neck.02', (0, -0.008, z_neck0), (0, -0.004, z_neck1),
        'neck.01', radius0=0.038, radius1=0.035,
    )
    add_segment(
        bones, primitives, 'neck.03', (0, -0.004, z_neck1), (0, -0.010, z_neck2),
        'neck.02', radius0=0.034, radius1=0.032,
    )
    add_segment(
        bones, None, 'head', (0, -0.010, z_neck2), (0, -0.018, z_head1),
        'neck.03',
    )
    head_radius = head_height * 0.5
    head_center = V((0, -0.018, z_head0 + head_height * 0.50))
    add_ellipsoid(
        primitives, 'head', tuple(head_center),
        (head_radius, head_radius, head_radius), 'head_sphere',
    )
    add_segment(
        bones, primitives, 'jaw', (0, -head_depth * 0.17, z_head0 + head_height * 0.20),
        (0, -head_depth * 0.52, z_head0 + head_height * 0.11), 'head',
        radius0=0.022, radius1=0.015,
    )
    for side, label in ((1, 'L'), (-1, 'R')):
        eye_head = (
            side * head_radius * 0.43,
            head_center.y - head_radius * 0.78,
            head_center.z + head_radius * 0.18,
        )
        eye_tail = (
            side * head_radius * 0.45,
            head_center.y - head_radius * 0.98,
            head_center.z + head_radius * 0.18,
        )
        add_bone(bones, 'eye.' + label, eye_head, eye_tail, 'head', deform=False, collection='CONTROL_FACE')
        brow_head = (
            side * head_radius * 0.20,
            head_center.y - head_radius * 0.74,
            head_center.z + head_radius * 0.43,
        )
        brow_tail = (
            side * head_radius * 0.50,
            head_center.y - head_radius * 0.82,
            head_center.z + head_radius * 0.47,
        )
        add_bone(bones, 'brow.' + label, brow_head, brow_tail, 'head', deform=False, collection='CONTROL_FACE')
        add_bone(
            bones,
            'eyelid.upper.' + label,
            (eye_head[0], eye_head[1] - 0.002, eye_head[2] + head_height * 0.045),
            (eye_tail[0], eye_tail[1], eye_tail[2] + head_height * 0.030),
            'eye.' + label,
            deform=False,
            collection='CONTROL_FACE',
        )
        add_bone(
            bones,
            'eyelid.lower.' + label,
            (eye_head[0], eye_head[1] - 0.002, eye_head[2] - head_height * 0.045),
            (eye_tail[0], eye_tail[1], eye_tail[2] - head_height * 0.030),
            'eye.' + label,
            deform=False,
            collection='CONTROL_FACE',
        )
        add_bone(
            bones,
            'cheek.' + label,
            (side * head_width * 0.20, -head_depth * 0.38, z_head0 + head_height * 0.34),
            (side * head_width * 0.36, -head_depth * 0.30, z_head0 + head_height * 0.22),
            'head',
            deform=False,
            collection='CONTROL_FACE',
        )
        add_bone(
            bones,
            'mouth.corner.' + label,
            (side * head_width * 0.19, -head_depth * 0.49, z_head0 + head_height * 0.18),
            (side * head_width * 0.25, -head_depth * 0.58, z_head0 + head_height * 0.15),
            'jaw',
            deform=False,
            collection='CONTROL_FACE',
        )
    add_bone(
        bones,
        'nose',
        (0, -head_depth * 0.52, z_head0 + head_height * 0.32),
        (0, -head_depth * 0.64, z_head0 + head_height * 0.30),
        'head',
        deform=False,
        collection='CONTROL_FACE',
    )
    add_bone(
        bones,
        'tongue',
        (0, -head_depth * 0.27, z_head0 + head_height * 0.15),
        (0, -head_depth * 0.52, z_head0 + head_height * 0.10),
        'jaw',
        deform=False,
        collection='CONTROL_FACE',
    )

    for side, label in ((1, 'L'), (-1, 'R')):
        add_joint_marker(
            bones, 'joint.hip.' + label,
            (side * hip_x, 0, pelvis_z),
            (side * hip_width * 0.56, -0.004, z_knee),
            'pelvis',
        )
        shoulder = V((side * shoulder_x, 0, z_shoulder))
        elbow = V((side * (shoulder_x + 0.020), 0.002, z_elbow))
        wrist = V((side * (shoulder_x + 0.042), -0.012, z_wrist))
        hand_end = V((side * (shoulder_x + 0.047), -0.018, z_wrist - h * 0.058 * hand_scale))
        palm_point = wrist.lerp(hand_end, 0.48)
        arm_group = 'arm.' + label
        arm_collection = 'CORE_ARM_' + label
        add_segment(
            bones, primitives, 'clavicle.' + label, (side * 0.035, -0.005, z_chest1 - 0.02),
            shoulder, 'chest', collection=arm_collection, group=arm_group,
            radius0=0.038, radius1=0.045,
        )
        add_joint_marker(
            bones, 'joint.shoulder.' + label, shoulder, elbow, 'clavicle.' + label,
        )
        add_segment(
            bones, primitives, 'upper_arm.' + label, shoulder, elbow,
            'joint.shoulder.' + label,
            collection=arm_collection, group=arm_group, radius0=0.054, radius1=0.043,
        )
        add_segment(
            bones, primitives, 'upper_arm.twist.' + label,
            shoulder.lerp(elbow, 0.28), shoulder.lerp(elbow, 0.82), 'upper_arm.' + label,
            collection=arm_collection, group=arm_group, radius0=0.042, radius1=0.038,
        )
        add_joint_marker(
            bones, 'joint.elbow.' + label, elbow, wrist, 'upper_arm.' + label,
        )
        add_segment(
            bones, primitives, 'forearm.' + label, elbow, wrist,
            'joint.elbow.' + label,
            collection=arm_collection, group=arm_group, radius0=0.042, radius1=0.031,
        )
        add_segment(
            bones, primitives, 'forearm.twist.' + label,
            elbow.lerp(wrist, 0.25), elbow.lerp(wrist, 0.82), 'forearm.' + label,
            collection=arm_collection, group=arm_group, radius0=0.031, radius1=0.028,
        )
        add_joint_marker(
            bones, 'joint.wrist.' + label, wrist, palm_point, 'forearm.' + label,
        )
        add_segment(
            bones, primitives, 'hand.' + label, wrist, palm_point,
            'joint.wrist.' + label,
            collection=arm_collection, group=arm_group, radius0=0.030, radius1=0.024,
        )
        add_bone(
            bones,
            'palm.' + label,
            palm_point,
            hand_end,
            'hand.' + label,
            deform=True,
            collection=arm_collection,
        )
        finger_length = h * 0.027 * hand_scale
        finger_radius = h * 0.0033 * hand_scale
        finger_offsets = [
            (-0.030, -0.010),
            (-0.010, -0.014),
            (0.010, -0.012),
            (0.030, -0.008),
        ]
        finger_names = ['index', 'middle', 'ring', 'little']
        for (x_offset, y_offset), finger_name in zip(finger_offsets, finger_names):
            base = (
                side * (shoulder_x + 0.047 + x_offset * side),
                -0.020 + y_offset,
                z_wrist - h * 0.053 * hand_scale,
            )
            direction = (side * x_offset * 0.35, -0.15 - y_offset, -1)
            add_finger_chain(
                bones, primitives, 'palm.' + label,
                f'finger.{finger_name}', base, direction,
                [finger_length, finger_length * 0.72, finger_length * 0.58],
                [finger_radius, finger_radius * 0.88, finger_radius * 0.72],
                arm_group, side_label=label,
            )
            bones[-3]['collection'] = arm_collection
            bones[-2]['collection'] = arm_collection
            bones[-1]['collection'] = arm_collection
        thumb_base = (
            side * (shoulder_x + 0.026),
            -0.031,
            z_wrist - h * 0.018 * hand_scale,
        )
        add_finger_chain(
            bones, primitives, 'palm.' + label, 'finger.thumb',
            thumb_base, (side * -0.58, -0.34, -1),
            [finger_length * 0.84, finger_length * 0.70, finger_length * 0.55],
            [finger_radius * 1.20, finger_radius, finger_radius * 0.78],
            arm_group, side_label=label,
        )
        bones[-3]['collection'] = arm_collection
        bones[-2]['collection'] = arm_collection
        bones[-1]['collection'] = arm_collection

        hip = V((side * hip_x, 0, pelvis_z))
        knee = V((side * hip_width * 0.56, -0.004, z_knee))
        ankle = V((side * hip_width * 0.57, 0.010, z_ankle))
        ball = (side * hip_width * 0.57, -h * 0.070 * foot_scale, h * 0.028)
        toe_tip = (side * hip_width * 0.57, -h * 0.125 * foot_scale, h * 0.018)
        leg_group = 'leg.' + label
        leg_collection = 'CORE_LEG_' + label
        add_segment(
            bones, primitives, 'thigh.' + label, hip, knee,
            'joint.hip.' + label,
            collection=leg_collection, group=leg_group,
            radius0=hip_width * 0.37, radius1=0.057,
        )
        add_segment(
            bones, primitives, 'thigh.twist.' + label,
            hip.lerp(knee, 0.26), hip.lerp(knee, 0.82), 'thigh.' + label,
            collection=leg_collection, group=leg_group, radius0=0.053, radius1=0.049,
        )
        add_joint_marker(
            bones, 'joint.knee.' + label, knee, ankle, 'thigh.' + label,
        )
        add_segment(
            bones, primitives, 'shin.' + label, knee, ankle,
            'joint.knee.' + label,
            collection=leg_collection, group=leg_group, radius0=0.052, radius1=0.036,
        )
        add_segment(
            bones, primitives, 'shin.twist.' + label,
            knee.lerp(ankle, 0.25), knee.lerp(ankle, 0.82), 'shin.' + label,
            collection=leg_collection, group=leg_group, radius0=0.036, radius1=0.032,
        )
        add_joint_marker(
            bones, 'joint.ankle.' + label, ankle, ball, 'shin.' + label,
        )
        add_segment(
            bones, primitives, 'foot.' + label, ankle, ball,
            'joint.ankle.' + label,
            collection=leg_collection, group=leg_group, radius0=0.035, radius1=0.028,
        )
        add_segment(
            bones, primitives, 'toe.platform.' + label, ball, toe_tip, 'foot.' + label,
            collection=leg_collection, group=leg_group, radius0=0.026, radius1=0.020,
        )
        toe_names = ['big', 'second', 'middle', 'fourth', 'little']
        toe_offsets = [-0.026, -0.013, 0.0, 0.013, 0.026]
        toe_lengths = [0.031, 0.029, 0.027, 0.024, 0.020]
        for toe_name, offset, length in zip(toe_names, toe_offsets, toe_lengths):
            base = (
                side * (hip_width * 0.57 + offset * side),
                -h * 0.073 * foot_scale,
                h * 0.023,
            )
            add_toe_chain(
                bones, primitives, 'foot.' + label, f'toe.{toe_name}', base,
                (side * offset * 0.25, -1, -0.08),
                [h * length * foot_scale, h * length * 0.72 * foot_scale],
                0.0080 * (1.1 if toe_name == 'big' else 0.85), leg_group,
                side_label=label,
            )
            bones[-2]['collection'] = leg_collection
            bones[-1]['collection'] = leg_collection

        hand_ik = (side * (shoulder_x + 0.048), -0.018, z_wrist)
        add_bone(bones, 'IK_hand.' + label, hand_ik, (hand_ik[0], hand_ik[1], hand_ik[2] - 0.045),
                 'root', deform=False, collection='CONTROL_IK')
        add_bone(bones, 'POLE_hand.' + label, (side * (shoulder_x + 0.12), 0.24, z_elbow),
                 (side * (shoulder_x + 0.13), 0.26, z_elbow + 0.025),
                 'root', deform=False, collection='CONTROL_IK')
        foot_ik = (side * hip_width * 0.57, 0.010, z_ankle)
        add_bone(bones, 'IK_foot.' + label, foot_ik, (foot_ik[0], foot_ik[1], foot_ik[2] + 0.045),
                 'root', deform=False, collection='CONTROL_IK')
        add_bone(bones, 'POLE_foot.' + label, (side * hip_width * 0.57, -0.24, z_knee),
                 (side * hip_width * 0.60, -0.26, z_knee + 0.025),
                 'root', deform=False, collection='CONTROL_IK')
        add_capsule(
            primitives, 'pelvis', (0, 0, pelvis_z), (side * hip_x, 0, pelvis_z),
            hip_width * 0.15, hip_width * 0.13, 'body',
        )

    tail_current = V((0, hip_width * 0.48, pelvis_z - 0.02))
    for index in range(1, 11):
        tail_tail = tail_current + V((
            0,
            0.040 + index * 0.0025,
            -0.020 + index * 0.0035,
        ))
        add_segment(
            bones, primitives, f'tail.{index:02d}', tail_current, tail_tail,
            'pelvis' if index == 1 else f'tail.{index - 1:02d}',
            collection='OPTIONAL_TAIL', group='tail',
            radius0=max(0.012, 0.038 - index * 0.004),
            radius1=max(0.009, 0.034 - index * 0.004),
        )
        tail_current = tail_tail
    for side, label in ((1, 'L'), (-1, 'R')):
        ear_points = [
            (side * head_width * 0.34, -0.008, z_head0 + head_height * 0.72),
            (side * head_width * 0.44, 0.000, z_head0 + head_height * 0.86),
            (side * head_width * 0.50, 0.006, z_head0 + head_height * 1.00),
            (side * head_width * 0.43, 0.010, z_head0 + head_height * 1.10),
        ]
        for index in range(3):
            add_segment(
                bones, primitives, f'ear.{index + 1:02d}.{label}',
                ear_points[index], ear_points[index + 1],
                'head' if index == 0 else f'ear.{index:02d}.{label}',
                collection='OPTIONAL_EARS', group='ear',
                radius0=0.018 - index * 0.004,
                radius1=0.014 - index * 0.004,
            )
        horn_points = [
            (side * head_width * 0.28, 0.005, z_head0 + head_height * 0.70),
            (side * head_width * 0.40, 0.030, z_head0 + head_height * 0.85),
            (side * head_width * 0.48, 0.065, z_head0 + head_height * 0.96),
            (side * head_width * 0.38, 0.100, z_head0 + head_height * 1.04),
        ]
        for index in range(3):
            add_segment(
                bones, primitives, f'horn.{index + 1:02d}.{label}',
                horn_points[index], horn_points[index + 1],
                'head' if index == 0 else f'horn.{index:02d}.{label}',
                collection='OPTIONAL_HORNS', group='horn',
                radius0=0.020 - index * 0.005,
                radius1=0.014 - index * 0.004,
            )
        fin_base = (side * head_width * 0.39, 0.015, z_head0 + head_height * 0.62)
        fin_mid = (side * head_width * 0.55, 0.035, z_head0 + head_height * 0.69)
        fin_tip = (side * head_width * 0.72, 0.060, z_head0 + head_height * 0.78)
        fin_tip2 = (side * head_width * 0.58, 0.075, z_head0 + head_height * 0.82)
        for index, (head, tail) in enumerate(
            ((fin_base, fin_mid), (fin_mid, fin_tip), (fin_tip, fin_tip2)),
            1,
        ):
            add_segment(
                bones, primitives, f'head_fin.{index:02d}.{label}',
                head, tail,
                'head' if index == 1 else f'head_fin.{index - 1:02d}.{label}',
                collection='OPTIONAL_HEAD_FIN', group='head_fin',
                radius0=0.014 - index * 0.003,
                radius1=0.011 - index * 0.003,
            )
    add_bone(
        bones, 'halo', (0, 0, z_head1 + 0.045), (0, 0, z_head1 + 0.120),
        'head', deform=False, collection='OPTIONAL_HALO',
    )

    return {
        'bones': bones,
        'primitives': primitives,
        'required_features': sorted(required_features),
        'optional_channels': ['tail', 'ears', 'horns', 'head_fin', 'halo'],
        'anatomy_signature': {
            'head_proxy': 'sphere',
            'head_center': list(head_center),
            'head_radius': head_radius,
            'spine_segments': 5,
            'spine_rotation_mode': 'XYZ',
            'joint_controls': [
                'joint.hip.L', 'joint.hip.R',
                'joint.shoulder.L', 'joint.shoulder.R',
                'joint.elbow.L', 'joint.elbow.R',
                'joint.wrist.L', 'joint.wrist.R',
                'joint.knee.L', 'joint.knee.R',
                'joint.ankle.L', 'joint.ankle.R',
            ],
        },
        'ik_limbs': [
            ('forearm.L', 'IK_hand.L', 'POLE_hand.L', 3),
            ('forearm.R', 'IK_hand.R', 'POLE_hand.R', 3),
            ('shin.L', 'IK_foot.L', 'POLE_foot.L', 3),
            ('shin.R', 'IK_foot.R', 'POLE_foot.R', 3),
        ],
        'test_pose': {
            'spine.02': [4, 0, 0],
            'spine.04': [0, 14, 7],
            'upper_arm.L': [0, 0, -22],
            'forearm.L': [-18, 0, 0],
            'thigh.R': [12, -4, 3],
            'finger.index.01.L': [12, 0, 0],
        },
    }


def add_creature_head(bones, primitives, params, *, head_base, length, chest_width,
                      limb_radius, neck_parent):
    profile = params.get('head_profile', {})
    skull_width = chest_width * float(profile.get('skull_width_factor', 0.20))
    skull_length = length * float(profile.get('skull_length_factor', 0.080))
    skull_height = chest_width * float(profile.get('skull_height_factor', 0.17))
    snout_length = length * float(profile.get('snout_length_factor', 0.11))
    snout_width = chest_width * float(profile.get('snout_width_factor', 0.045))
    snout_height = chest_width * float(profile.get('snout_height_factor', 0.045))
    skull_center = V(head_base) + V((
        0,
        -length * 0.020,
        chest_width * float(profile.get('skull_lift_factor', 0.045)),
    ))
    snout_tip = skull_center + V((
        0,
        -snout_length,
        -length * float(profile.get('snout_drop_factor', 0.010)),
    ))
    add_segment(
        bones, None, 'head', head_base, skull_center, neck_parent,
        radius0=limb_radius * 1.25, radius1=limb_radius * 1.05,
    )
    add_ellipsoid(
        primitives, 'head', tuple(skull_center),
        (skull_width, skull_length, skull_height), 'head',
    )
    add_segment(
        bones, primitives, 'snout', skull_center, snout_tip, 'head',
        group='head', radius0=snout_width, radius1=snout_width * 0.52,
    )
    jaw_base = skull_center + V((0, -length * 0.018, -skull_height * 0.54))
    jaw_mid = skull_center + V((0, -length * 0.082, -skull_height * 0.63))
    jaw_tip = snout_tip + V((0, -length * 0.012, -snout_height * 0.36))
    add_segment(
        bones, primitives, 'jaw', jaw_base, jaw_mid, 'head',
        group='head', radius0=snout_width * 0.82, radius1=snout_width * 0.60,
    )
    add_segment(
        bones, primitives, 'jaw.tip', jaw_mid, jaw_tip, 'jaw',
        group='head', radius0=snout_width * 0.58, radius1=snout_width * 0.24,
    )
    for side, label in ((1, 'L'), (-1, 'R')):
        eye_head = (
            side * skull_width * 0.55,
            skull_center.y - skull_length * 0.30,
            skull_center.z + skull_height * 0.30,
        )
        eye_tail = (
            side * skull_width * 0.62,
            skull_center.y - skull_length * 0.48,
            skull_center.z + skull_height * 0.30,
        )
        add_bone(
            bones, 'eye.' + label, eye_head, eye_tail, 'head',
            deform=False, collection='CONTROL_FACE',
        )
        add_bone(
            bones, 'eyelid.upper.' + label,
            (eye_head[0], eye_head[1], eye_head[2] + skull_height * 0.22),
            (eye_tail[0], eye_tail[1], eye_tail[2] + skull_height * 0.16),
            'eye.' + label, deform=False, collection='CONTROL_FACE',
        )
        brow_head = (
            side * skull_width * 0.34,
            skull_center.y - skull_length * 0.18,
            skull_center.z + skull_height * 0.55,
        )
        brow_tail = (
            side * skull_width * 0.78,
            skull_center.y - skull_length * 0.38,
            skull_center.z + skull_height * 0.48,
        )
        add_bone(
            bones, 'brow.' + label, brow_head, brow_tail, 'head',
            deform=False, collection='CONTROL_FACE',
        )
        add_bone(
            bones, 'cheek.' + label,
            (
                side * skull_width * 0.58,
                skull_center.y - skull_length * 0.08,
                skull_center.z - skull_height * 0.10,
            ),
            (
                side * snout_width * 0.84,
                snout_tip.y + snout_length * 0.42,
                snout_tip.z + snout_height * 0.18,
            ),
            'snout', deform=False, collection='CONTROL_FACE',
        )
        add_bone(
            bones, 'lip.corner.' + label,
            (
                side * snout_width * 0.72,
                snout_tip.y + snout_length * 0.58,
                snout_tip.z + snout_height * 0.10,
            ),
            (
                side * snout_width * 0.92,
                snout_tip.y + snout_length * 0.18,
                snout_tip.z + snout_height * 0.02,
            ),
            'jaw.tip', deform=False, collection='CONTROL_FACE',
        )
    add_bone(
        bones, 'tongue',
        (0, jaw_mid.y + length * 0.020, jaw_mid.z + snout_height * 0.22),
        (0, jaw_tip.y + length * 0.020, jaw_tip.z + snout_height * 0.20),
        'jaw.tip', deform=False, collection='CONTROL_FACE',
    )

    crest_count = int(profile.get('crest_count', 1))
    crest_segments = int(profile.get('crest_segments', 2))
    for side, label in ((1, 'L'), (-1, 'R')):
        for crest_index in range(1, crest_count + 1):
            current = skull_center + V((
                side * skull_width * (0.22 + crest_index * 0.13),
                skull_length * (0.30 + crest_index * 0.08),
                skull_height * (0.66 - crest_index * 0.14),
            ))
            parent = 'head'
            for segment in range(1, crest_segments + 1):
                tail = current + V((
                    side * skull_width * (0.10 + segment * 0.025),
                    skull_length * (0.15 + segment * 0.025),
                    skull_height * (0.16 - segment * 0.028),
                ))
                name = f'crest.{crest_index:02d}.{segment:02d}.{label}'
                add_segment(
                    bones, primitives, name, current, tail, parent,
                    collection='HEAD_CREST', group='head',
                    radius0=max(limb_radius * (0.20 - segment * 0.045), 0.008),
                    radius1=max(limb_radius * (0.14 - segment * 0.038), 0.004),
                )
                current = tail
                parent = name

    horn_count = int(profile.get('horn_count', 0))
    horn_segments = int(profile.get('horn_segments', 2))
    horn_style = str(profile.get('horn_style', 'swept'))
    for side, label in ((1, 'L'), (-1, 'R')):
        for horn_index in range(1, horn_count + 1):
            spread = 0.18 + horn_index * 0.12
            current = skull_center + V((
                side * skull_width * spread,
                skull_length * (0.18 - horn_index * 0.025),
                skull_height * (0.62 + horn_index * 0.035),
            ))
            parent = 'head'
            for segment in range(1, horn_segments + 1):
                if horn_style == 'forward':
                    direction = V((
                        side * skull_width * (0.07 + segment * 0.018),
                        -skull_length * (0.12 + segment * 0.025),
                        skull_height * (0.24 - segment * 0.025),
                    ))
                elif horn_style == 'crown':
                    direction = V((
                        side * skull_width * (0.035 + segment * 0.012),
                        skull_length * (0.035 + segment * 0.010),
                        skull_height * (0.28 - segment * 0.030),
                    ))
                else:
                    direction = V((
                        side * skull_width * (0.10 + segment * 0.022),
                        skull_length * (0.10 + segment * 0.028),
                        skull_height * (0.24 - segment * 0.026),
                    ))
                tail = current + direction
                name = f'horn.{horn_index:02d}.{segment:02d}.{label}'
                add_segment(
                    bones, primitives, name, current, tail, parent,
                    collection='HEAD_CREST', group='head',
                    radius0=max(limb_radius * (0.20 - horn_index * 0.020 - segment * 0.035), 0.006),
                    radius1=max(limb_radius * (0.13 - horn_index * 0.015 - segment * 0.030), 0.003),
                )
                current = tail
                parent = name

    fin_count = int(profile.get('head_fin_count', 0))
    fin_segments = int(profile.get('head_fin_segments', 3))
    for side, label in ((1, 'L'), (-1, 'R')):
        for fin_index in range(1, fin_count + 1):
            current = skull_center + V((
                side * skull_width * (0.52 + fin_index * 0.10),
                skull_length * (0.18 + fin_index * 0.12),
                skull_height * (0.18 + fin_index * 0.06),
            ))
            parent = 'head'
            for segment in range(1, fin_segments + 1):
                tail = current + V((
                    side * skull_width * (0.14 - segment * 0.018),
                    skull_length * (0.16 + segment * 0.018),
                    skull_height * (0.06 - segment * 0.010),
                ))
                name = f'head_fin.{fin_index:02d}.{segment:02d}.{label}'
                add_segment(
                    bones, primitives, name, current, tail, parent,
                    collection='HEAD_FIN', group='head_fin',
                    radius0=max(limb_radius * (0.16 - segment * 0.030), 0.005),
                    radius1=max(limb_radius * (0.11 - segment * 0.025), 0.003),
                )
                current = tail
                parent = name
    return {
        'skull_center': skull_center,
        'snout_tip': snout_tip,
        'skull_width': skull_width,
        'skull_length': skull_length,
        'skull_height': skull_height,
    }


def build_creature(params, *, winged):
    bones, primitives = [], []
    required = {
        'four_locomotor_limbs', 'articulated_neck', 'articulated_tail',
        'jaw_and_snout', 'eyes', 'brow_controls', 'segmented_toe_claws',
        'independent_leg_wing_channels', 'leg_ik_targets',
        'joint_markers', 'species_specific_head_profile',
    }
    if winged:
        required.update({
            'multi_digit_wings', 'long_multisegment_wings',
            'independent_wing_fold_chains',
        })
    else:
        required.discard('independent_leg_wing_channels')
    spine_count = int(params.get('spine_segments', 6))
    neck_count = int(params.get('neck_segments', 6))
    tail_count = int(params.get('tail_segments', 18))
    wing_digit_count = int(params.get('wing_digit_count', 4))
    wing_digit_segments = int(params.get('wing_digit_segments', 5))
    toe_count = int(params.get('toe_count', 3))
    dorsal_count = int(params.get('dorsal_count', 8))
    tail_fin_segments = int(params.get('tail_fin_segments', 3))
    length = float(params['body_length'])
    chest_width = float(params['chest_width'])
    pelvis_z = float(params['pelvis_z'])
    leg_length = float(params['leg_length'])
    neck_length = float(params['neck_length'])
    tail_length = float(params['tail_length'])
    limb_radius = float(params['limb_radius'])
    spine_curve = float(params.get('spine_curve', 0.035))
    neck_forward_factor = float(params.get('neck_forward_factor', 0.48))
    neck_lift_factor = float(params.get('neck_lift_factor', 0.23))
    neck_curve = float(params.get('neck_curve', 0.035))
    tail_curve = float(params.get('tail_curve', 0.055))
    fore_attach_z_offset = float(params.get('fore_attach_z_offset', -0.010))
    hind_attach_z_offset = float(params.get('hind_attach_z_offset', 0.0))
    fore_width_factor = float(params.get('fore_stance_width_factor', 0.36))
    hind_width_factor = float(params.get('hind_stance_width_factor', 0.31))
    fore_thickness = float(params.get('fore_thickness_scale', 1.0))
    hind_thickness = float(params.get('hind_thickness_scale', 1.0))
    fore_leg_length_scale = float(params.get('fore_leg_length_scale', 1.0))
    hind_leg_length_scale = float(params.get('hind_leg_length_scale', 1.0))
    if min(fore_leg_length_scale, hind_leg_length_scale) <= 0:
        raise ValueError('Fore/hind leg length scales must be positive')

    add_bone(bones, 'root', (0, 0, 0), (0, 0, pelvis_z * 0.55), deform=False, collection='CONTROL_ROOT')
    add_segment(
        bones, primitives, 'pelvis', (0, length * 0.25, pelvis_z - 0.08),
        (0, length * 0.13, pelvis_z + 0.04), 'root',
        radius0=chest_width * 0.32, radius1=chest_width * 0.36,
    )
    spine_start = V((0, length * 0.13, pelvis_z + 0.04))
    spine_end = V((0, -length * 0.30, pelvis_z + 0.065))
    spine_points = []
    for index in range(spine_count + 1):
        t = index / spine_count
        spine_points.append(spine_start.lerp(spine_end, t) + Vector((
            0,
            0,
            math.sin(math.pi * t) * spine_curve,
        )))
    spine_names = [
        f'spine.{index:02d}' if index < spine_count else 'chest'
        for index in range(1, spine_count + 1)
    ]
    parent = 'pelvis'
    for index, (name, head, tail) in enumerate(zip(spine_names, spine_points, spine_points[1:]), 1):
        add_segment(
            bones, primitives, name, head, tail, parent,
            radius0=chest_width * (0.34 + index * 0.015),
            radius1=chest_width * (0.35 + index * 0.015),
        )
        parent = name

    chest_name = spine_names[-1]
    for side, label in ((1, 'L'), (-1, 'R')):
        add_segment(
            bones, primitives, 'scapula.' + label,
            (side * chest_width * 0.08, -length * 0.22, pelvis_z + 0.09),
            (side * chest_width * 0.40, -length * 0.20, pelvis_z + 0.10),
            chest_name, group='body',
            radius0=chest_width * 0.10, radius1=chest_width * 0.12,
        )

    neck_base = V((0, -length * 0.30, pelvis_z + 0.065))
    neck_points = []
    for index in range(neck_count + 1):
        t = index / neck_count
        neck_points.append(neck_base + Vector((
            0,
            -neck_length * neck_forward_factor * t,
            neck_length * neck_lift_factor * t + math.sin(math.pi * t) * neck_length * neck_curve,
        )))
    neck_parent = 'chest'
    for index, (head, tail) in enumerate(zip(neck_points, neck_points[1:]), 1):
        add_segment(
            bones, primitives, f'neck.{index:02d}', head, tail, neck_parent,
            radius0=limb_radius * (1.35 - index * 0.07),
            radius1=limb_radius * (1.27 - index * 0.07),
        )
        neck_parent = f'neck.{index:02d}'
    head_base = neck_points[-1]
    head_info = add_creature_head(
        bones, primitives, params,
        head_base=head_base,
        length=length,
        chest_width=chest_width,
        limb_radius=limb_radius,
        neck_parent=f'neck.{neck_count:02d}',
    )

    leg_defs = [
        ('fore.L', 1, -length * 0.23, chest_width * fore_width_factor, -1,
         fore_attach_z_offset, fore_thickness),
        ('fore.R', -1, -length * 0.23, -chest_width * fore_width_factor, -1,
         fore_attach_z_offset, fore_thickness),
        ('hind.L', 1, length * 0.13, chest_width * hind_width_factor, 1,
         hind_attach_z_offset, hind_thickness),
        ('hind.R', -1, length * 0.13, -chest_width * hind_width_factor, 1,
         hind_attach_z_offset, hind_thickness),
    ]
    for limb, side, attach_y, attach_x, bend_sign, z_offset, thickness in leg_defs:
        group = 'limb.' + limb
        limb_length = leg_length * (
            fore_leg_length_scale if limb.startswith('fore') else hind_leg_length_scale
        )
        shoulder = V((attach_x, attach_y, pelvis_z + z_offset))
        total_drop = max(shoulder.z - 0.090, limb_length * 0.52)
        upper_drop = total_drop * 0.46
        lower_drop = total_drop * 0.40
        paw_drop = total_drop * 0.14
        elbow = shoulder + V((
            side * chest_width * 0.10,
            bend_sign * limb_length * 0.055,
            -upper_drop,
        ))
        wrist = elbow + V((
            -side * chest_width * 0.035,
            -bend_sign * limb_length * 0.070,
            -lower_drop,
        ))
        paw = wrist + V((0, -limb_length * 0.080, -paw_drop))
        limb_parent = 'pelvis' if limb.startswith('hind') else 'scapula.' + limb[-1]
        add_joint_marker(
            bones, 'joint.shoulder.' + limb, shoulder, elbow, limb_parent,
        )
        add_segment(
            bones, primitives, 'upper.' + limb, shoulder, elbow,
            'joint.shoulder.' + limb,
            group=group,
            radius0=limb_radius * 1.30 * thickness,
            radius1=limb_radius * 1.02 * thickness,
        )
        add_joint_marker(
            bones, 'joint.elbow.' + limb, elbow, wrist, 'upper.' + limb,
        )
        add_segment(
            bones, primitives, 'lower.' + limb, elbow, wrist,
            'joint.elbow.' + limb,
            group=group,
            radius0=limb_radius * 1.00 * thickness,
            radius1=limb_radius * 0.72 * thickness,
        )
        add_joint_marker(
            bones, 'joint.wrist.' + limb, wrist, paw, 'lower.' + limb,
        )
        add_segment(
            bones, primitives, 'paw.' + limb, wrist, paw,
            'joint.wrist.' + limb,
            group=group,
            radius0=limb_radius * 0.70 * thickness,
            radius1=limb_radius * 0.52 * thickness,
        )
        if toe_count == 3:
            toe_offsets = (-0.060, 0.0, 0.060)
        elif toe_count == 4:
            toe_offsets = (-0.080, -0.027, 0.027, 0.080)
        else:
            toe_offsets = tuple(
                -0.080 + index * (0.160 / max(1, toe_count - 1))
                for index in range(toe_count)
            )
        for toe_index, offset in enumerate(toe_offsets, 1):
            toe_base = paw + V((offset * side, -0.012, -0.010))
            toe_mid = toe_base + V((offset * 0.12 * side, -limb_length * 0.105, -0.006))
            toe_tip = toe_mid + V((offset * 0.10 * side, -limb_length * 0.075, -0.004))
            claw_tip = toe_tip + V((offset * 0.10 * side, -limb_length * 0.035, -0.020))
            toe_name = f'toe.{toe_index:02d}.01.{limb}'
            toe_tip_name = f'toe.{toe_index:02d}.02.{limb}'
            claw_name = f'claw.{toe_index:02d}.{limb}'
            add_segment(
                bones, primitives, toe_name, toe_base, toe_mid, 'paw.' + limb,
                group=group, radius0=limb_radius * 0.18, radius1=limb_radius * 0.14,
            )
            add_segment(
                bones, primitives, toe_tip_name, toe_mid, toe_tip, toe_name,
                group=group, radius0=limb_radius * 0.14, radius1=limb_radius * 0.09,
            )
            add_segment(
                bones, primitives, claw_name, toe_tip, claw_tip, toe_tip_name,
                group=group, radius0=limb_radius * 0.085, radius1=limb_radius * 0.018,
            )
        add_bone(
            bones, 'IK_paw.' + limb, paw, paw + V((0, -0.04, 0)),
            'root', deform=False, collection='CONTROL_IK',
        )
        add_bone(
            bones, 'POLE_lower.' + limb,
            elbow + V((side * chest_width * 0.18, 0.0, 0.0)),
            elbow + V((side * chest_width * 0.22, 0.0, 0.02)),
            'root', deform=False, collection='CONTROL_IK',
        )

    tail_root = V((0, length * 0.18, pelvis_z - 0.02))
    segment_length = tail_length / tail_count
    tail_current = tail_root
    for index in range(1, tail_count + 1):
        curve = math.sin(index * 0.55) * segment_length * tail_curve
        tail_next = tail_current + V((curve, segment_length * 0.98, -segment_length * 0.10))
        add_segment(
            bones, primitives, f'tail.{index:02d}', tail_current, tail_next,
            'pelvis' if index == 1 else f'tail.{index - 1:02d}',
            group='tail', radius0=max(limb_radius * 0.78 - index * 0.004, 0.010),
            radius1=max(limb_radius * 0.74 - index * 0.004, 0.008),
        )
        tail_current = tail_next
    tail_fin_parent = f'tail.{tail_count:02d}'
    for fin_index in range(1, tail_fin_segments + 1):
        fin_tail = tail_current + V((
            0,
            tail_length * (0.045 + fin_index * 0.015),
            tail_length * (0.020 + fin_index * 0.012),
        ))
        fin_name = f'tail_fin.{fin_index:02d}'
        add_segment(
            bones, primitives, fin_name, tail_current, fin_tail, tail_fin_parent,
            collection='TAIL', group='tail',
            radius0=max(limb_radius * (0.22 - fin_index * 0.035), 0.008),
            radius1=max(limb_radius * (0.10 - fin_index * 0.018), 0.004),
        )
        tail_current = fin_tail
        tail_fin_parent = fin_name

    if winged:
        wing_span = float(params['wing_span'])
        for side, label in ((1, 'L'), (-1, 'R')):
            group = 'wing.' + label
            root = V((side * chest_width * 0.40, -length * 0.16, pelvis_z + 0.24))
            upper = root + V((side * wing_span * 0.095, 0.025, wing_span * 0.065))
            forearm = upper + V((side * wing_span * 0.135, 0.090, wing_span * 0.052))
            wrist = forearm + V((side * wing_span * 0.115, 0.135, wing_span * 0.024))
            palm = wrist + V((side * wing_span * 0.050, 0.045, wing_span * 0.008))
            digit_base = palm + V((
                side * wing_span * 0.035,
                0.025,
                wing_span * 0.006,
            ))
            add_joint_marker(
                bones, 'joint.wing_shoulder.' + label, root, upper, 'chest',
                length=wing_span * 0.020,
            )
            add_segment(
                bones, primitives, 'wing_root.' + label, root, upper,
                'joint.wing_shoulder.' + label, group=group,
                radius0=limb_radius * 0.72, radius1=limb_radius * 0.64,
            )
            add_joint_marker(
                bones, 'joint.wing_elbow.' + label, upper, forearm,
                'wing_root.' + label,
                length=wing_span * 0.018,
            )
            add_segment(
                bones, primitives, 'wing_upper.' + label, upper, forearm,
                'joint.wing_elbow.' + label, group=group,
                radius0=limb_radius * 0.60, radius1=limb_radius * 0.52,
            )
            add_joint_marker(
                bones, 'joint.wing_forearm.' + label, forearm, wrist,
                'wing_upper.' + label,
                length=wing_span * 0.017,
            )
            add_segment(
                bones, primitives, 'wing_forearm.' + label, forearm, wrist,
                'joint.wing_forearm.' + label, group=group,
                radius0=limb_radius * 0.48, radius1=limb_radius * 0.40,
            )
            add_joint_marker(
                bones, 'joint.wing_wrist.' + label, wrist, palm,
                'wing_forearm.' + label,
                length=wing_span * 0.016,
            )
            add_segment(
                bones, primitives, 'wing_wrist.' + label, wrist, palm,
                'joint.wing_wrist.' + label, group=group,
                radius0=limb_radius * 0.36, radius1=limb_radius * 0.30,
            )
            add_segment(
                bones, primitives, 'wing_palm.' + label, palm, digit_base,
                'wing_wrist.' + label, group=group,
                radius0=limb_radius * 0.28, radius1=limb_radius * 0.22,
            )
            thumb_mid = palm + V((side * wing_span * 0.020, -0.020, -0.008))
            thumb_tip = thumb_mid + V((side * wing_span * 0.024, -0.022, -0.006))
            add_segment(
                bones, primitives, 'wing_thumb.01.' + label, palm, thumb_mid,
                'wing_palm.' + label,
                group=group, radius0=limb_radius * 0.20, radius1=limb_radius * 0.11,
            )
            add_segment(
                bones, primitives, 'wing_thumb.02.' + label, thumb_mid, thumb_tip,
                'wing_thumb.01.' + label, group=group,
                radius0=limb_radius * 0.10, radius1=limb_radius * 0.025,
            )
            for digit_index in range(wing_digit_count):
                t = digit_index / max(1, wing_digit_count - 1)
                direction = V((
                    side * (0.25 - t * 0.04),
                    -0.04 + t * 0.34,
                    0.13 - t * 0.11,
                )).normalized()
                total_length = wing_span * (0.42 - t * 0.16)
                current = digit_base.copy()
                digit_parent = 'wing_palm.' + label
                for segment in range(1, wing_digit_segments + 1):
                    bend = V((
                        side * 0.010 * segment,
                        0.011 * segment,
                        -0.008 * segment,
                    ))
                    tail = current + (direction + bend).normalized() * (
                        total_length / wing_digit_segments
                    )
                    name = f'wing_digit{digit_index + 1:02d}.{segment:02d}.{label}'
                    add_segment(
                        bones, primitives, name, current, tail, digit_parent,
                        group=group,
                        radius0=max(limb_radius * (0.22 - segment * 0.030), 0.006),
                        radius1=max(limb_radius * (0.19 - segment * 0.028), 0.004),
                    )
                    digit_parent = name
                    current = tail

    dorsal_length_factor = float(params.get('dorsal_length_factor', 0.13))
    dorsal_radius_factor = float(params.get('dorsal_radius_factor', 1.0))
    for index in range(1, dorsal_count + 1):
        t = (index - 1) / max(1, dorsal_count - 1)
        y = spine_start.y + (spine_end.y - spine_start.y) * t
        z = spine_start.z + (spine_end.z - spine_start.z) * t + 0.060
        spine_parent = spine_names[min(spine_count - 1, max(0, round(t * (spine_count - 1))))]
        length_value = dorsal_length_factor * (0.82 + 0.28 * math.sin(index * 0.8))
        add_bone(
            bones, f'dorsal.{index:02d}', (0, y, z),
            (0, y + 0.02, z + length_value),
            spine_parent,
            deform=True, collection='CORE_BODY',
        )
        add_capsule(
            primitives, f'dorsal.{index:02d}', (0, y, z),
            (0, y + 0.02, z + length_value),
            limb_radius * 0.075 * dorsal_radius_factor,
            limb_radius * 0.012 * dorsal_radius_factor,
            'body',
        )
    return {
        'bones': bones,
        'primitives': primitives,
        'required_features': sorted(required),
        'optional_channels': [],
        'anatomy_signature': {
            'species_id': params.get('species_id'),
            'spine_segments': spine_count,
            'neck_segments': neck_count,
            'tail_segments': tail_count,
            'toe_count': toe_count,
            'dorsal_count': dorsal_count,
            'wing_digit_count': wing_digit_count if winged else 0,
            'wing_digit_segments': wing_digit_segments if winged else 0,
            'fore_attach_z_offset': fore_attach_z_offset,
            'hind_attach_z_offset': hind_attach_z_offset,
            'fore_thickness_scale': fore_thickness,
            'hind_thickness_scale': hind_thickness,
            'fore_leg_length_scale': fore_leg_length_scale,
            'hind_leg_length_scale': hind_leg_length_scale,
            'head_profile': params.get('head_profile', {}),
            'head_center': list(head_info['skull_center']),
            'snout_tip': list(head_info['snout_tip']),
        },
        'ik_limbs': [
            ('lower.' + limb, 'IK_paw.' + limb, 'POLE_lower.' + limb, 3)
            for limb in ('fore.L', 'fore.R', 'hind.L', 'hind.R')
        ],
        'test_pose': {
            'neck.01': [7, 0, 0],
            'spine.02': [0, 0, 6],
            'tail.02': [0, 7, 0],
            **(
                {
                    'wing_root.L': [0, 0, 6],
                    'wing_upper.L': [0, 8, 0],
                    'wing_forearm.L': [0, 6, 0],
                    'wing_wrist.L': [0, 5, 0],
                    'wing_digit01.01.L': [0, 0, 12],
                    'wing_digit04.05.L': [0, 0, -8],
                }
                if winged else {'toe.01.01.fore.L': [8, 0, 0]}
            ),
        },
    }


def create_armature(body_id, label, blueprint):
    armature_data = bpy.data.armatures.new(body_id + '_armature')
    armature = bpy.data.objects.new('RIG_' + body_id, armature_data)
    bpy.context.scene.collection.objects.link(armature)
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = {}
    for spec in blueprint['bones']:
        bone = armature_data.edit_bones.new(spec['name'])
        bone.head = V(spec['head'])
        bone.tail = V(spec['tail'])
        bone.use_deform = bool(spec['deform'])
        direction = (bone.tail - bone.head).normalized()
        hint = Vector((0, -1, 0))
        if abs(direction.dot(hint)) > 0.92:
            hint = Vector((0, 0, 1))
        bone.align_roll(hint)
        edit_bones[spec['name']] = bone
    for spec in blueprint['bones']:
        parent_name = spec['parent']
        if parent_name:
            bone = edit_bones[spec['name']]
            parent = edit_bones[parent_name]
            bone.parent = parent
            bone.use_connect = (bone.head - parent.tail).length < 1e-5
    bpy.ops.object.mode_set(mode='POSE')
    for pose_bone in armature.pose.bones:
        pose_bone.rotation_mode = 'XYZ'
    bpy.ops.object.mode_set(mode='OBJECT')
    armature.show_in_front = True
    armature.data.display_type = 'OCTAHEDRAL'
    armature.data.pose_position = 'POSE'
    armature['rig_schema_version'] = 3
    armature['detail_level'] = 'fine_v3'
    armature['body_type_id'] = body_id
    armature['body_type_label'] = label
    armature['status'] = 'candidate_unapproved'
    armature['use_limb_ik'] = False
    armature['spine_rotation_mode'] = 'XYZ'
    armature['joint_markers'] = 'CONTROL_JOINTS'
    armature['species_id'] = blueprint.get('anatomy_signature', {}).get('species_id') or ''
    armature['anatomy_signature'] = json.dumps(
        blueprint.get('anatomy_signature', {}),
        ensure_ascii=False,
        sort_keys=True,
    )
    armature['source'] = 'project-authored fine shared body-type rig'
    armature['missing_or_unimplemented'] = (
        'No production skin weights, automatic contacts, physics, gaze solve, '
        'species anatomy approval, final muscle simulation or identity-specific equipment.'
    )

    collections = {}
    for spec in blueprint['bones']:
        collection_name = spec['collection']
        if collection_name not in collections:
            collections[collection_name] = armature_data.collections.new(collection_name)
        collections[collection_name].assign(armature_data.bones[spec['name']])
    optional_collection_names = {
        'OPTIONAL_TAIL', 'OPTIONAL_EARS', 'OPTIONAL_HORNS', 'OPTIONAL_HEAD_FIN', 'OPTIONAL_HALO',
    }
    for name in optional_collection_names:
        if name in collections:
            collections[name].is_visible = False
    if 'CONTROL_IK' in collections:
        collections['CONTROL_IK'].is_visible = False
    armature_data.collections.new('DISABLED_ANATOMY').is_visible = False
    return armature, collections


def mesh_primitive_data(primitives):
    vertices, faces = [], []
    group_indices = {}
    for primitive in primitives:
        group = primitive['bone']
        group_indices.setdefault(group, [])
        start = len(vertices)
        if primitive['type'] == 'capsule':
            head, tail = V(primitive['head']), V(primitive['tail'])
            direction = tail - head
            if direction.length < 1e-6:
                continue
            direction.normalize()
            reference = Vector((0, 0, 1))
            if abs(direction.dot(reference)) > 0.92:
                reference = Vector((0, -1, 0))
            axis_u = direction.cross(reference).normalized()
            axis_v = direction.cross(axis_u).normalized()
            sides = 10
            for center, radius in ((head, primitive['radius0']), (tail, primitive['radius1'])):
                for index in range(sides):
                    angle = 2 * math.pi * index / sides
                    point = center + axis_u * math.cos(angle) * radius + axis_v * math.sin(angle) * radius
                    vertices.append(tuple(point))
            for index in range(sides):
                next_index = (index + 1) % sides
                faces.append((start + index, start + next_index, start + sides + next_index, start + sides + index))
            center_head = len(vertices)
            vertices.append(tuple(head))
            center_tail = len(vertices)
            vertices.append(tuple(tail))
            for index in range(sides):
                next_index = (index + 1) % sides
                faces.append((center_head, start + next_index, start + index))
                faces.append((center_tail, start + sides + index, start + sides + next_index))
            group_indices[group].extend(range(start, len(vertices)))
        elif primitive['type'] == 'ellipsoid':
            center = V(primitive['center'])
            rx, ry, rz = primitive['radii']
            rings, segments = 8, 14
            top = len(vertices)
            vertices.append(tuple(center + Vector((0, 0, rz))))
            ring_starts = []
            for ring in range(1, rings):
                phi = math.pi * ring / rings
                ring_start = len(vertices)
                ring_starts.append(ring_start)
                for segment in range(segments):
                    theta = 2 * math.pi * segment / segments
                    point = center + Vector((
                        rx * math.sin(phi) * math.cos(theta),
                        ry * math.sin(phi) * math.sin(theta),
                        rz * math.cos(phi),
                    ))
                    vertices.append(tuple(point))
            bottom = len(vertices)
            vertices.append(tuple(center - Vector((0, 0, rz))))
            first = ring_starts[0]
            for segment in range(segments):
                next_segment = (segment + 1) % segments
                faces.append((top, first + segment, first + next_segment))
            for ring in range(len(ring_starts) - 1):
                a_start, b_start = ring_starts[ring], ring_starts[ring + 1]
                for segment in range(segments):
                    next_segment = (segment + 1) % segments
                    faces.append((a_start + segment, b_start + segment,
                                  b_start + next_segment, a_start + next_segment))
            last = ring_starts[-1]
            for segment in range(segments):
                next_segment = (segment + 1) % segments
                faces.append((bottom, last + next_segment, last + segment))
            group_indices[group].extend(range(start, len(vertices)))
    return vertices, faces, group_indices


def create_proxy(armature, body_id, primitives, hidden_groups):
    collection = bpy.data.collections.new('RIG_PROXY')
    bpy.context.scene.collection.children.link(collection)
    groups = sorted({primitive['group'] for primitive in primitives})
    objects = []
    material = bpy.data.materials.new('MAT_RIG_PROXY')
    material.diffuse_color = (0.32, 0.36, 0.40, 1.0)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.32, 0.36, 0.40, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.78
    for group in groups:
        group_primitives = [primitive for primitive in primitives if primitive['group'] == group]
        vertices, faces, group_indices = mesh_primitive_data(group_primitives)
        if not faces:
            continue
        mesh = bpy.data.meshes.new(body_id + '_' + group + '_mesh')
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        obj = bpy.data.objects.new('PROXY_' + group, mesh)
        collection.objects.link(obj)
        obj.data.materials.append(material)
        for bone_name, indices in group_indices.items():
            if bone_name not in armature.data.bones:
                raise ValueError(f'{group} proxy references missing bone {bone_name}')
            vertex_group = obj.vertex_groups.new(name=bone_name)
            vertex_group.add(indices, 1.0, 'REPLACE')
        modifier = obj.modifiers.new('SharedRigDeform', 'ARMATURE')
        modifier.object = armature
        hidden = group in hidden_groups
        obj.hide_viewport = hidden
        obj.hide_render = hidden
        obj['proxy_group'] = group
        objects.append(obj)
    return objects


def add_ik_constraints(armature, ik_limbs):
    for ik_spec in ik_limbs:
        control_bone, target_bone, pole_bone = ik_spec[:3]
        chain_count = int(ik_spec[3]) if len(ik_spec) > 3 else 2
        pose_bone = armature.pose.bones[control_bone]
        constraint = pose_bone.constraints.new('IK')
        constraint.name = 'IK_' + target_bone
        constraint.target = armature
        constraint.subtarget = target_bone
        constraint.pole_target = armature
        constraint.pole_subtarget = pole_bone
        constraint.chain_count = chain_count
        constraint.use_tail = True
        constraint.influence = 0.0
        driver = constraint.driver_add('influence').driver
        driver.type = 'SCRIPTED'
        variable = driver.variables.new()
        variable.name = 'enabled'
        variable.type = 'SINGLE_PROP'
        variable.targets[0].id = armature
        variable.targets[0].data_path = '["use_limb_ik"]'
        driver.expression = 'enabled'


def add_readme(body_type_id, label, bone_count):
    text = bpy.data.texts.new('RIG_README')
    text.write(
        f'{label} / {body_type_id}\n'
        f'Fine_v3 armature: {bone_count} bones.\n\n'
        'Pose Mode: rotate CORE_BODY, CORE_ARM_*, CORE_LEG_*, WING and OPTIONAL_* bones.\n'
        'Spine bones use XYZ Euler rotation and allow pitch, yaw and three-axis twist.\n'
        'CONTROL_JOINTS marks pelvis, shoulder, elbow, wrist, hip, knee, ankle and wing pivots.\n'
        'Human hands contain five complete three-segment digit chains; feet contain five two-segment toes.\n'
        'The human head proxy is a true sphere so facial placement is not hidden by anatomy styling.\n'
        'Winged templates use four long four-or-more-segment wing digits plus a two-segment thumb per side.\n'
        'Optional channels are hidden by default in the shared template. The Hero instantiation '
        'command enables only the channels declared in hero_body_types.yaml.\n'
        'To enable limb IK, set Armature > Custom Properties > use_limb_ik to True, '
        'show CONTROL_IK and move IK_hand/IK_foot or their pole controls. IK is off by default '
        'so FK rotations remain independent.\n'
        'This is a neutral body-type candidate. It has no identity skin, clothing, weapon, '
        'contact solve, muscle simulation, facial rig quality approval or species anatomy approval.\n'
    )


def main():
    config_path = Path(sys.argv[sys.argv.index('--') + 1])
    config = json.loads(config_path.read_text(encoding='utf-8'))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if config['archetype'] == 'humanoid':
        blueprint = build_humanoid(config['params'])
    elif config['archetype'] == 'winged_dragon':
        blueprint = build_creature(config['params'], winged=True)
    elif config['archetype'] == 'wingless_leviathan':
        blueprint = build_creature(config['params'], winged=False)
    else:
        raise ValueError('Unknown rig archetype: ' + config['archetype'])

    armature, collections = create_armature(
        config['body_type_id'], config['label'], blueprint,
    )
    add_ik_constraints(armature, blueprint['ik_limbs'])
    hidden_groups = (
        {'tail', 'ear', 'horn', 'head_fin'}
        if config['archetype'] == 'humanoid' else set()
    )
    proxy_objects = create_proxy(armature, config['body_type_id'], blueprint['primitives'], hidden_groups)
    add_readme(config['body_type_id'], config['label'], len(blueprint['bones']))
    bpy.context.view_layer.update()

    output_template = Path(config['output_template'])
    output_spec = Path(config['output_spec'])
    output_template.parent.mkdir(parents=True, exist_ok=True)
    output_spec.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output_template))

    bone_records = []
    for spec in blueprint['bones']:
        actual = armature.data.bones[spec['name']]
        bone_records.append({
            **spec,
            'actual_head': list(actual.head_local),
            'actual_tail': list(actual.tail_local),
            'length': actual.length,
            'collection': next(
                collection.name for collection in armature.data.collections
                if collection.name not in {'DISABLED_ANATOMY'} and actual.name in collection.bones
            ),
        })
    constraints = [
        {
            'bone': pose_bone.name,
            'constraint': constraint.name,
            'target': constraint.target.name if constraint.target else None,
            'subtarget': constraint.subtarget,
            'pole_subtarget': constraint.pole_subtarget,
            'influence': constraint.influence,
        }
        for pose_bone in armature.pose.bones
        for constraint in pose_bone.constraints
    ]
    spec = {
        'schema_version': 1,
        'body_type_id': config['body_type_id'],
        'label': config['label'],
        'archetype': config['archetype'],
        'topology': config['topology'],
        'status': 'candidate_unapproved',
        'rig_schema_version': 3,
        'detail_level': 'fine_v3',
        'species_id': blueprint.get('anatomy_signature', {}).get('species_id'),
        'anatomy_signature': blueprint.get('anatomy_signature'),
        'blender_version': bpy.app.version_string,
        'template_path': output_template.resolve().relative_to(Path(config['root']).resolve()).as_posix(),
        'bone_count': len(bone_records),
        'deform_bone_count': sum(1 for bone in bone_records if bone['deform']),
        'control_bone_count': sum(1 for bone in bone_records if not bone['deform']),
        'required_bones': [bone['name'] for bone in bone_records],
        'required_features': blueprint['required_features'],
        'optional_channels': blueprint['optional_channels'],
        'proxy_objects': [obj.name for obj in proxy_objects],
        'hidden_proxy_groups': sorted(hidden_groups),
        'bone_collections': sorted(collections),
        'ik_constraints': constraints,
        'ik_driver_property': 'use_limb_ik',
        'test_pose': blueprint['test_pose'],
        'bones': bone_records,
        'limitations': [
            'Neutral body-type candidate, not an identity or species-approved model',
            'Rigid segmented proxy only; no production skin weights or cloth/hair simulation',
            'IK is a posing convenience, not contact, balance or collision solving',
        ],
    }
    # The registered spec digests include CRLF bytes, also on non-Windows builders.
    output_spec.write_bytes(json.dumps(spec, ensure_ascii=False, indent=2).replace('\n', '\r\n').encode('utf-8'))


if __name__ == '__main__':
    main()
