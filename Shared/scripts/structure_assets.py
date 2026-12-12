"""Engine-neutral structure registry, registration and validation."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile
import sys

import yaml
from asset_lib import ROOT, identifier, inside, load_yaml, image_valid

TYPES = {'humanoid', 'creature', 'dragon', 'quadruped', 'composition_blockout'}
DIRECTORY = 'Shared/assets/structures'
STRINGS = ('name', 'version', 'summary', 'camera_angle', 'body_orientation', 'perspective_notes')
LISTS = ('recommended_use', 'limb_notes', 'tags')


def registry(root):
    path = inside(root, DIRECTORY + '/registry.yaml')
    data = load_yaml(path)
    if data.get('schema_version') != 1 or not isinstance(data.get('assets'), list):
        raise ValueError('Invalid structure registry')
    return path, data


def profile_errors(root, profile):
    errors = []
    try:
        identifier(profile.get('id'))
        if profile.get('structure_id') != profile['id'] or profile.get('kind') != 'structure' or profile.get('schema_version') != 1:
            raise ValueError('structure_id/id/kind/schema mismatch')
        if not isinstance(profile.get('type'), str) or profile['type'] not in TYPES:
            raise ValueError('Unknown structure type')
        for key in STRINGS:
            if not isinstance(profile.get(key), str) or not profile[key].strip():
                errors.append(key + ' must be a non-empty string')
        for key in LISTS:
            values = profile.get(key)
            if not isinstance(values, list) or not values or any(not isinstance(x, str) or not x.strip() for x in values):
                errors.append(key + ' must be a non-empty string list')
        if not isinstance(profile.get('source'), dict) or not profile['source']:
            errors.append('source must be a non-empty mapping')
        if profile.get('status') not in {'pending', 'ready'}:
            errors.append('status must be pending or ready')
        refs = profile.get('reference_images')
        if not isinstance(refs, list):
            raise ValueError('reference_images must be a list')
        if profile.get('status') == 'ready' and not refs:
            errors.append('ready requires user-approved reference images')
        candidates = profile.get('candidates', [])
        if not isinstance(candidates, list):
            raise ValueError('candidates must be a list')
        for formal, items in [(True, refs), (False, candidates)]:
            seen = set()
            for ref in items:
                try:
                    if not isinstance(ref, dict) or not isinstance(ref.get('purpose'), str) or not ref['purpose'].strip():
                        raise ValueError('reference requires path/purpose')
                    path = inside(root, ref.get('path'))
                    if path in seen:
                        raise ValueError('duplicate reference path')
                    seen.add(path)
                    image_valid(path)
                    if ref.get('approved') is not formal:
                        raise ValueError('reference approval must match formal/candidate collection')
                    if formal and (type(ref.get('priority')) is not int or ref['priority'] < 0):
                        raise ValueError('formal reference requires non-negative integer priority')
                    provenance = ref.get('provenance')
                    if not isinstance(provenance, dict) or not provenance:
                        raise ValueError('reference needs provenance')
                    if formal and (any(not provenance.get(k) for k in ['source_url', 'author', 'license', 'license_url', 'checked_at']) or provenance.get('license_status') != 'verified'):
                        raise ValueError('formal reference needs verified provenance and user approval')
                except ValueError as exc:
                    errors.append(str(exc))
    except (ValueError, KeyError) as exc:
        errors.append(str(exc))
    return errors


def resolve(root, structure_id):
    identifier(structure_id)
    _, data = registry(root)
    entries = [e for e in data['assets'] if isinstance(e, dict) and e.get('id') == structure_id]
    if len(entries) != 1:
        raise ValueError('Expected exactly one structure: ' + structure_id)
    path = inside(root, entries[0].get('path'))
    profile = load_yaml(path)
    expected = inside(root, f"{DIRECTORY}/{profile.get('type')}/{structure_id}/profile.yaml")
    if path != expected or profile.get('id') != structure_id:
        raise ValueError('Noncanonical structure profile path or ID')
    errors = profile_errors(root, profile)
    if errors:
        raise ValueError('; '.join(errors))
    return profile


def validate(root):
    errors = []
    try:
        path, data = registry(root)
        seen = set()
        for entry in data['assets']:
            try:
                if not isinstance(entry, dict):
                    raise ValueError('structure registry entry must be a mapping')
                value = identifier(entry.get('id'))
                if value in seen:
                    raise ValueError('duplicate structure ID: ' + value)
                seen.add(value)
                resolve(root, value)
            except ValueError as exc:
                errors.append(str(exc))
        registered = {e.get('path') for e in data['assets'] if isinstance(e, dict)}
        for profile in path.parent.glob('*/*/profile.yaml'):
            if profile.relative_to(root).as_posix() not in registered:
                errors.append('Unregistered structure: ' + str(profile))
    except ValueError as exc:
        errors.append(str(exc))
    return errors


def register(root, structure_id, kind, name):
    """Register only an empty pending profile; never approves or creates images."""
    root = root.resolve()
    identifier(structure_id)
    if kind not in TYPES or not name.strip():
        raise ValueError('Valid type and non-empty name required')
    path, _ = registry(root)
    lock = path.parent / '.registry.lock'
    stream = lock.open('x', encoding='utf-8')
    try:
        with stream:
            stream.write(str(os.getpid()))
        _, data = registry(root)
        if any(not isinstance(e, dict) for e in data['assets']):
            raise ValueError('Invalid structure registry entry')
        if any(e.get('id') == structure_id for e in data['assets']):
            raise ValueError('Structure already registered')
        destination = inside(root, f'{DIRECTORY}/{kind}/{structure_id}')
        destination.mkdir(parents=True, exist_ok=False)
        temporary = None
        try:
            profile = dict(schema_version=1, kind='structure', id=structure_id, structure_id=structure_id, name=name, version='1.0.0', type=kind, summary='待补充结构说明', recommended_use=['待补充'], camera_angle='待指定', body_orientation='待指定', limb_notes=['待指定'], perspective_notes='待指定', reference_images=[], candidates=[], source={'status': 'awaiting_user_source'}, tags=[kind], status='pending')
            (destination / 'profile.yaml').write_text(yaml.safe_dump(profile, allow_unicode=True, sort_keys=False), encoding='utf-8')
            for folder in ['references', 'candidates']:
                (destination / folder).mkdir()
            data['assets'].append({'id': structure_id, 'path': (destination / 'profile.yaml').relative_to(root).as_posix()})
            handle, temporary = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
            with os.fdopen(handle, 'w', encoding='utf-8') as stream:
                yaml.safe_dump(data, stream, allow_unicode=True, sort_keys=False)
            os.replace(temporary, path)
            temporary = None
        except Exception:
            shutil.rmtree(destination)
            raise
        finally:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
        return destination
    finally:
        lock.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('validate')
    add = sub.add_parser('register')
    add.add_argument('structure_id')
    add.add_argument('--type', required=True, choices=sorted(TYPES))
    add.add_argument('--name', required=True)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve()
        if args.command == 'register':
            print(register(root, args.structure_id, args.type, args.name))
        else:
            errors = validate(root)
            if errors:
                raise ValueError('\n'.join(errors))
            print('Structure validation passed.')
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
