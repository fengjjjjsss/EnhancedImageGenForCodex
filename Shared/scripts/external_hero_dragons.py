"""Build and validate dedicated structural Hero dragons from licensed external sources."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from asset_lib import inside, load_yaml
from hero_rig_library import find_blender


SOURCE_CATALOG = 'Shared/assets/rigs/external/dragon_source_catalog.yaml'
OUTPUT_ROOT = 'Shared/assets/rigs/external_hero_dragons'
MANIFEST = OUTPUT_ROOT + '/manifest.json'
BUILD_SCRIPT = 'Shared/scripts/build_external_dragon_base.py'
VERIFY_SCRIPT = 'Shared/scripts/verify_external_dragon_base.py'
WORK_DIR = 'Shared/outputs/drafts/external_hero_dragons'
ALLOWED_LICENSES = {'CC0-1.0', 'CC-BY-4.0', 'CC-BY-SA-4.0'}
TARGET_EXTENTS = {
    'velkhana': 8.0,
    'fatalis': 10.0,
    'primordial_malzeno': 8.5,
    'ruiner_nergigante': 8.0,
    'mizutsune_wilds': 7.5,
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_catalog(root):
    root = Path(root).resolve()
    catalog = load_yaml(inside(root, SOURCE_CATALOG))
    if catalog.get('schema_version') != 1:
        raise ValueError('Dragon source catalog requires schema_version 1')
    sources = catalog.get('sources', {})
    assignments = catalog.get('assignments', {})
    if not sources or not assignments:
        raise ValueError('Dragon source catalog requires sources and assignments')
    return catalog


def validate_catalog(root):
    errors = []
    root = Path(root).resolve()
    try:
        catalog = load_catalog(root)
        if set(catalog['assignments']) != set(TARGET_EXTENTS):
            errors.append('External dragon assignments do not cover the five dragon Heroes')
        for source_id, source in catalog['sources'].items():
            if source.get('license') not in ALLOWED_LICENSES:
                errors.append(source_id + ': disallowed or unreviewed license')
            if not source.get('source_url') or not source.get('author'):
                errors.append(source_id + ': missing source URL or author')
            if source.get('license') != 'CC0-1.0' and not source.get('required_attribution'):
                errors.append(source_id + ': attribution text is required')
            model = inside(root, source['model_path'])
            if not model.is_file():
                errors.append(source_id + ': source model is missing')
            if source['model_path'].lower().endswith('.gltf'):
                bin_path = model.with_suffix('.bin')
                if not bin_path.is_file():
                    errors.append(source_id + ': glTF BIN file is missing')
        for subject_id, assignment in catalog['assignments'].items():
            if assignment.get('source_id') not in catalog['sources']:
                errors.append(subject_id + ': unknown source assignment')
        source_ids = [item['source_id'] for item in catalog['assignments'].values()]
        if len(source_ids) != len(set(source_ids)):
            errors.append('Each external Hero dragon must use a distinct source/skeleton')
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        errors.append(str(exc))
    return errors


def build_all(root, *, blender=None, force=False):
    root = Path(root).resolve()
    errors = validate_catalog(root)
    if errors:
        raise ValueError('; '.join(errors))
    blender = find_blender(blender)
    if not blender:
        raise ValueError('Blender executable not found')
    catalog = load_catalog(root)
    output_root = inside(root, OUTPUT_ROOT)
    work = inside(root, WORK_DIR)
    configs = work / 'configs'
    logs = work / 'logs'
    output_root.mkdir(parents=True, exist_ok=True)
    configs.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    records = {}
    for subject_id, assignment in catalog['assignments'].items():
        source_id = assignment['source_id']
        source = catalog['sources'][source_id]
        output = output_root / (subject_id + '.blend')
        spec_path = output_root / (subject_id + '.json')
        if (output.exists() or spec_path.exists()) and not force:
            raise FileExistsError(subject_id + ': external dragon base exists; pass --force')
        config = {
            'schema_version': 1,
            'subject_id': subject_id,
            'label': subject_id,
            'source_id': source_id,
            'source_path': str(inside(root, source['model_path'])),
            'source_url': source['source_url'],
            'author': source['author'],
            'license': source['license'],
            'license_url': source['license_url'],
            'required_attribution': source.get('required_attribution'),
            'wings': int(source['wings']),
            'target_extent': TARGET_EXTENTS[subject_id],
            'output': str(output),
            'spec': str(spec_path),
        }
        config_path = configs / (subject_id + '.json')
        config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
        run = subprocess.run([
            str(blender), '--enable-autoexec', '--background', '--factory-startup',
            '--python', str(inside(root, BUILD_SCRIPT)), '--', str(config_path),
        ], cwd=root, capture_output=True, timeout=300, check=False)
        log_path = logs / (subject_id + '.log')
        log_path.write_bytes(run.stdout + run.stderr)
        if run.returncode or not output.is_file() or not spec_path.is_file():
            raise ValueError(subject_id + ': external dragon normalization failed; see ' + str(log_path))
        spec = json.loads(spec_path.read_text(encoding='utf-8'))
        records[subject_id] = {
            'subject_id': subject_id,
            'source_id': source_id,
            'source_path': source['model_path'],
            'source_sha256': sha256(inside(root, source['model_path'])),
            'license': source['license'],
            'license_url': source['license_url'],
            'required_attribution': source.get('required_attribution'),
            'output_path': output.relative_to(root).as_posix(),
            'output_sha256': sha256(output),
            'spec_path': spec_path.relative_to(root).as_posix(),
            'spec_sha256': sha256(spec_path),
            'bone_count': spec['original_bone_count'],
            'body_mesh_count': len(spec['body_meshes']),
            'actions': spec['actions'],
            'locomotor_limb_count': spec['locomotor_limb_count'],
            'wings': spec['wings'],
            'layers': spec['layers'],
        }
    manifest = {
        'schema_version': 1,
        'version': catalog['version'],
        'status': 'candidate_unapproved',
        'catalog_path': SOURCE_CATALOG,
        'catalog_sha256': sha256(inside(root, SOURCE_CATALOG)),
        'selection_rule': catalog['selection_rule'],
        'hero_count': len(records),
        'distinct_source_skeleton_count': len({item['source_id'] for item in records.values()}),
        'dragons': records,
    }
    manifest_path = inside(root, MANIFEST)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest


def validate_built(root):
    errors = validate_catalog(root)
    if errors:
        return errors
    root = Path(root).resolve()
    catalog = load_catalog(root)
    manifest_path = inside(root, MANIFEST)
    if not manifest_path.is_file():
        return ['External Hero dragon manifest is missing']
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if manifest.get('catalog_sha256') != sha256(inside(root, SOURCE_CATALOG)):
            errors.append('External Hero dragon manifest is stale against source catalog')
        if manifest.get('hero_count') != len(catalog['assignments']):
            errors.append('External Hero dragon count mismatch')
        built = manifest.get('dragons', {})
        for subject_id, assignment in catalog['assignments'].items():
            record = built.get(subject_id, {})
            output = inside(root, record.get('output_path', ''))
            spec_path = inside(root, record.get('spec_path', ''))
            if not output.is_file() or sha256(output) != record.get('output_sha256'):
                errors.append(subject_id + ': normalized blend missing or changed')
            if not spec_path.is_file() or sha256(spec_path) != record.get('spec_sha256'):
                errors.append(subject_id + ': normalized spec missing or changed')
            if record.get('source_id') != assignment['source_id']:
                errors.append(subject_id + ': source assignment drift')
            if record.get('license') != catalog['sources'][record.get('source_id')]['license']:
                errors.append(subject_id + ': license mismatch')
        if len({item.get('source_id') for item in built.values()}) != 5:
            errors.append('Expected five distinct source skeletons')
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        errors.append(str(exc))
    return errors


def list_built(root):
    root = Path(root).resolve()
    manifest_path = inside(root, MANIFEST)
    if not manifest_path.is_file():
        return []
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    return [
        {
            'subject_id': subject_id,
            'source_id': item['source_id'],
            'license': item['license'],
            'bone_count': item['bone_count'],
            'body_mesh_count': item['body_mesh_count'],
            'locomotor_limb_count': item['locomotor_limb_count'],
            'wings': item['wings'],
            'actions': item['actions'],
            'output_path': item['output_path'],
        }
        for subject_id, item in manifest['dragons'].items()
    ]


def resolve_subject(root, subject_id):
    root = Path(root).resolve()
    errors = validate_built(root)
    if errors:
        raise ValueError('; '.join(errors))
    manifest = json.loads(inside(root, MANIFEST).read_text(encoding='utf-8'))
    if subject_id not in manifest['dragons']:
        raise ValueError('Unknown external Hero dragon: ' + subject_id)
    result = dict(manifest['dragons'][subject_id])
    result['status'] = 'candidate_unapproved'
    return result


def verify_all(root, *, blender=None):
    root = Path(root).resolve()
    errors = validate_built(root)
    if errors:
        raise ValueError('; '.join(errors))
    blender = find_blender(blender)
    if not blender:
        raise ValueError('Blender executable not found')
    manifest = json.loads(inside(root, MANIFEST).read_text(encoding='utf-8'))
    parts = inside(root, WORK_DIR + '/verification/parts')
    parts.mkdir(parents=True, exist_ok=True)
    records = []
    aggregate = bytearray()
    for subject_id, item in manifest['dragons'].items():
        blend = inside(root, item['output_path'])
        result_path = parts / (subject_id + '.json')
        config_path = parts / (subject_id + '.config.json')
        if result_path.exists():
            result_path.unlink()
        config_path.write_text(json.dumps({
            'subject_id': subject_id,
            'wings': item['wings'],
            'output': str(result_path),
        }, ensure_ascii=False, indent=2), encoding='utf-8')
        run = subprocess.run([
            str(blender), '--background', str(blend),
            '--python', str(inside(root, VERIFY_SCRIPT)), '--', str(config_path),
        ], cwd=root, capture_output=True, timeout=240, check=False)
        log_path = parts / (subject_id + '.log')
        log_path.write_bytes(run.stdout + run.stderr)
        aggregate.extend(run.stdout)
        aggregate.extend(run.stderr)
        if run.returncode or not result_path.is_file():
            raise ValueError(subject_id + ': external dragon verification failed; see ' + str(log_path))
        records.append(json.loads(result_path.read_text(encoding='utf-8')))
    result = {
        'schema_version': 1,
        'status': 'candidate_unapproved',
        'blender_version': records[0]['blender_version'] if records else None,
        'verified_count': len(records),
        'all_verified': all(item['verified'] for item in records),
        'distinct_skeleton_count': len({item['bone_signature'] for item in records}),
        'records': records,
        'limitations': [
            'Verification proves normalized layers and pose response, not species anatomy approval.',
            'Source meshes retain original topology and visual quality.',
        ],
    }
    result_path = inside(root, 'Shared/tests/results/external_hero_dragons.json')
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (inside(root, WORK_DIR) / 'verification.log').write_bytes(aggregate)
    return result


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build', 'validate', 'list', 'resolve', 'verify'])
    parser.add_argument('--subject')
    parser.add_argument('--blender')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    try:
        if args.command == 'build':
            result = build_all(root, blender=args.blender, force=args.force)
        elif args.command == 'validate':
            result = validate_built(root)
        elif args.command == 'resolve':
            if not args.subject:
                parser.error('resolve requires --subject')
            result = resolve_subject(root, args.subject)
        elif args.command == 'verify':
            result = verify_all(root, blender=args.blender)
        else:
            result = list_built(root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if args.command == 'validate' and result else 0
    except (ValueError, KeyError, OSError, FileExistsError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
