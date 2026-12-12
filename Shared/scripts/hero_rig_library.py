"""Shared detailed Hero armature library: validate, build, instantiate, verify."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from asset_lib import inside, load_yaml, registry


CATALOG = 'Shared/assets/rigs/hero_body_types.yaml'
MANIFEST = 'Shared/assets/rigs/library/library_manifest.json'
BUILD_SCRIPT = 'Shared/scripts/build_hero_rig_template.py'
INSTANTIATE_SCRIPT = 'Shared/scripts/instantiate_hero_rig.py'
VERIFY_SCRIPT = 'Shared/scripts/verify_hero_rig_templates.py'
DEFAULT_VERIFY_OUTPUT = 'Shared/outputs/drafts/hero_rig_library/verification.json'
ALLOWED_TOPOLOGIES = {'humanoid', 'hexapodal_dragon', 'quadrupedal_leviathan'}
ALLOWED_OPTIONAL = {'tail', 'ears', 'horns', 'head_fin', 'halo'}
ALLOWED_DISABLED_LIMBS = {'right_arm'}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_blender(explicit=None):
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None
    candidates = [
        Path(r'C:/Program Files/Blender Foundation/Blender 4.5/blender.exe'),
        Path(shutil.which('blender') or ''),
    ]
    return next((path for path in candidates if path and path.is_file()), None)


def load_catalog(root):
    root = Path(root).resolve()
    data = load_yaml(inside(root, CATALOG))
    if data.get('schema_version') != 1:
        raise ValueError('Hero rig catalog requires schema_version 1')
    if not isinstance(data.get('body_types'), dict) or not data['body_types']:
        raise ValueError('Hero rig catalog requires body_types')
    if not isinstance(data.get('subjects'), dict) or not data['subjects']:
        raise ValueError('Hero rig catalog requires subjects')
    return data


def _registered_subjects(root):
    _, data = registry(Path(root), 'character')
    return {entry['id']: entry['path'] for entry in data['assets']}


def validate_catalog(root, *, require_templates=False):
    """Validate complete coverage and, optionally, generated binary/spec hashes."""
    root = Path(root).resolve()
    errors = []
    try:
        catalog = load_catalog(root)
        registered = _registered_subjects(root)
        body_types = catalog['body_types']
        assignments = catalog['subjects']
        extra_assignments = set(assignments) - set(registered)
        missing_assignments = set(registered) - set(assignments)
        if extra_assignments:
            errors.append('Assignments for unregistered subjects: ' + ', '.join(sorted(extra_assignments)))
        if missing_assignments:
            errors.append('Registered subjects without body type: ' + ', '.join(sorted(missing_assignments)))
        templates, specs = set(), set()
        for body_id, body in body_types.items():
            if body.get('topology') not in ALLOWED_TOPOLOGIES:
                errors.append(f'{body_id}: unsupported topology')
            for key in ('template_path', 'spec_path'):
                value = body.get(key)
                if not isinstance(value, str) or not value:
                    errors.append(f'{body_id}: missing {key}')
            if body.get('template_path') in templates:
                errors.append(f'{body_id}: duplicate shared template path')
            if body.get('spec_path') in specs:
                errors.append(f'{body_id}: duplicate rig spec path')
            templates.add(body.get('template_path'))
            specs.add(body.get('spec_path'))
            optional = set(body.get('optional_features', []))
            if optional - ALLOWED_OPTIONAL:
                errors.append(f'{body_id}: unknown optional features {sorted(optional - ALLOWED_OPTIONAL)}')
            shared = sorted(subject for subject, item in assignments.items() if item.get('body_type') == body_id)
            if not shared:
                errors.append(f'{body_id}: no assigned Hero; unused shared body type')
            if body.get('archetype') not in {'humanoid', 'winged_dragon', 'wingless_leviathan'}:
                errors.append(f'{body_id}: unknown archetype')
        used_types = set()
        for subject_id, assignment in assignments.items():
            body_id = assignment.get('body_type')
            used_types.add(body_id)
            if body_id not in body_types:
                errors.append(f'{subject_id}: unknown body type {body_id}')
                continue
            body = body_types[body_id]
            optional = set(assignment.get('optional_features', []))
            unknown = optional - set(body.get('optional_features', []))
            if unknown:
                errors.append(f'{subject_id}: optional channels not present in {body_id}: {sorted(unknown)}')
            disabled = set(assignment.get('disabled_limbs', []))
            if disabled - ALLOWED_DISABLED_LIMBS:
                errors.append(f'{subject_id}: unsupported disabled limb {sorted(disabled - ALLOWED_DISABLED_LIMBS)}')
            if disabled and body.get('topology') != 'humanoid':
                errors.append(f'{subject_id}: disabled human limb on nonhuman body type')
            if subject_id in registered:
                profile = load_yaml(inside(root, registered[subject_id]))
                anatomy = profile.get('anatomy') or {}
                plan = anatomy.get('body_plan', anatomy.get('type'))
                if plan and plan != body.get('topology'):
                    errors.append(f'{subject_id}: profile topology {plan} != rig topology {body.get("topology")}')
        if set(body_types) - used_types:
            errors.append('Unused body types: ' + ', '.join(sorted(set(body_types) - used_types)))
        if require_templates and not errors:
            manifest_path = inside(root, MANIFEST)
            if not manifest_path.is_file():
                errors.append('Rig library manifest is missing; run build')
            else:
                manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
                built = manifest.get('body_types', {})
                if manifest.get('catalog_path') != CATALOG or manifest.get('catalog_sha256') != sha256(inside(root, CATALOG)):
                    errors.append('Rig manifest is stale against the body-type catalog')
                if manifest.get('library_version') != catalog.get('version'):
                    errors.append('Rig manifest library version differs from catalog')
                if set(built) != set(body_types):
                    errors.append('Rig manifest body types do not match catalog')
                for body_id, body in body_types.items():
                    item = built.get(body_id, {})
                    template = inside(root, body['template_path'])
                    spec = inside(root, body['spec_path'])
                    if not template.is_file() or sha256(template) != item.get('template_sha256'):
                        errors.append(f'{body_id}: shared template missing or changed')
                    if not spec.is_file() or sha256(spec) != item.get('spec_sha256'):
                        errors.append(f'{body_id}: rig spec missing or changed')
                    elif spec.is_file():
                        spec_data = json.loads(spec.read_text(encoding='utf-8'))
                        if spec_data.get('body_type_id') != body_id:
                            errors.append(f'{body_id}: rig spec body type mismatch')
                        if spec_data.get('template_path') != body['template_path']:
                            errors.append(f'{body_id}: rig spec template path mismatch')
                        if spec_data.get('bone_count') != item.get('bone_count'):
                            errors.append(f'{body_id}: rig spec bone count mismatch')
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        errors.append(str(exc))
    return errors


def list_library(root):
    catalog = load_catalog(root)
    manifest_path = inside(Path(root), MANIFEST)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.is_file() else {}
    result = []
    for body_id, body in catalog['body_types'].items():
        built = manifest.get('body_types', {}).get(body_id, {})
        result.append({
            'body_type_id': body_id,
            'label': body.get('label'),
            'archetype': body.get('archetype'),
            'topology': body.get('topology'),
            'template_path': body.get('template_path'),
            'template_built': bool(built),
            'bone_count': built.get('bone_count'),
            'deform_bone_count': built.get('deform_bone_count'),
            'control_bone_count': built.get('control_bone_count'),
            'rig_schema_version': built.get('rig_schema_version'),
            'detail_level': built.get('detail_level'),
            'species_id': built.get('species_id'),
            'anatomy_signature': built.get('anatomy_signature'),
            'proxy_objects': built.get('proxy_objects', []),
            'subjects': sorted(
                subject for subject, assignment in catalog['subjects'].items()
                if assignment.get('body_type') == body_id
            ),
        })
    return result


def resolve_subject(root, subject_id):
    root = Path(root).resolve()
    catalog = load_catalog(root)
    registered = _registered_subjects(root)
    if subject_id not in registered:
        raise ValueError('Unregistered subject: ' + subject_id)
    if subject_id not in catalog['subjects']:
        raise ValueError('Subject has no detailed body type: ' + subject_id)
    assignment = dict(catalog['subjects'][subject_id])
    body = dict(catalog['body_types'][assignment['body_type']])
    body.pop('params', None)
    profile = load_yaml(inside(root, registered[subject_id]))
    result = {
        'schema_version': 1,
        'library_version': catalog['version'],
        'status': catalog['status'],
        'subject_id': subject_id,
        'subject_name': profile.get('name', subject_id),
        'assignment': assignment,
        'body_type_id': assignment['body_type'],
        'body_type': body,
        'optional_features': assignment.get('optional_features', []),
        'disabled_limbs': assignment.get('disabled_limbs', []),
        'catalog_path': CATALOG,
        'catalog_sha256': sha256(inside(root, CATALOG)),
    }
    manifest_path = inside(root, MANIFEST)
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        result['built'] = manifest.get('body_types', {}).get(assignment['body_type'])
    else:
        result['built'] = None
    return result


def _run_blender(blender, script, config_path, *, timeout=240):
    run = subprocess.run([
        str(blender), '--enable-autoexec', '--background', '--python-exit-code', '1',
        '--factory-startup', '--python',
        str(script), '--', str(config_path),
    ], capture_output=True, timeout=timeout, check=False)
    return run


def build_library(root, *, blender=None, force=False, body_types=None):
    root = Path(root).resolve()
    errors = validate_catalog(root, require_templates=False)
    if errors:
        raise ValueError('; '.join(errors))
    blender = find_blender(blender)
    if not blender:
        raise ValueError('Blender executable not found; pass --blender')
    catalog = load_catalog(root)
    selected = set(body_types or catalog['body_types'])
    unknown = selected - set(catalog['body_types'])
    if unknown:
        raise ValueError('Unknown body type(s): ' + ', '.join(sorted(unknown)))
    if not selected:
        raise ValueError('At least one body type is required')
    output_dir = inside(root, 'Shared/assets/rigs/library')
    build_dir = inside(root, 'Shared/outputs/drafts/hero_rig_library/build_configs')
    output_dir.mkdir(parents=True, exist_ok=True)
    build_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for body_id, body in catalog['body_types'].items():
        if body_id not in selected:
            continue
        template = inside(root, body['template_path'])
        spec = inside(root, body['spec_path'])
        if (template.exists() or spec.exists()) and not force:
            raise FileExistsError(f'{body_id}: generated rig exists; pass --force to rebuild')
        config = {
            'schema_version': 1,
            'root': str(root),
            'body_type_id': body_id,
            'label': body['label'],
            'archetype': body['archetype'],
            'topology': body['topology'],
            'source_body': body.get('source_body'),
            'params': body['params'],
            'core_features': body.get('core_features', []),
            'optional_features': body.get('optional_features', []),
            'output_template': str(template),
            'output_spec': str(spec),
        }
        config_path = build_dir / (body_id + '.json')
        config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
        run = _run_blender(blender, root / BUILD_SCRIPT, config_path)
        log_path = build_dir / (body_id + '.log')
        log_path.write_bytes(run.stdout + run.stderr)
        if run.returncode or not template.is_file() or not spec.is_file():
            raise ValueError(f'{body_id}: Blender build failed; see {log_path}')
        results[body_id] = json.loads(spec.read_text(encoding='utf-8'))
    manifest_path = inside(root, MANIFEST)
    previous = {}
    if manifest_path.is_file():
        previous = json.loads(manifest_path.read_text(encoding='utf-8')).get('body_types', {})
    built = dict(previous)
    for body_id in sorted(selected):
        body = catalog['body_types'][body_id]
        template = inside(root, body['template_path'])
        spec = inside(root, body['spec_path'])
        spec_data = json.loads(spec.read_text(encoding='utf-8'))
        built[body_id] = {
            'template_path': body['template_path'],
            'template_sha256': sha256(template),
            'spec_path': body['spec_path'],
            'spec_sha256': sha256(spec),
            'bone_count': spec_data['bone_count'],
            'deform_bone_count': spec_data['deform_bone_count'],
            'control_bone_count': spec_data['control_bone_count'],
            'rig_schema_version': spec_data.get('rig_schema_version'),
            'detail_level': spec_data.get('detail_level'),
            'species_id': spec_data.get('species_id'),
            'anatomy_signature': spec_data.get('anatomy_signature'),
            'required_bones': spec_data['required_bones'],
            'proxy_objects': spec_data['proxy_objects'],
            'blender_version': spec_data['blender_version'],
        }
    manifest = {
        'schema_version': 1,
        'library_version': catalog['version'],
        'status': catalog['status'],
        'catalog_path': CATALOG,
        'catalog_sha256': sha256(inside(root, CATALOG)),
        'body_types': built,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest


def instantiate_subject(root, subject_id, output, *, blender=None, pose=None, force=False):
    root = Path(root).resolve()
    errors = validate_catalog(root, require_templates=True)
    if errors:
        raise ValueError('; '.join(errors))
    output = Path(output)
    if not output.is_absolute():
        output = root / output
    if output.exists() and not force:
        raise FileExistsError('Refusing to overwrite existing instance: ' + str(output))
    resolved = resolve_subject(root, subject_id)
    template = inside(root, resolved['body_type']['template_path'])
    config = {
        'schema_version': 1,
        'root': str(root),
        'subject': resolved,
        'input_template': str(template),
        'output': str(output),
        'pose': pose,
        'force': force,
    }
    config_dir = inside(root, 'Shared/outputs/drafts/hero_rig_library/instantiate_configs')
    config_dir.mkdir(parents=True, exist_ok=True)
    # Concurrent shots of one Hero must never consume one another's pose.
    run_key = subject_id + '-' + hashlib.sha256(str(output.resolve()).encode()).hexdigest()[:16]
    config_path = config_dir / (run_key + '.json')
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
    blender = find_blender(blender)
    if not blender:
        raise ValueError('Blender executable not found; pass --blender')
    run = _run_blender(blender, root / INSTANTIATE_SCRIPT, config_path)
    log_path = config_dir / (run_key + '.log')
    log_path.write_bytes(run.stdout + run.stderr)
    if run.returncode or not output.is_file():
        raise ValueError(f'Blender instantiation failed; see {log_path}')
    import pose_retarget
    audit = pose_retarget.verify_instance(output, resolved)
    if audit['pose_sha256'] != pose_retarget.digest(pose):
        raise ValueError('Solver returned a different pose than requested')
    return {
        'subject_id': subject_id,
        'subject_name': resolved['subject_name'],
        'body_type_id': resolved['body_type_id'],
        'output': output.relative_to(root).as_posix() if output.is_relative_to(root) else str(output),
        'sha256': sha256(output),
        'instance_manifest': (
            output.with_suffix('.instance.json').relative_to(root).as_posix()
            if output.is_relative_to(root) else str(output.with_suffix('.instance.json'))
        ),
        'optional_features': resolved['optional_features'],
        'disabled_limbs': resolved['disabled_limbs'],
    }


def verify_templates(root, *, blender=None, output=None):
    root = Path(root).resolve()
    errors = validate_catalog(root, require_templates=True)
    if errors:
        raise ValueError('; '.join(errors))
    blender = find_blender(blender)
    if not blender:
        raise ValueError('Blender executable not found; pass --blender')
    output = Path(output) if output else inside(root, DEFAULT_VERIFY_OUTPUT)
    if not output.is_absolute():
        output = root / output
    output.parent.mkdir(parents=True, exist_ok=True)
    catalog = load_catalog(root)
    templates = [
        {
            'body_type_id': body_id,
            'label': body['label'],
            'template_path': body['template_path'],
            'spec_path': body['spec_path'],
            'topology': body['topology'],
            'archetype': body['archetype'],
        }
        for body_id, body in catalog['body_types'].items()
    ]
    parts_dir = inside(root, 'Shared/outputs/drafts/hero_rig_library/verification_parts')
    aggregate_log_path = inside(root, 'Shared/outputs/drafts/hero_rig_library/verification.log')
    parts_dir.mkdir(parents=True, exist_ok=True)
    results = []
    aggregate_log = bytearray()
    for template_record in templates:
        body_id = template_record['body_type_id']
        result_path = parts_dir / (body_id + '.json')
        config_path = parts_dir / (body_id + '.config.json')
        if result_path.exists():
            result_path.unlink()
        config_path.write_text(json.dumps({
            'root': str(root),
            'output': str(result_path),
            'template': template_record,
        }, ensure_ascii=False, indent=2), encoding='utf-8')
        template_path = root / template_record['template_path']
        run = subprocess.run([
            str(blender), '--enable-autoexec', '--background', '--python-exit-code', '1',
            str(template_path), '--python',
            str(root / VERIFY_SCRIPT), '--', str(config_path),
        ], capture_output=True, timeout=180, check=False)
        log_path = parts_dir / (body_id + '.log')
        log_path.write_bytes(run.stdout + run.stderr)
        aggregate_log.extend(run.stdout)
        aggregate_log.extend(run.stderr)
        if run.returncode or not result_path.is_file():
            aggregate_log_path.write_bytes(aggregate_log)
            raise ValueError(f'{body_id}: Blender rig verification failed; see {log_path}')
        results.append(json.loads(result_path.read_text(encoding='utf-8')))
    assignments = catalog['subjects']
    assigned_targets = {item['body_type'] for item in assignments.values()}
    expected_targets = {item['body_type_id'] for item in templates}
    if assigned_targets != expected_targets:
        raise ValueError('Subject body-type coverage does not match built templates')
    result = {
        'schema_version': 1,
        'status': 'candidate_unapproved',
        'blender_version': results[0]['blender_version'] if results else None,
        'template_count': len(results),
        'registered_subject_count': len(assignments),
        'all_templates_verified': all(item['verified'] for item in results),
        'templates': results,
        'subject_assignments': assignments,
        'limitations': [
            'Verification proves loadable bone hierarchies, default-disabled IK and pose matrix changes.',
            'It does not approve anatomy, identity fit, skin weights, contact, balance or visual quality.',
        ],
    }
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    aggregate_log_path.write_bytes(aggregate_log)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['list', 'resolve', 'validate', 'build', 'instantiate', 'verify'])
    parser.add_argument('--subject')
    parser.add_argument('--output')
    parser.add_argument('--pose')
    parser.add_argument('--blender')
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--body-type', action='append', help='Build only selected body type; repeatable')
    parser.add_argument('--allow-unbuilt', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    try:
        if args.command == 'list':
            result = list_library(root)
        elif args.command == 'resolve':
            if not args.subject:
                parser.error('resolve requires --subject')
            result = resolve_subject(root, args.subject)
        elif args.command == 'validate':
            result = validate_catalog(root, require_templates=not args.allow_unbuilt)
        elif args.command == 'build':
            result = build_library(
                root,
                blender=args.blender,
                force=args.force,
                body_types=args.body_type,
            )
        elif args.command == 'instantiate':
            if not args.subject or not args.output:
                parser.error('instantiate requires --subject and --output')
            pose = None
            if args.pose:
                pose = json.loads(inside(root, args.pose).read_text(encoding='utf-8'))
            result = instantiate_subject(
                root, args.subject, args.output, blender=args.blender, pose=pose, force=args.force
            )
        else:
            result = verify_templates(root, blender=args.blender, output=args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if args.command == 'validate' and result else 0
    except (ValueError, KeyError, OSError, FileExistsError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
