"""Hero motion intent, rigid FK/CCD and provenance checks. Blender imports stay local."""
import hashlib
import hero_constraints as constraints
import json
import math
from pathlib import Path


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def active(bone):
    return not bone.hide and not any(
        c.name.startswith('OPTIONAL_') and not c.is_visible for c in bone.collections
    )


def resolve(key, bones):
    """Semantic aliases depend on actual topology. Exact registered names are also valid."""
    if key == 'tail.tip':
        chain = sorted(n for n in bones.keys() if n.startswith('tail.') and n[5:].isdigit())
        if chain:
            key = chain[-1]
    if key in ('wing.end.L', 'wing.end.R'):
        key = 'wing_palm.' + key[-1]
    parts = key.split('.')
    if len(parts) == 3 and parts[0] in ('anterior', 'posterior'):
        limb, part, side = parts
        index = ('upper', 'lower', 'end').index(part)
        if 'upper.fore.L' in bones:
            key = '.'.join((('upper', 'lower', 'paw')[index],
                            'fore' if limb == 'anterior' else 'hind', side))
        else:
            names = ('upper_arm', 'forearm', 'hand') if limb == 'anterior' else ('thigh', 'shin', 'foot')
            key = names[index] + '.' + side
    if key not in bones or not active(bones[key]):
        raise ValueError('Missing or disabled Hero channel: ' + key)
    return key


def compile_intent(source, bones):
    if not isinstance(source, dict) or source.get('schema_version') != 2:
        return source, {}
    if set(source) - {'schema_version', 'semantic', 'rotations', 'directions', 'targets',
                      'contacts', 'root_translation', 'chain_validation'}:
        raise ValueError('Motion intent cannot supply geometry or unknown fields')
    if 'semantic' in source and not isinstance(source['semantic'], str):
        raise ValueError('semantic must be text')
    channels = {}
    for field in ('rotations', 'directions', 'targets', 'contacts'):
        values = source.get(field, {})
        if not isinstance(values, dict):
            raise ValueError('Invalid motion channel ' + field)
        mapped = channels[field] = {}
        for key, vector in values.items():
            name = resolve(key, bones)
            if name in mapped or name.startswith(('IK_', 'POLE_')):
                raise ValueError('Duplicate or control-only target: ' + name)
            if not isinstance(vector, list) or len(vector) != 3 or not all(
                    type(x) in (int, float) and math.isfinite(x) for x in vector):
                raise ValueError('Expected finite vector for ' + key)
            if field == 'directions' and math.hypot(*vector) < 1e-8:
                raise ValueError('Degenerate direction: ' + key)
            mapped[name] = vector
    if channels['rotations'].keys() & channels['directions'].keys():
        raise ValueError('Conflicting rotation and direction')
    if channels['contacts'].keys() & channels['targets'].keys():
        raise ValueError('Conflicting endpoint goals')
    pose = dict(schema_version=1, bones=channels.pop('rotations'), locations={},
                use_limb_ik=False, chain_validation=source.get('chain_validation', {}))
    if 'root_translation' in source:
        pose['locations']['root'] = source['root_translation']
    return pose, channels


def solve(armature, channels, rotations):
    """Armature-space directions and soft tail goals. Rotate only a registered limb chain."""
    import bpy
    from mathutils import Vector
    bones = armature.pose.bones

    limits = constraints.bounds(armature)
    for name in rotations:
        constraints.enforce(bones[name], limits)
    clipped = set()

    def aim(b, current, wanted):
        if min(current.length, wanted.length) < 1e-8:
            return
        delta = current.rotation_difference(wanted)
        rotation = delta @ b.matrix.to_quaternion()
        matrix = rotation.to_matrix().to_4x4()
        matrix.translation = b.head
        b.matrix = matrix
        b.location.zero()
        b.scale = (1, 1, 1)
        b.rotation_mode = 'XYZ'
        if constraints.angle(b.matrix_basis.to_quaternion()) > limits.get(b.name, 180):
            clipped.add(b.name)
        constraints.enforce(b, limits, project=True)
        bpy.context.view_layer.update()
        rotations[b.name] = [math.degrees(x) for x in b.rotation_euler]

    directions = channels.get('directions', {})
    for name in sorted(directions, key=lambda n: len(bones[n].parent_recursive)):
        b = bones[name]
        aim(b, b.tail - b.head, Vector(directions[name]).normalized())
    goals = {**channels.get('targets', {}), **channels.get('contacts', {})}
    used, chains = set(), {}
    for name in sorted(goals):
        chain = constraints.endpoint_chain(bones[name], active)
        if used.intersection(b.name for b in chain):
            raise ValueError('Multiple targets on one appendage')
        used.update(b.name for b in chain)
        chains[name] = chain
    balance = constraints.balance(bones, channels.get('contacts', {}))
    initial = {n: bones[n].matrix_basis.to_quaternion() for n in used}
    for name, chain in chains.items():
        end = bones[name]
        goal = Vector(goals[name])
        for _ in range(128 if len(chain) > 5 else 32):
            before = (end.tail - goal).length
            if before < 1e-4:
                break
            for b in chain:
                aim(b, end.tail - b.head, goal - b.head)
            if abs(before - (end.tail - goal).length) < 1e-7:
                break
    fraction = 1.
    if used and constraints.collisions(armature, active):
        # Recede toward the original FK seed without moving an attachment point.
        final = {n: bones[n].matrix_basis.to_quaternion() for n in used}
        for fraction in (.875, .75, .625, .5, .375, .25, .125, 0.):
            for n in used:
                b = bones[n]
                b.rotation_mode = 'XYZ'
                b.rotation_euler = initial[n].slerp(final[n], fraction).to_euler('XYZ')
                constraints.enforce(b, limits, project=True)
                rotations[n] = [math.degrees(x) for x in b.rotation_euler]
            bpy.context.view_layer.update()
            if not constraints.collisions(armature, active):
                break
    adjustments = {}
    if channels and not used and not directions:
        # Pure rotation intent: search only the implicated appendages, distal first.
        adjustments = constraints.separate(armature, rotations, active)
    return {
        'collision_adjustments': adjustments,
        'direction_deg': {n: math.degrees((bones[n].tail - bones[n].head).angle(Vector(v)))
                          for n, v in directions.items()},
        'endpoint_m': {n: (bones[n].tail - Vector(v)).length for n, v in goals.items()},
        'contacts': list(channels.get('contacts', {})),
        'balance': balance, 'limit_adjustments': sorted(clipped),
        'collision_free_step': fraction,
    }


def topology(a):
    return digest([(b.name, b.parent.name if b.parent else None, b.use_connect,
                    b.use_deform, active(b), list(b.head_local), list(b.tail_local))
                   for b in a.data.bones])


def measure(a):
    lengths, offsets, anchors = [], [], {}
    limits = constraints.bounds(a)
    if any(abs(s - 1) > 1e-6 for s in a.matrix_world.to_scale()):
        raise ValueError('Hero object scaling is not allowed')
    for b in a.pose.bones:
        if not active(b.bone) or b.name.startswith(('IK_', 'POLE_')):
            continue
        if not all(math.isfinite(v) for v in (*b.head, *b.tail, *b.scale)):
            raise ValueError('Non-finite Hero transform: ' + b.name)
        if any(abs(s - 1) > 1e-6 for s in b.scale):
            raise ValueError('Hero bone scaling is not allowed: ' + b.name)
        constraints.enforce(b, limits)
        lengths.append(abs((b.tail - b.head).length - b.bone.length))
        if b.parent:
            parent = b.parent
            local = parent.bone.matrix_local.inverted() @ b.bone.head_local
            offsets.append((b.head - parent.matrix @ local).length)
            if '.twist.' not in b.name and b.name.startswith(('upper.', 'upper_arm.', 'thigh.', 'wing_root.', 'tail.01')):
                anchors[b.name] = parent.name
    length, offset = max(lengths), max(offsets)
    if not (length < 1e-5 and offset < 1e-5):
        raise ValueError(f'Hero geometry violation: length={length}, joint={offset}')
    return dict(max_length_error_m=length, max_joint_error_m=offset, attachments=anchors,
                topology_sha256=topology(a), topology_consistent=True)


def audit_instance(a, subject, source, original, applied):
    result = measure(a)
    if len(a.data.bones) != subject['built']['bone_count']:
        raise ValueError('Registered bone count mismatch')
    if original != result['topology_sha256']:
        raise ValueError('Registered topology changed')
    residuals = applied.get('residuals', {})
    errors = residuals.get('endpoint_m', {})
    return dict(result, motion_limits_sha256=digest(constraints.motion_profile()),
                collision_pairs=constraints.collisions(a, active),
                subject_id=subject['subject_id'], library_version=subject['library_version'],
                body_type_id=subject['body_type_id'], catalog_sha256=subject['catalog_sha256'],
                template_sha256=subject['built']['template_sha256'],
                pose_version=(source or {}).get('schema_version', 0), pose_sha256=digest(source),
                neutral=not (any(any(v) for v in applied['bones'].values())
                             or any(any(v) for v in applied['locations'].values()) or applied['use_limb_ik']),
                semantic=(source or {}).get('semantic'),
                unresolved_endpoints=[k for k, error in errors.items() if error > 1e-4],
                residuals=applied.get('residuals', {}), chains=applied.get('chain_validation', {}))


def verify_instance(blend, subject=None):
    blend = Path(blend)
    data = json.loads(blend.with_suffix('.instance.json').read_text(encoding='utf-8'))
    audit = data.get('retarget_audit')
    if not audit or data['output_sha256'] != file_hash(blend) or not audit['topology_consistent']:
        raise ValueError('Rebuild Hero instance with retarget validation')
    if audit.get('motion_limits_sha256') != digest(constraints.motion_profile()):
        raise ValueError('Rebuild Hero instance with current motion limits')
    if (not 0 <= audit['max_length_error_m'] < 1e-5 or not 0 <= audit['max_joint_error_m'] < 1e-5
            or audit['residuals'] != data['applied_pose'].get('residuals', {})):
        raise ValueError('Invalid Hero geometry or residuals')
    if subject and (any(data.get(key) != subject[key] for key in
                        ('subject_id', 'body_type_id', 'optional_features', 'disabled_limbs'))
                    or data['source_template_sha256'] != subject['built']['template_sha256']
                    or audit['subject_id'] != subject['subject_id']
                    or audit['library_version'] != subject['library_version']
                    or audit['catalog_sha256'] != subject['catalog_sha256']
                    or audit['body_type_id'] != subject['body_type_id']
                    or audit['template_sha256'] != subject['built']['template_sha256']):
        raise ValueError('Stale Hero registration')
    return audit


def verify_render(root, receipt_dict, subject_id=None, pose_source=None):
    import hero_rig_library as library
    from asset_lib import inside
    receipt = receipt_dict
    audit = receipt.get('retarget_audit')
    if not audit:
        raise ValueError('Missing Hero retarget audit')
    subject = library.resolve_subject(root, subject_id or audit['subject_id'])
    blend = inside(root, receipt['blend'])
    if (verify_instance(blend, subject) != audit or file_hash(blend) != receipt['blend_sha256']
            or file_hash(inside(root, subject['built']['template_path'])) != audit['template_sha256']
            or file_hash(inside(root, receipt['output'])) != receipt['output_sha256']
            or receipt['render_result']['items'][0]['retarget_audit'] != audit):
        raise ValueError('Hero structure provenance mismatch')
    if pose_source and digest(json.loads(inside(root, pose_source).read_text(encoding='utf-8-sig'))) != audit['pose_sha256']:
        raise ValueError('Pose source differs from solved intent')
    return audit
