"""Offline handoff and download receipts for manually operated ChatGPT Web.

Does not generate images, operate a browser, or call any network/API.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import hero_rig_library
from pose_retarget import verify_render

SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}\Z")
SESSION_MODES = ('batch', 'ephemeral')


def safe_id(value):
    if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
        raise ValueError("Run/turn ID must be 1-100 ASCII letters, digits, underscores or hyphens")
    if value.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        raise ValueError("Reserved filesystem name")
    return value


def within(base, value):
    base = base.resolve()
    path = Path(value)
    path = (base / path).resolve() if not path.is_absolute() else path.resolve()
    if not path.is_relative_to(base):
        raise ValueError(f"Path escapes allowed directory: {value}")
    return path


def drafts(root):
    # Check against the project itself as well as the route (including symlinks).
    expected = root.resolve() / 'ChatGPTWeb/outputs/drafts'
    resolved = within(root, expected)
    if resolved != expected:
        raise ValueError('Draft output directory must not be redirected by symlinks')
    return resolved


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(root, path):
    return within(root, path).relative_to(root.resolve()).as_posix()


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_json_exclusive(path, data):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def checked_hero_render(root, image, subject_id, *, pose_source=None, neutral=None):
    image = within(root, image)
    path = within(root, image.with_suffix('.structure.json'))
    if not path.is_file():
        raise ValueError(f'{subject_id}: Hero structure requires a retarget render receipt: {image}')
    raw = path.read_bytes()
    receipt = json.loads(raw.decode('utf-8-sig'))
    if not receipt.get('output') or within(root, receipt['output']) != image or receipt.get('output_sha256') != sha(image):
        raise ValueError(f'{subject_id}: render receipt does not match the selected Hero structure')
    audit = verify_render(root, receipt, subject_id=subject_id, pose_source=pose_source)
    if audit.get('collision_pairs'):
        raise ValueError(f'{subject_id}: unresolved Hero capsule collision')
    residuals = audit.get('residuals', {})
    missed = set(audit.get('unresolved_endpoints', ())).intersection(residuals.get('contacts', ()))
    if missed or residuals.get('balance', {}).get('pelvis_outside_m', 0) > 1e-4:
        raise ValueError(f'{subject_id}: unresolved Hero support or contact {sorted(missed)}')
    if neutral is not None and audit.get('neutral') is not neutral:
        raise ValueError(f'{subject_id}: neutral and pose-specific structures are not interchangeable')
    return receipt, {'path': relative(root, path), 'sha256': hashlib.sha256(raw).hexdigest(), 'retarget_audit': audit}


def is_registration_crop(root, ref, subject_id):
    provenance = ref.get('provenance') or {}
    kind = provenance.get('source_kind')
    if kind not in ('front_crop_from_latest_registration_turnaround', 'back_crop_from_latest_registration_turnaround'):
        return False
    manifest = provenance.get('registration_manifest')
    if manifest and any(
        row.get('subject_id') == subject_id and row.get('role', '').startswith(kind.split('_')[0] + '_')
        and row.get('crop_sha256') == ref['sha256'] and within(root, row['crop']) == within(root, ref['path'])
        for row in load_json(within(root, manifest))['assets']
    ):
        return True
    raise ValueError('Hero turnaround crop does not match its registration manifest')


def hero_structure_audits(root, data, inputs):
    structures = [r for r in inputs if r['role'].lower() in ('structure', 'pose', 'skeleton', 'pose_reference')]
    scene = data.get('scene_task') or {}
    if not structures and not (scene.get('action_bindings') or data.get('pose_source')
                               or data.get('pose_control') == 'pose_specific_reference'):
        return []
    instances = {i['instance_id']: i.get('subject_id') for i in
                 [*data.get('subject_instances', []), *scene.get('subject_instances', [])]}
    subjects = {data.get('subject_id'), (scene.get('quality_contract') or {}).get('subject_id'), *instances.values()}
    for ref in inputs:
        if ref['role'].lower() == 'subject':
            subjects.add(ref.get('asset_id'))
            # Bare tool_arguments lack asset IDs but keep canonical registration paths.
            parts = Path(ref['path']).parts
            if parts[:2] == ('assets', 'characters') and len(parts) > 3:
                subjects.add(parts[2])
    subjects.discard(None)
    if not subjects:
        if structures and 'references' not in data and any(r['role'].lower() == 'subject' for r in inputs):
            raise ValueError('Bare subject and pose inputs require an explicit subject_id or registered path')
        return []
    # A fresh installation supports ordinary three-reference bundles before
    # any Hero rig is installed. Missing or partial production catalogs fail closed.
    rig_path = within(root, hero_rig_library.CATALOG)
    if (data.get('schema_version') == 2 and data.get('route') == 'imagegen'
            and data.get('structure_mode') == 'image' and not scene
            and not data.get('pose_control') and not data.get('pose_source')
            and hero_rig_library.load_yaml(rig_path) == {
                'schema_version': 1, 'mode': 'unbound', 'body_types': {}, 'subjects': {}}
            and set(rig_path.parent.iterdir()) == {rig_path}):
        from asset_lib import resolve_asset
        for subject in subjects:
            resolve_asset(root, 'character:' + subject)
        return []
    heroes = subjects.intersection(hero_rig_library.load_catalog(root)['subjects'])
    if not heroes:
        return []

    scene_ref = scene.get('scene_reference') or {}
    audits = []
    covered = set()
    for ref in structures:
        kind = (ref.get('provenance') or {}).get('source_kind')
        if kind == 'composition_only' and not scene.get('action_bindings'):
            continue
        subject = instances.get(ref.get('instance_id'))
        if subject and subject not in heroes:
            continue
        if not subject:
            if len(heroes) != 1:
                raise ValueError('Multi-Hero pose references require individual instance bindings')
            subject = next(iter(heroes))
        if is_registration_crop(root, ref, subject):
            continue
        pose_source = ref.get('pose_source') or data.get('pose_source')
        neutral = (ref.get('pose_control') or data.get('pose_control')) == 'text_only_neutral_skeleton'
        document = {}
        if scene_ref.get('path') and within(root, scene_ref['path']) == within(root, ref['path']):
            snapshot = scene_ref.get('snapshot')
            if snapshot:
                path = within(root, snapshot['path'])
                if sha(path) != snapshot['sha256']:
                    raise ValueError('Hero scene snapshot changed')
                document = load_json(path)
                if 'pose_specific' in document:
                    neutral = not document['pose_specific']
                    pose_source = document.get('pose_source')
                    if not neutral and not pose_source:
                        raise ValueError('Hero pose-specific snapshot requires a pose source')
                    if document.get('pose_receipt') and within(root, document['pose_receipt']) != within(root, ref['path']).with_suffix('.structure.json'):
                        raise ValueError('Hero snapshot declares a different pose receipt')
        if neutral and (pose_source or scene.get('action_bindings') or data.get('structure_id')):
            raise ValueError('Neutral Hero structure cannot represent a registered action')
        _, record = checked_hero_render(root, ref['path'], subject, pose_source=pose_source, neutral=neutral)
        if 'retarget_audit' in document and document['retarget_audit'] != record['retarget_audit']:
            raise ValueError('Hero snapshot retarget audit differs from the render receipt')
        audits.append({'image_number': ref['image_number'], 'subject_id': subject, **record})
        covered.add(subject)
    if covered != heroes:
        raise ValueError('Each Hero requires its own verified structure reference')
    return audits


def checked_inputs(data, root):
    args = data.get('tool_arguments', data)
    prompt = args.get('prompt')
    paths = args.get('referenced_image_paths')
    if not isinstance(prompt, str) or not prompt.strip() or not isinstance(paths, list) or not paths:
        raise ValueError('Expected a prepared bundle or tool_arguments JSON with prompt and referenced_image_paths')
    refs = data.get('references')
    if refs is not None and (not isinstance(refs, list) or len(refs) != len(paths)):
        raise ValueError('Reference count differs from tool argument order')
    mapping = {}
    if refs is None:
        # Older tool_arguments files retain the explicit map in their prompt.
        for match in re.finditer(r'^Image (\d+) \[([^\]\r\n]+)\][：:]([^\r\n]+)$', prompt, re.MULTILINE):
            number = int(match[1])
            if number in mapping:
                raise ValueError('Duplicate image responsibility in prompt')
            mapping[number] = {'image_number': number, 'role': match[2], 'purpose': match[3].strip()}
        if set(mapping) != set(range(1, len(paths) + 1)):
            raise ValueError('Bare tool_arguments requires an explicit Image N [role]: responsibility map in prompt')
    inputs = []
    for index, value in enumerate(paths, 1):
        path = within(root, value)
        if not path.is_file():
            raise ValueError('Reference must be an existing project file')
        ref = dict(refs[index - 1] if refs is not None else mapping[index])
        if ref.get('image_number') != index or not ref.get('role') or not ref.get('purpose'):
            raise ValueError('Each reference requires ordered image_number, role and purpose')
        if 'path' in ref and within(root, ref['path']) != path:
            raise ValueError('Reference path differs from tool argument order')
        digest = sha(path)
        if ref.get('sha256') and ref['sha256'] != digest:
            raise ValueError('Reference hash changed: ' + str(value))
        ref.update(path=relative(root, path), sha256=digest)
        inputs.append(ref)
    return inputs


def prepare(prepared, run, *, session_mode='batch', root=ROOT):
    if session_mode not in SESSION_MODES:
        raise ValueError('session_mode must be batch or ephemeral')
    root = root.resolve()
    source = within(root, prepared)
    source_bytes = source.read_bytes()
    source_digest = hashlib.sha256(source_bytes).hexdigest()
    data = json.loads(source_bytes.decode('utf-8-sig'))
    args = data.get('tool_arguments', data)
    inputs = checked_inputs(data, root)
    prompt = args['prompt']
    audits = hero_structure_audits(root, data, inputs)
    if sha(source) != source_digest:
        raise ValueError('Prepared source changed while reading')
    workflow_path = within(root, 'ChatGPTWeb/workflow.json')
    workflow = None
    if workflow_path.is_file():
        workflow_bytes = workflow_path.read_bytes()
        contract = json.loads(workflow_bytes.decode('utf-8-sig'))
        if contract.get('schema_version') != 1 or contract.get('default_route') != 'chatgpt_web':
            raise ValueError('Unsupported daily workflow contract')
        workflow = {'path': relative(root, workflow_path),
                    'sha256': hashlib.sha256(workflow_bytes).hexdigest(),
                    'snapshot': contract}
    directory = within(drafts(root), safe_id(run))
    directory.mkdir(parents=True, exist_ok=False)
    source_metadata = {
        k: data[k]
        for k in (
            'subject_id', 'style_id', 'structure_id', 'subject_instances',
            'asset_versions', 'warnings', 'mode',
        )
        if k in data
    }
    scene_task = data.get('scene_task')
    if isinstance(scene_task, dict) and isinstance(scene_task.get('quality_contract'), dict):
        source_metadata['quality_contract'] = scene_task['quality_contract']
    if audits:
        source_metadata['hero_structure_audits'] = audits
    task = {
        'schema_version': 1, 'route': 'chatgpt_web', 'run': run,
        'session_mode': session_mode,
        'created_at': timestamp(), 'execution_status': 'prepared_not_generated',
        'source': {'path': relative(root, source), 'sha256': source_digest},
        'inputs': inputs, 'prompt_path': relative(root, directory / 'prompt.txt'),
        'prompt_sha256': hashlib.sha256(prompt.encode('utf-8')).hexdigest(),
        'transparent_background_requested': args.get('transparent_background', False),
        'candidate': True, 'review_status': 'Needs Review',
        'workflow': workflow,
        'source_metadata': source_metadata,
    }
    try:
        with (directory / 'prompt.txt').open('x', encoding='utf-8', newline='') as stream:
            stream.write(prompt)
        write_json_exclusive(directory / 'web_task.json', task)
    except Exception:
        # Only remove files created by this invocation; never recursive deletion.
        for name in ('prompt.txt', 'web_task.json'):
            (directory / name).unlink(missing_ok=True)
        directory.rmdir()
        raise
    return directory / 'web_task.json'


def verify_task(task_path, root):
    path = within(drafts(root), within(root, task_path))
    if path.name != 'web_task.json' or path.parent.parent != drafts(root):
        raise ValueError('Task must be ChatGPTWeb/outputs/drafts/<run>/web_task.json')
    task = load_json(path)
    if task.get('schema_version') != 1 or task.get('route') != 'chatgpt_web' or safe_id(task.get('run')) != path.parent.name:
        raise ValueError('Invalid web task schema/run')
    if task.get('session_mode', 'batch') not in SESSION_MODES:
        raise ValueError('session_mode must be batch or ephemeral')
    source = within(root, task['source']['path']).read_bytes()
    if hashlib.sha256(source).hexdigest() != task['source']['sha256']:
        raise ValueError('Prepared source changed')
    data = json.loads(source.decode('utf-8-sig'))
    inputs = checked_inputs(data, root)
    if inputs != task['inputs']:
        raise ValueError('Prepared inputs changed')
    audits = hero_structure_audits(root, data, inputs)
    if audits != task.get('source_metadata', {}).get('hero_structure_audits', []):
        raise ValueError('Hero structure audit changed, prepare the task again')
    prompt = within(root, task['prompt_path'])
    if prompt != within(path.parent, 'prompt.txt') or sha(prompt) != task['prompt_sha256']:
        raise ValueError('Prepared prompt changed')
    return path, task


def inspect_download(path, root):
    verifier = within(root, 'ChatGPTWeb/vendor/codex-with-chatimage/scripts/verify_image.py')
    if not verifier.is_file():
        raise ValueError('Reviewed upstream verify_image.py is not installed')
    spec = importlib.util.spec_from_file_location('chatgpt_web_verify_image', verifier)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.inspect_image(path)
    # Upstream verifies containers; Pillow also decodes pixel data (e.g. corrupt IDAT).
    from PIL import Image
    with Image.open(path) as decoded:
        decoded.load()
        if decoded.size != (result['width'], result['height']):
            raise ValueError('Decoder dimensions differ from upstream inspection')
    return result


def collect(task_path, image, turn, prompt, parent=None, *, root=ROOT, batch_upload=None):
    root = root.resolve()
    task_path, task = verify_task(task_path, root)
    turn = safe_id(turn)
    directory = task_path.parent
    turns = within(directory, 'turns')
    originals = within(directory, 'originals')
    if parent is not None:
        parent = safe_id(parent)
        parent_path = within(turns, parent + '.json')
        if parent == turn or not parent_path.is_file():
            raise ValueError('Parent must be a previously collected turn in this run')
        prior = load_json(parent_path)
        if prior.get('turn_id') != parent or prior.get('run') != task['run'] or prior.get('status') != 'collected':
            raise ValueError('Parent receipt is incomplete or belongs to another run')
    sent_prompt = Path(prompt).read_bytes()
    if not sent_prompt.decode('utf-8-sig').strip():
        raise ValueError('Exact sent prompt must be non-empty UTF-8 text')
    source = Path(image).resolve()
    info = inspect_download(source, root)
    turns.mkdir(exist_ok=True)
    originals.mkdir(exist_ok=True)
    record_path = within(turns, turn + '.json')
    original = within(originals, turn + '.' + info['format'])
    sent_path = within(turns, turn + '.prompt.txt')
    created = []
    # The exclusive turn receipt is the lock; another collect cannot claim this ID.
    with record_path.open('x', encoding='utf-8', newline='\n') as receipt:
        try:
            with original.open('xb') as dest:
                created.append(original)
                dest.write(source.read_bytes())
            if sha(original) != info['sha256']:
                raise ValueError('Download changed while copying')
            # Recheck references at commit, including the original prepared JSON.
            verify_task(task_path, root)
            with sent_path.open('xb') as dest:
                created.append(sent_path)
                dest.write(sent_prompt)
            manifest = {
                'schema_version': 1, 'route': 'chatgpt_web', 'run': task['run'],
                'status': 'collected', 'created_at': timestamp(),
                'turn_id': turn, 'parent_turn_id': parent,
                'candidate': True, 'review_status': 'Needs Review',
                'task': {'path': relative(root, task_path), 'sha256': sha(task_path)},
                'source': task['source'], 'inputs': task['inputs'],
                'workflow': task.get('workflow'),
                'session_mode': task.get('session_mode', 'batch'),
                'sent_prompt': {'path': relative(root, sent_path), 'sha256': sha(sent_path)},
                'original': {**info, 'path': relative(root, original)},
            }
            if batch_upload is not None:
                manifest['batch_upload'] = batch_upload
            audits = task.get('source_metadata', {}).get('hero_structure_audits', [])
            if audits:
                from postprocess import build_model_review
                review_path = within(turns, turn + '.review.jpg')
                references = [within(root, task['inputs'][a['image_number'] - 1]['path']) for a in audits]
                build_model_review([*references, original], review_path)
                created.append(review_path)
                manifest['hero_review'] = {
                    'status': 'pending_visual_review',
                    'comparison': {'path': relative(root, review_path), 'sha256': sha(review_path)},
                    'structure_audits': audits,
                    'checks': ['pose_and_camera', 'joint_directions', 'limb_count_and_connections',
                               'body_proportions', 'hands_feet_wings_tail', 'costume_silhouette',
                               'contact_and_occlusion'],
                    'regions': task['source_metadata'].get('quality_contract', {}).get('review_regions', []),
                }
            json.dump(manifest, receipt, ensure_ascii=False, indent=2)
            receipt.write('\n')
        except Exception:
            for path in created:
                path.unlink(missing_ok=True)
            # Windows needs the open receipt handle closed before unlinking.
            receipt.close()
            record_path.unlink(missing_ok=True)
            raise
    return record_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--prepared', type=Path, required=True)
    prep.add_argument('--run', required=True)
    prep.add_argument('--session-mode', choices=SESSION_MODES,
                      help='Override task config; default: batch')
    prep.add_argument('--config', type=Path,
                      help='Optional task JSON containing session_mode')
    check = commands.add_parser('verify', help='Recheck the prepared task and Hero receipts before upload')
    check.add_argument('--task', type=Path, required=True)
    receipt = commands.add_parser('collect')
    receipt.add_argument('--task', type=Path, required=True)
    receipt.add_argument('--image', type=Path, required=True)
    receipt.add_argument('--turn', required=True)
    receipt.add_argument('--prompt', type=Path, required=True)
    receipt.add_argument('--parent')
    args = parser.parse_args(argv)
    try:
        if args.command == 'prepare':
            config = load_json(args.config) if args.config else {}
            if not isinstance(config, dict):
                raise ValueError('Task config must be a JSON object')
            mode = args.session_mode if args.session_mode is not None else config.get('session_mode', 'batch')
            result = prepare(args.prepared, args.run, session_mode=mode)
        elif args.command == 'verify':
            result, _ = verify_task(args.task, ROOT)
        else:
            result = collect(args.task, args.image, args.turn, args.prompt, args.parent)
        print(result)
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'web_task: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
