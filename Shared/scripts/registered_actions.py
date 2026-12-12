"""Resolve executable registered poses through the audited local FK adapter."""
import hashlib
import json
import math
import re
import subprocess

from asset_lib import inside, registry, resolve_asset


ENGINE = 'ImageGen/tests/experiments/humanoid_export/vendor/engine.mjs'
LICENSE = 'ImageGen/tests/experiments/humanoid_export/vendor/LICENSE'
EXPORTER = 'ImageGen/scripts/export_registered_action.mjs'
SOURCE_HASHES = {
    ENGINE: '2eb2b111eb26723709c635d1c027810a9244c60abd8ec809af9c15ee53b704fc',
    LICENSE: '300ce7f7bc6150e0357c1720bf067ca7e83169273d8617b0a19577c9c525aaec',
}
JOINTS = {'root', 'spine', 'chest', 'neck', 'head', 'shL', 'shR', 'elL', 'elR',
          'wrL', 'wrR', 'haL', 'haR', 'hipL', 'hipR', 'knL', 'knR', 'anL', 'anR', 'toL', 'toR'}
TUNABLE_JOINTS = JOINTS - {'head', 'haL', 'haR', 'toL', 'toR'}
DESCRIPTION_FIELDS = ('name', 'action', 'body_direction', 'head_direction', 'left_hand',
                      'right_hand', 'left_leg', 'right_leg', 'center_of_gravity', 'torso', 'strict_features',
                      'camera', 'framing', 'coordinate_convention', 'default_view_id')


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finite(value, label):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(label + ' must be finite')
    return value


def rotations(value, limit, label):
    if not isinstance(value, dict) or set(value) - JOINTS:
        raise ValueError(label + ' contains unknown joint names')
    for joint, angles in value.items():
        if not isinstance(angles, list) or len(angles) != 3:
            raise ValueError(label + ' requires three Euler angles per joint')
        if any(abs(finite(n, label)) > limit for n in angles):
            raise ValueError(label + ' exceeds configured limit')
    return value


def validate_tuning(resolved, tuning=None):
    """Bound production edits relative to the recipe, never the previous output."""
    tuning = {} if tuning is None else tuning
    if not isinstance(tuning, dict) or set(tuning) - {'joint_deltas', 'root_lift_delta'}:
        raise ValueError('Unknown tuning fields; expected joint_deltas/root_lift_delta')
    execution = resolved['execution']
    policy = resolved['tuning_policy']
    deltas = rotations(tuning.get('joint_deltas', {}), policy['max_joint_delta_degrees'], 'joint_deltas')
    if set(deltas) - TUNABLE_JOINTS:
        raise ValueError('Terminal joint orientation is not rendered; tune its parent instead')
    lift = finite(tuning.get('root_lift_delta', 0), 'root_lift_delta')
    if abs(lift) > policy['max_root_lift_delta']:
        raise ValueError('root_lift_delta exceeds configured limit')
    if execution.get('root_lift', 0) + lift < execution.get('minimum_root_lift', .1 if resolved['action_id'] == 'running' else .15 if resolved['action_id'] == 'jumping' else 0):
        raise ValueError('Effective root lift violates minimum_root_lift')
    return {'joint_deltas': deltas, 'root_lift_delta': lift}


def resolve_action(root, action_id, subject_profile=None):
    """Check registration/version/source bytes without executing Node or approving images."""
    root = root.resolve()
    profile = resolve_asset(root, 'pose:' + action_id)
    if subject_profile is not None and subject_profile.get('anatomy', {}).get('human_pose_compatible') is False:
        raise ValueError('Registered human action is incompatible with a non-humanoid subject')
    execution = profile.get('execution', {})
    if not isinstance(execution, dict):
        raise ValueError('Action execution must be a mapping')
    if execution.get('status') == 'unsupported':
        raise ValueError('Action temporarily unsupported: ' + str(execution.get('reason', execution.get('unsupported_reason', action_id))))
    if execution.get('adapter') != 'ai_library_fk_v1' or execution.get('status') != 'candidate':
        raise ValueError('Registered action has no audited executable adapter: ' + action_id)
    if not isinstance(execution.get('preset_name'), str) or not execution['preset_name'] or execution.get('body_id') != 'MB-01':
        raise ValueError('Registered action requires a named single-human preset and MB-01 body')
    lift = execution.get('root_lift', 0)
    if type(lift) not in (int, float) or not math.isfinite(lift) or lift < 0:
        raise ValueError('Action root_lift must be finite and non-negative')
    minimum = finite(execution.get('minimum_root_lift', .1 if action_id == 'running' else .15 if action_id == 'jumping' else 0), 'minimum_root_lift')
    if minimum < 0 or lift < minimum:
        raise ValueError('Action root lift violates minimum_root_lift')
    rotations(execution.get('rotation_overrides', {}), 180, 'rotation_overrides')
    policy = execution.get('tuning_policy', {'max_joint_delta_degrees': 30, 'max_root_lift_delta': .3})
    if not isinstance(policy, dict) or set(policy) != {'max_joint_delta_degrees', 'max_root_lift_delta'}:
        raise ValueError('Invalid tuning_policy')
    if not 0 < finite(policy['max_joint_delta_degrees'], 'joint limit') <= 45 or not 0 <= finite(policy['max_root_lift_delta'], 'lift limit') <= .5:
        raise ValueError('Tuning policy exceeds engineering bounds')
    _, registered = registry(root, 'pose')
    entry = next(e for e in registered['assets'] if e.get('id') == action_id)
    profile_path = entry['path']
    for path, expected in SOURCE_HASHES.items():
        if sha256(inside(root, path)) != expected:
            raise ValueError('Audited action source changed: ' + path)
    # Read names from the exact pinned source, avoiding an extra process on every validation.
    names = re.findall(r"^\s*\['([^']+)','(?:Standing|Gestures|Sitting|Kneeling|Lying|Crouching|Action)',", inside(root, ENGINE).read_text(encoding='utf-8'), re.MULTILINE)
    if execution['preset_name'] not in names:
        raise ValueError('Unknown or multi-figure upstream preset')
    sources = {**SOURCE_HASHES, EXPORTER: sha256(inside(root, EXPORTER))}
    return {'schema_version': 1, 'action_id': action_id, 'rig_type': 'humanoid_ai_library_v1',
            'profile': profile, 'profile_path': profile_path, 'profile_sha256': sha256(inside(root, profile_path)),
            'version': profile['version'], 'profile_version': profile['version'],
            'execution': execution, 'source_hashes': sources,
            'difficulty': profile.get('difficulty', 'basic'), 'tuning_policy': policy,
            'fidelity': execution.get('fidelity', execution.get('capability_level', 'coarse_fk')),
            'limitations': execution.get('limitations', []),
            'exporter_sha256': sources[EXPORTER],
            'description': {k: profile[k] for k in DESCRIPTION_FIELDS if k in profile}}


def export_action(root, action_id, subject_profile=None, *, tuning=None):
    """Export a deterministic grounded/explicitly lifted joint snapshot, no renderer."""
    resolved = resolve_action(root, action_id, subject_profile)
    actual_tuning = validate_tuning(resolved, tuning)
    try:
        result = subprocess.run(['node', str(inside(root, EXPORTER))],
                                input=json.dumps({**resolved, 'tuning': actual_tuning}), text=True, encoding='utf-8',
                                capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError('Local Node action export unavailable: ' + str(exc)) from exc
    if result.returncode:
        raise ValueError('Local action export failed: ' + result.stderr.strip())
    data = json.loads(result.stdout)
    if data.get('action_id') != action_id or data.get('rig_type') != resolved['rig_type']:
        raise ValueError('Action exporter returned mismatched identity/rig metadata')
    data['binding'] = resolved
    return data


def list_actions(root):
    """Discover existing pose registrations; unsupported actions stay explicit."""
    root = root.resolve()
    _, registered = registry(root, 'pose')
    result = []
    for entry in registered['assets']:
        action_id = entry.get('id')
        profile = resolve_asset(root, 'pose:' + action_id)
        item = {'action_id': action_id, 'name': profile['name'], 'profile_status': profile.get('status'),
                'version': profile['version'], 'executable': False,
                'difficulty': profile.get('difficulty', 'basic'),
                'fidelity': profile.get('execution', {}).get('fidelity', profile.get('execution', {}).get('capability_level')),
                'limitations': profile.get('execution', {}).get('limitations', []),
                'tuning_policy': profile.get('execution', {}).get('tuning_policy', {}),
                'tunable_joints': sorted(TUNABLE_JOINTS) if profile.get('execution', {}).get('status') == 'candidate' else []}
        try:
            resolved = resolve_action(root, action_id)
            item.update(executable=True, rig_type=resolved['rig_type'], execution=resolved['execution'])
        except ValueError as exc:
            item['unsupported_reason'] = str(exc)
        result.append(item)
    return result
