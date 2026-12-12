"""Build and validate the RIG / BODY / IDENTITY three-layer model library."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from asset_lib import inside, load_yaml
from hero_rig_library import find_blender


CATALOG = 'Shared/assets/rigs/three_layer/catalog.yaml'
MANIFEST = 'Shared/assets/rigs/three_layer/manifest.json'
BUILD_HUMANS = 'Shared/scripts/build_three_layer_human_bases.py'
BUILD_DRAGONS = 'Shared/scripts/build_three_layer_dragon_bases.py'
VERIFY_BASE = 'Shared/scripts/verify_three_layer_base.py'
WORK_DIR = 'Shared/outputs/drafts/three_layer_rigs'
BLENDER_RESOURCE_ROOT = '.cache/blender_user'
MPFB_EXTENSION = '.cache/blender_user/extensions/blender_org/mpfb'
THREE_LAYER_DRAGON_ALIASES = {
    'dragon_velkhana_malzeno_v1': 'dragon_slender_winged_v1',
    'dragon_fatalis_v1': 'dragon_slender_winged_v1',
    'dragon_nergigante_v1': 'dragon_heavy_winged_v1',
    'dragon_mizutsune_v1': 'dragon_wingless_leviathan_v1',
}


def three_layer_body_type_id(body_type_id):
    """Map fine_v3 species rig ids to existing optional three-layer bases."""
    if body_type_id == 'humanoid_makoto_yuki_v1':
        return 'humanoid_young_slim_masculine_v1'
    return THREE_LAYER_DRAGON_ALIASES.get(body_type_id, body_type_id)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def blender_environment(root):
    resources = inside(Path(root), BLENDER_RESOURCE_ROOT)
    env = os.environ.copy()
    env['BLENDER_USER_RESOURCES'] = str(resources)
    env['BLENDER_USER_EXTENSIONS'] = str(resources / 'extensions')
    return env


def ensure_mpfb(root, blender):
    extension = inside(Path(root), MPFB_EXTENSION)
    if extension.is_dir():
        return extension
    env = blender_environment(root)
    (Path(env['BLENDER_USER_EXTENSIONS'])).mkdir(parents=True, exist_ok=True)
    run = subprocess.run([
        str(blender), '--online-mode', '--command', 'extension',
        'install', 'mpfb', '-e', '--no-prefs',
    ], env=env, capture_output=True, text=True, encoding='utf-8', timeout=180, check=False)
    log = inside(Path(root), WORK_DIR) / 'mpfb_install.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text((run.stdout or '') + (run.stderr or ''), encoding='utf-8')
    if run.returncode or not extension.is_dir():
        raise ValueError('MPFB extension install failed; see ' + str(log))
    return extension


def load_catalog(root):
    root = Path(root).resolve()
    data = load_yaml(inside(root, CATALOG))
    if data.get('schema_version') != 1:
        raise ValueError('Three-layer catalog requires schema_version 1')
    if not isinstance(data.get('human_body_types'), dict) or not data['human_body_types']:
        raise ValueError('Three-layer catalog requires human_body_types')
    return data


def _source_manifest_version(root):
    path = inside(Path(root), MPFB_EXTENSION) / 'blender_manifest.toml'
    if not path.is_file():
        return None
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip().startswith('version ='):
            return line.split('=', 1)[1].strip().strip('"')
    return None


def build_humans(root, *, blender=None, force=False):
    root = Path(root).resolve()
    blender = find_blender(blender)
    if not blender:
        raise ValueError('Blender executable not found')
    ensure_mpfb(root, blender)
    catalog = load_catalog(root)
    work = inside(root, WORK_DIR)
    work.mkdir(parents=True, exist_ok=True)
    body_specs = []
    for body_id, body in catalog['human_body_types'].items():
        output = inside(root, body['output_path'])
        spec = inside(root, body['spec_path'])
        if not force and (output.exists() or spec.exists()):
            raise FileExistsError(body_id + ': three-layer base already exists; pass --force')
        body_specs.append({
            'id': body_id,
            'label': body['label'],
            'macros': body['macros'],
            'output': str(output),
            'spec': str(spec),
        })
    config = {
        'result': str(work / 'build_result.json'),
        'body_types': body_specs,
    }
    config_path = work / 'build_config.json'
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
    for body in body_specs:
        Path(body['output']).parent.mkdir(parents=True, exist_ok=True)
        Path(body['spec']).parent.mkdir(parents=True, exist_ok=True)
    run = subprocess.run([
        str(blender), '--enable-autoexec', '--background', '--factory-startup',
        '--python', str(inside(root, BUILD_HUMANS)), '--', str(config_path),
    ], cwd=root, env=blender_environment(root), capture_output=True, timeout=300, check=False)
    log = work / 'build_humans.log'
    log.write_bytes(run.stdout + run.stderr)
    result_path = Path(config['result'])
    if run.returncode or not result_path.is_file():
        raise ValueError('Three-layer human build failed; see ' + str(log))
    manifest = {
        'schema_version': 1,
        'library_version': catalog['version'],
        'status': 'candidate_unapproved',
        'layers': catalog['layers'],
        'source': {
            **catalog['sources']['human_base'],
            'installed_extension_version': _source_manifest_version(root),
            'extension_path': MPFB_EXTENSION,
        },
        'human_bases': {},
        'dragon_bases': {
            body_id: body
            for body_id, body in catalog.get('dragon_body_types', {}).items()
        },
        'catalog_path': CATALOG,
        'catalog_sha256': sha256(inside(root, CATALOG)),
        'subject_bindings': {
            subject_id: {
                'body_type_id': assignment['body_type'],
                'optional_features': assignment.get('optional_features', []),
                'disabled_limbs': assignment.get('disabled_limbs', []),
                'identity_status': 'anchors_ready_cosmetics_pending',
            }
            for subject_id, assignment in load_yaml(
                inside(root, 'Shared/assets/rigs/hero_body_types.yaml')
            )['subjects'].items()
        },
    }
    manifest_path = inside(root, MANIFEST)
    if manifest_path.is_file():
        previous = json.loads(manifest_path.read_text(encoding='utf-8'))
        if previous.get('catalog_sha256') == manifest['catalog_sha256']:
            manifest['dragon_bases'] = previous.get('dragon_bases', manifest['dragon_bases'])
            if previous.get('dragon_source'):
                manifest['dragon_source'] = previous['dragon_source']
    for body_id, body in catalog['human_body_types'].items():
        output = inside(root, body['output_path'])
        spec_path = inside(root, body['spec_path'])
        spec_data = json.loads(spec_path.read_text(encoding='utf-8'))
        manifest['human_bases'][body_id] = {
            'label': body['label'],
            'output_path': body['output_path'],
            'output_sha256': sha256(output),
            'spec_path': body['spec_path'],
            'spec_sha256': sha256(spec_path),
            'body_vertices': spec_data['body_vertices'],
            'body_polygons': spec_data['body_polygons'],
            'body_dimensions': spec_data['body_dimensions'],
            'rig_bones': spec_data['rig_bones'],
            'layers': spec_data['layers'],
        }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest


def build_dragons(root, *, blender=None, force=False):
    root = Path(root).resolve()
    blender = find_blender(blender)
    if not blender:
        raise ValueError('Blender executable not found')
    catalog = load_catalog(root)
    source = inside(root, catalog['sources']['dragon_base']['source_blend'])
    if not source.is_file():
        raise ValueError('Imported Blender Studio dragon source is missing')
    work = inside(root, WORK_DIR)
    work.mkdir(parents=True, exist_ok=True)
    build_types = []
    for body_id, body in catalog.get('dragon_body_types', {}).items():
        if body.get('status'):
            continue
        output = inside(root, body['output_path'])
        spec = inside(root, body['spec_path'])
        if not force and (output.exists() or spec.exists()):
            raise FileExistsError(body_id + ': three-layer dragon base exists; pass --force')
        output.parent.mkdir(parents=True, exist_ok=True)
        spec.parent.mkdir(parents=True, exist_ok=True)
        build_types.append({
            'id': body_id,
            'label': body['label'],
            'scale': body['scale'],
            'wingless': bool(body.get('wingless')),
            'output': str(output),
            'spec': str(spec),
        })
    config = {
        'source_blend': str(source),
        'result': str(work / 'dragon_build_result.json'),
        'body_types': build_types,
    }
    config_path = work / 'dragon_build_config.json'
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
    run = subprocess.run([
        str(blender), '--enable-autoexec', '--background', '--factory-startup',
        '--python', str(inside(root, BUILD_DRAGONS)), '--', str(config_path),
    ], cwd=root, capture_output=True, timeout=300, check=False)
    log = work / 'build_dragons.log'
    log.write_bytes(run.stdout + run.stderr)
    if run.returncode or not Path(config['result']).is_file():
        raise ValueError('Three-layer dragon build failed; see ' + str(log))
    manifest_path = inside(root, MANIFEST)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.is_file() else {}
    manifest.update({
        'schema_version': 1,
        'library_version': catalog['version'],
        'status': 'candidate_unapproved',
        'layers': catalog['layers'],
        'catalog_path': CATALOG,
        'catalog_sha256': sha256(inside(root, CATALOG)),
    })
    manifest.setdefault('human_bases', {})
    if not manifest.get('subject_bindings'):
        manifest['subject_bindings'] = {
            subject_id: {
                'body_type_id': assignment['body_type'],
                'optional_features': assignment.get('optional_features', []),
                'disabled_limbs': assignment.get('disabled_limbs', []),
                'identity_status': 'anchors_ready_cosmetics_pending',
            }
            for subject_id, assignment in load_yaml(
                inside(root, 'Shared/assets/rigs/hero_body_types.yaml')
            )['subjects'].items()
        }
    manifest.setdefault('source', {
        'generator': catalog['sources']['human_base']['generator'],
        'addon_license': catalog['sources']['human_base']['addon_license'],
        'core_asset_license': catalog['sources']['human_base']['core_asset_license'],
    })
    manifest['dragon_source'] = {
        **catalog['sources']['dragon_base'],
        'source_blend_sha256': sha256(source),
        'source_blend_bytes': source.stat().st_size,
    }
    manifest['dragon_bases'] = {}
    for body_id, body in catalog.get('dragon_body_types', {}).items():
        if body.get('status'):
            manifest['dragon_bases'][body_id] = {
                'label': body['label'],
                'status': body['status'],
            }
            continue
        output = inside(root, body['output_path'])
        spec_path = inside(root, body['spec_path'])
        spec_data = json.loads(spec_path.read_text(encoding='utf-8'))
        manifest['dragon_bases'][body_id] = {
            'label': body['label'],
            'output_path': body['output_path'],
            'output_sha256': sha256(output),
            'spec_path': body['spec_path'],
            'spec_sha256': sha256(spec_path),
            'rig_bones': spec_data['rig_bones'],
            'layers': spec_data['layers'],
        }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest


def validate_library(root, *, require_built=True):
    root = Path(root).resolve()
    errors = []
    try:
        catalog = load_catalog(root)
        hero_catalog = load_yaml(inside(root, 'Shared/assets/rigs/hero_body_types.yaml'))
        expected_human_types = {
            three_layer_body_type_id(body_id) for body_id, body in hero_catalog['body_types'].items()
            if body['topology'] == 'humanoid'
        }
        if set(catalog['human_body_types']) != expected_human_types:
            errors.append('Three-layer human types do not match shared Hero body types')
        for subject_id, assignment in hero_catalog['subjects'].items():
            body_type_id = three_layer_body_type_id(assignment['body_type'])
            if body_type_id not in catalog['human_body_types'] and body_type_id not in catalog.get('dragon_body_types', {}):
                errors.append(subject_id + ': no three-layer body type')
        manifest_path = inside(root, MANIFEST)
        if require_built and not manifest_path.is_file():
            errors.append('Three-layer manifest is missing; run build-humans')
        elif manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            if manifest.get('catalog_sha256') != sha256(inside(root, CATALOG)):
                errors.append('Three-layer manifest is stale against catalog')
            if set(manifest.get('subject_bindings', {})) != set(hero_catalog['subjects']):
                errors.append('Three-layer manifest subject mappings are incomplete')
            built = manifest.get('human_bases', {})
            if set(built) != set(catalog['human_body_types']):
                errors.append('Three-layer manifest human bases do not match catalog')
            for body_id, body in catalog['human_body_types'].items():
                item = built.get(body_id, {})
                output = inside(root, body['output_path'])
                spec_path = inside(root, body['spec_path'])
                if not output.is_file() or sha256(output) != item.get('output_sha256'):
                    errors.append(body_id + ': body/rig file missing or changed')
                if not spec_path.is_file() or sha256(spec_path) != item.get('spec_sha256'):
                    errors.append(body_id + ': spec missing or changed')
                elif spec_path.is_file():
                    spec = json.loads(spec_path.read_text(encoding='utf-8'))
                    if spec.get('body_type_id') != body_id:
                        errors.append(body_id + ': spec body type mismatch')
                    layers = spec.get('layers', {})
                    if set(layers) != {'L1_RIG', 'L2_BODY', 'L3_IDENTITY'}:
                        errors.append(body_id + ': incomplete three-layer spec')
                    if not spec.get('contract', {}).get('identity_must_not_join_body'):
                        errors.append(body_id + ': missing body/identity separation contract')
                    anchors = set(spec.get('layers', {}).get('L3_IDENTITY', []))
                    for subject_id, assignment in hero_catalog['subjects'].items():
                        if three_layer_body_type_id(assignment['body_type']) != body_id:
                            continue
                        for feature in assignment.get('optional_features', []):
                            token = 'ID_' + feature.upper() + '_'
                            if not any(anchor.startswith(token) for anchor in anchors):
                                errors.append(subject_id + ': identity anchor missing for ' + feature)
            dragon_built = manifest.get('dragon_bases', {})
            for body_id, body in catalog.get('dragon_body_types', {}).items():
                if body.get('status'):
                    continue
                item = dragon_built.get(body_id, {})
                output = inside(root, body['output_path'])
                spec_path = inside(root, body['spec_path'])
                if not output.is_file() or sha256(output) != item.get('output_sha256'):
                    errors.append(body_id + ': dragon file missing or changed')
                if not spec_path.is_file() or sha256(spec_path) != item.get('spec_sha256'):
                    errors.append(body_id + ': dragon spec missing or changed')
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        errors.append(str(exc))
    return errors


def list_library(root):
    root = Path(root).resolve()
    catalog = load_catalog(root)
    manifest_path = inside(root, MANIFEST)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.is_file() else {}
    hero_catalog = load_yaml(inside(root, 'Shared/assets/rigs/hero_body_types.yaml'))
    items = []
    for body_id, body in catalog['human_body_types'].items():
        built = manifest.get('human_bases', {}).get(body_id)
        items.append({
            'body_type_id': body_id,
            'label': body['label'],
            'layer': 'human',
            'built': bool(built),
            'rig_bones': built.get('rig_bones') if built else None,
            'body_vertices': built.get('body_vertices') if built else None,
            'subjects': sorted(
                subject for subject, assignment in hero_catalog['subjects'].items()
                if three_layer_body_type_id(assignment['body_type']) == body_id
            ),
        })
    for body_id, body in catalog.get('dragon_body_types', {}).items():
        built = manifest.get('dragon_bases', {}).get(body_id)
        items.append({
            'body_type_id': body_id,
            'label': body['label'],
            'layer': 'dragon',
            'built': bool(built and built.get('output_sha256')),
            'status': body.get('status') or 'built',
            'rig_bones': built.get('rig_bones') if built else None,
            'subjects': sorted(
                subject for subject, assignment in hero_catalog['subjects'].items()
                if three_layer_body_type_id(assignment['body_type']) == body_id
            ),
        })
    return items


def resolve_subject(root, subject_id, *, require_built=True):
    root = Path(root).resolve()
    hero_catalog = load_yaml(inside(root, 'Shared/assets/rigs/hero_body_types.yaml'))
    if subject_id not in hero_catalog['subjects']:
        raise ValueError('Unknown Hero subject: ' + subject_id)
    assignment = hero_catalog['subjects'][subject_id]
    requested_body_type_id = assignment['body_type']
    body_type_id = three_layer_body_type_id(requested_body_type_id)
    if require_built:
        errors = validate_library(root, require_built=True)
        if errors:
            raise ValueError('; '.join(errors))
    catalog = load_catalog(root)
    if body_type_id in catalog['human_body_types']:
        kind = 'human'
        body = catalog['human_body_types'][body_type_id]
    elif body_type_id in catalog.get('dragon_body_types', {}):
        kind = 'dragon'
        body = catalog['dragon_body_types'][body_type_id]
    else:
        raise ValueError(subject_id + ': body type has no three-layer base')
    manifest_path = inside(root, MANIFEST)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.is_file() else {}
    built = (
        manifest.get('human_bases', {}).get(body_type_id)
        if kind == 'human' else
        manifest.get('dragon_bases', {}).get(body_type_id)
    )
    if require_built and (not built or not built.get('output_sha256')):
        raise ValueError(subject_id + ': three-layer base is not built')
    spec_path = inside(root, body['spec_path'])
    spec = json.loads(spec_path.read_text(encoding='utf-8')) if spec_path.is_file() else {}
    return {
        'schema_version': 1,
        'subject_id': subject_id,
        'body_type_id': requested_body_type_id,
        'three_layer_body_type_id': body_type_id,
        'kind': kind,
        'status': 'candidate_unapproved',
        'base_blend': body['output_path'],
        'base_blend_sha256': built.get('output_sha256') if built else None,
        'base_spec': body['spec_path'],
        'layers': spec.get('layers'),
        'optional_features': assignment.get('optional_features', []),
        'disabled_limbs': assignment.get('disabled_limbs', []),
        'identity_layer_status': 'anchors_ready_cosmetics_pending',
        'contract': spec.get('contract'),
    }


def verify_library(root, *, blender=None):
    root = Path(root).resolve()
    errors = validate_library(root, require_built=True)
    if errors:
        raise ValueError('; '.join(errors))
    blender = find_blender(blender)
    if not blender:
        raise ValueError('Blender executable not found')
    catalog = load_catalog(root)
    manifest = json.loads(inside(root, MANIFEST).read_text(encoding='utf-8'))
    result_root = inside(root, 'Shared/tests/results/three_layer')
    parts = inside(root, WORK_DIR + '/verification_parts')
    aggregate_log_path = inside(root, WORK_DIR + '/verification.log')
    result_root.mkdir(parents=True, exist_ok=True)
    parts.mkdir(parents=True, exist_ok=True)
    records = []
    for body_id, body in catalog['human_body_types'].items():
        spec = json.loads(inside(root, body['spec_path']).read_text(encoding='utf-8'))
        records.append({
            'body_type_id': body_id,
            'kind': 'human',
            'blend_path': body['output_path'],
            'blend': str(inside(root, body['output_path'])),
            'rig_object': spec['rig_object'],
            'body_object': spec['body_object'],
        })
    for body_id, body in catalog.get('dragon_body_types', {}).items():
        if body.get('status'):
            continue
        spec = json.loads(inside(root, body['spec_path']).read_text(encoding='utf-8'))
        records.append({
            'body_type_id': body_id,
            'kind': 'dragon',
            'blend_path': body['output_path'],
            'blend': str(inside(root, body['output_path'])),
            'rig_object': next(
                name for name in spec['layers']['L1_RIG']
                if name.startswith('RIG_')
                and not name.startswith(('RIG_TAIL_', 'RIG_META_'))
            ),
            'wingless': bool(spec.get('wingless')),
        })
    verified = []
    aggregate = bytearray()
    for record in records:
        body_id = record['body_type_id']
        part_path = parts / (body_id + '.json')
        config_path = parts / (body_id + '.config.json')
        config_path.write_text(json.dumps({
            'record': record,
            'output': str(part_path),
        }, ensure_ascii=False, indent=2), encoding='utf-8')
        run = subprocess.run([
            str(blender), '--enable-autoexec', '--background', record['blend'],
            '--python', str(inside(root, VERIFY_BASE)), '--', str(config_path),
        ], cwd=root, capture_output=True, timeout=180, check=False)
        log = parts / (body_id + '.log')
        log.write_bytes(run.stdout + run.stderr)
        aggregate.extend(run.stdout)
        aggregate.extend(run.stderr)
        if run.returncode or not part_path.is_file():
            raise ValueError(body_id + ': three-layer verification failed; see ' + str(log))
        verified.append(json.loads(part_path.read_text(encoding='utf-8')))
    result = {
        'schema_version': 1,
        'status': 'candidate_unapproved',
        'blender_version': verified[0]['blender_version'] if verified else None,
        'verified_base_count': len(verified),
        'human_base_count': sum(1 for item in verified if item['kind'] == 'human'),
        'dragon_base_count': sum(1 for item in verified if item['kind'] == 'dragon'),
        'pending': [
            'Hero-specific L3_IDENTITY cosmetic meshes',
        ],
        'all_verified': all(item['verified'] for item in verified),
        'bases': verified,
        'limitations': [
            'Layer separation and pose control are verified; Hero-specific cosmetic meshes are not yet populated.',
            'No contact, balance, cloth collision, image generation or visual identity approval is claimed.',
        ],
    }
    (result_root / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    aggregate_log_path.write_bytes(aggregate)
    return result


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['list', 'resolve', 'build-humans', 'build-dragons', 'validate', 'verify', 'bootstrap'])
    parser.add_argument('--subject')
    parser.add_argument('--blender')
    parser.add_argument('--force', action='store_true')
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
        elif args.command == 'build-humans':
            result = build_humans(root, blender=args.blender, force=args.force)
        elif args.command == 'build-dragons':
            result = build_dragons(root, blender=args.blender, force=args.force)
        elif args.command == 'verify':
            result = verify_library(root, blender=args.blender)
        elif args.command == 'bootstrap':
            blender = find_blender(args.blender)
            if not blender:
                raise ValueError('Blender executable not found')
            extension = ensure_mpfb(root, blender)
            result = {'mpfb_installed_at': str(extension), 'version': _source_manifest_version(root)}
        else:
            result = validate_library(root, require_built=not args.allow_unbuilt)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if args.command == 'validate' and result else 0
    except (ValueError, KeyError, OSError, FileExistsError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
