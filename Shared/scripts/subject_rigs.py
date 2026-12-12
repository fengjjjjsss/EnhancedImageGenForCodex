"""Versioned subject-to-neutral-rig compatibility; never an identity or quality claim."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

from asset_lib import inside, load_yaml, registry
from external_hero_dragons import resolve_subject as resolve_external_dragon
from external_hero_dragons import validate_built as validate_external_dragons
from hero_rig_library import resolve_subject as resolve_detailed_subject_rig
from hero_rig_library import validate_catalog as validate_detailed_rig_catalog
from three_layer_rigs import resolve_subject as resolve_three_layer_subject
from three_layer_rigs import validate_library as validate_three_layer_library


BINDINGS = 'Shared/assets/rigs/subject_bindings.yaml'


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_subject_rig(root, subject_id):
    """Return a pinned compatibility binding, including explicit unsupported details."""
    root = Path(root).resolve()
    _, characters = registry(root, 'character')
    registered = {entry['id']: entry['path'] for entry in characters['assets']}
    if subject_id not in registered:
        raise ValueError('Unregistered subject: ' + str(subject_id))
    catalog = load_yaml(inside(root, BINDINGS))
    if catalog.get('schema_version') != 1 or not isinstance(catalog.get('subjects'), dict):
        raise ValueError('Invalid subject rig bindings schema')
    if subject_id not in catalog['subjects']:
        raise ValueError('Subject has no reviewed rig binding: ' + subject_id)
    result = copy.deepcopy(catalog['subjects'][subject_id])
    if result.get('profile_path') != registered[subject_id]:
        raise ValueError('Subject rig profile path differs from registry: ' + subject_id)
    profile_path = inside(root, result['profile_path'])
    if _sha(profile_path) != result.get('profile_sha256'):
        raise ValueError('Subject profile changed; recheck rig compatibility: ' + subject_id)
    profile = load_yaml(profile_path)
    anatomy = profile.get('anatomy', {})
    plan = anatomy.get('body_plan', anatomy.get('type'))
    if plan and plan != result.get('topology'):
        raise ValueError('Subject topology mismatch: ' + subject_id)
    for field in ('locomotor_legs', 'wings', 'tail_count'):
        actual = anatomy.get(field, anatomy.get('legs') if field == 'locomotor_legs' else None)
        if actual is not None and actual != result.get(field):
            raise ValueError('Subject limb count mismatch: ' + subject_id + '/' + field)
    if result.get('status') not in {'candidate', 'unsupported'}:
        raise ValueError('Unknown rig compatibility status')
    expected_rig = {
        'humanoid': ('humanoid_ai_library_v1', 2, 0),
        'hexapodal_dragon': ('quadruped_winged_v1', 4, 2),
        'quadrupedal_leviathan': ('quadruped_wingless_v1', 4, 0),
    }.get(result.get('topology'))
    if expected_rig is None or (result.get('rig_type'), result.get('locomotor_legs'), result.get('wings')) != expected_rig:
        raise ValueError('Rig type incompatible with reviewed topology: ' + subject_id)
    if not result.get('limitations') or not result.get('required_adjustments'):
        raise ValueError('Rig binding must expose limits and adjustment requirements')
    for key in ('template_path', 'legacy_template_path'):
        if result.get(key):
            path = inside(root, result[key])
            if not path.is_file() or _sha(path) != result.get(key.replace('_path', '_sha256')):
                raise ValueError('Pinned rig template changed: ' + subject_id)
    if result['topology'] != 'humanoid' and result.get('registered_actions_supported'):
        raise ValueError('Nonhuman subjects cannot inherit human registered actions')
    if result['topology'] != 'humanoid' and result.get('action_adapter') is not None:
        raise ValueError('Nonhuman action adapter has not been implemented')
    result['subject_id'] = subject_id
    result['name'] = profile['name']
    result['profile_version'] = profile['version']
    result['binding_version'] = catalog['version']
    result['binding_sha256'] = _sha(inside(root, BINDINGS))
    result['detailed_rig'] = resolve_detailed_subject_rig(root, subject_id)
    result['three_layer'] = resolve_three_layer_subject(root, subject_id, require_built=False)
    external_source_catalog = inside(
        root, 'Shared/assets/rigs/external/dragon_source_catalog.yaml'
    )
    if result['topology'] != 'humanoid' and external_source_catalog.is_file():
        result['external_dragon'] = resolve_external_dragon(root, subject_id)
    else:
        result['external_dragon'] = None
    return result


def list_subject_rigs(root):
    """Resolve all currently registered subjects; unbound additions fail explicitly."""
    _, data = registry(Path(root), 'character')
    return [resolve_subject_rig(root, item['id']) for item in data['assets']]


def validate_subject_bindings(root):
    """Return errors rather than dropping stale, missing or surplus bindings."""
    root = Path(root)
    errors = []
    try:
        errors.extend(validate_detailed_rig_catalog(root, require_templates=False))
        errors.extend(validate_three_layer_library(root, require_built=False))
        if inside(
            root, 'Shared/assets/rigs/external/dragon_source_catalog.yaml'
        ).is_file():
            errors.extend(validate_external_dragons(root))
        _, data = registry(root, 'character')
        catalog = load_yaml(inside(root, BINDINGS))
        ids = {entry['id'] for entry in data['assets']}
        extras = set(catalog.get('subjects', {})) - ids
        if extras:
            errors.append('Unregistered rig bindings: ' + ', '.join(sorted(extras)))
        for item in data['assets']:
            try:
                resolve_subject_rig(root, item['id'])
            except (ValueError, KeyError, OSError) as exc:
                errors.append(str(exc))
    except (ValueError, KeyError, OSError) as exc:
        errors.append(str(exc))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['list', 'resolve', 'validate'])
    parser.add_argument('--subject')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    try:
        if args.command == 'validate':
            result = validate_subject_bindings(root)
        elif args.command == 'resolve':
            if not args.subject:
                parser.error('resolve requires --subject')
            result = resolve_subject_rig(root, args.subject)
        else:
            result = list_subject_rigs(root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if args.command == 'validate' and result else 0
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
