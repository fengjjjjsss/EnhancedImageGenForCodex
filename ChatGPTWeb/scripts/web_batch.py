"""Local batch handoff for validated ChatGPT Web bundles. Never submits a request."""
import argparse
from collections import Counter
from html import escape
import json
from os.path import commonprefix
from pathlib import Path
import sys

import web_task as web


def folder(root, name):
    drafts = web.drafts(root)
    expected = drafts / '_batches' / web.safe_id(name)
    if web.within(drafts, expected) != expected:
        raise ValueError('Batch folder redirected')
    return expected


def task_file(root, run):
    base = web.drafts(root)
    path = base / web.safe_id(run) / 'web_task.json'
    if web.within(base, path) != path:
        raise ValueError('Redirected run')
    return path


def validate_rows(rows):
    if not rows:
        raise ValueError('Empty batch')
    for field in ('run', 'turn'):
        keys = [web.safe_id(row[field]).lower() for row in rows]
        if len(keys) != len(set(keys)):
            raise ValueError('Duplicate ' + field)


def prepare(root, name, sources):
    """Freeze membership before creating any run. Repeating the command resumes."""
    directory = folder(root, name)
    rows = []
    for source in sources:
        path = web.within(root, source)
        turn = path.parent.name if path.name == 'reference_bundle.json' else path.stem
        rows.append(dict(run=name + '_' + turn, turn=turn,
                         source=web.relative(root, path), digest=web.sha(path)))
    validate_rows(rows)
    plan = directory / 'plan.json'
    if plan.exists():
        if web.load_json(plan) != rows:
            raise ValueError('Batch inputs changed. Use a new batch ID.')
    else:
        for row in rows:
            if task_file(root, row['run']).parent.exists():
                raise ValueError('Run already exists: ' + row['run'])
        directory.mkdir(parents=True, exist_ok=True)
        web.write_json_exclusive(plan, rows)
    for row in rows:
        path = task_file(root, row['run'])
        if not path.exists():
            web.prepare(row['source'], row['run'], root=root)
    return status(root, name, references=True)


def verified_receipt(root, task_path, task, turn):
    base = task_path.parent
    path = web.within(base, 'turns/' + web.safe_id(turn) + '.json')
    receipt = web.load_json(path)
    if (receipt['run'] != task['run'] or receipt['turn_id'] != turn
            or receipt['status'] != 'collected' or receipt['route'] != 'chatgpt_web'
            or receipt['inputs'] != task['inputs'] or receipt['source'] != task['source']
            or receipt['task']['sha256'] != web.sha(task_path)
            or web.within(root, receipt['task']['path']) != task_path):
        raise ValueError('Mismatched receipt: ' + turn)
    for key, target in [('original', 'originals/' + turn + '.' + receipt['original']['format']),
                        ('sent_prompt', 'turns/' + turn + '.prompt.txt')]:
        item = receipt[key]
        file = web.within(root, item['path'])
        if file != web.within(base, target) or web.sha(file) != item['sha256']:
            raise ValueError('Changed ' + key + ': ' + turn)
    if 'batch_upload' in receipt:
        record = receipt['batch_upload']
        if record['handoff_sha256'] != web.sha(base / 'handoff.json'):
            raise ValueError('Handoff changed: ' + turn)
        if record['plan'] != web.load_json(base / 'handoff.json')['upload']:
            raise ValueError('Receipt upload plan changed: ' + turn)
        anchor = record['plan'].get('anchor')
        if anchor and web.sha(web.within(root, anchor['receipt'])) != anchor['sha256']:
            raise ValueError('Anchor receipt changed: ' + turn)
    return receipt


def inspect_row(root, row):
    path, task = web.verify_task(task_file(root, row['run']), root)
    if task.get('session_mode', 'batch') != 'batch':
        raise ValueError('Use the ephemeral workflow for this run')
    if task['source'] != dict(path=row['source'], sha256=row['digest']):
        raise ValueError('Unexpected source: ' + row['run'])
    turn = row['turn']
    if (path.parent / 'turns' / (turn + '.json')).exists():
        return task, verified_receipt(root, path, task, turn), 'collected'
    if row.get('archive'):
        raise ValueError('Missing archived turn: ' + turn)
    if (path.parent / 'handoff.json').exists() or any((path.parent / 'turns').glob('*.json')):
        return task, None, 'check_web'
    return task, None, 'ready'


def adopt(root, name, runs):
    """Index explicit existing run=turn pairs, never send them back to the queue."""
    directory = folder(root, name)
    rows = []
    for pair in runs:
        run, turn = pair.split('=', 1)
        source = web.load_json(task_file(root, run))['source']
        rows.append(dict(run=run, turn=turn, source=source['path'], digest=source['sha256'], archive=True))
    validate_rows(rows)
    for row in rows:
        inspect_row(root, row)
    directory.mkdir(parents=True, exist_ok=True)
    plan = directory / 'plan.json'
    if not plan.exists():
        web.write_json_exclusive(plan, rows)
    elif web.load_json(plan) != rows:
        raise ValueError('Existing batch differs')
    return status(root, name, gallery=True)


def read_plan(root, name):
    rows = web.load_json(folder(root, name) / 'plan.json')
    validate_rows(rows)
    return {r['turn']: r for r in rows}


def status(root, name, gallery=False, references=False):
    directory = folder(root, name)
    rows = read_plan(root, name)
    refs = Counter()
    inputs = []
    receipts = []
    states = dict(ready=[], check_web=[], collected=[])
    for turn, row in rows.items():
        task, receipt, state = inspect_row(root, row)
        refs.update(i['sha256'] for i in task['inputs'])
        if references:
            inputs.extend((turn, i) for i in task['inputs'])
        states[state].append(turn)
        if receipt:
            receipts.append(receipt)
    result = dict(batch=name, **states, attachments=sum(refs.values()), unique_files=len(refs),
                  review='Needs Review')
    recorded = [r['batch_upload']['plan'] for r in receipts if 'batch_upload' in r]
    if recorded:
        result['transfer'] = dict(recorded_turns=len(recorded),
                                  uploaded=sum(len(p['uploaded_numbers']) for p in recorded),
                                  reused=sum(len(p['reused_numbers']) for p in recorded))
    if references:
        from batch_gallery import reference_pages
        result['references'] = reference_pages(root, directory, inputs)
    if gallery and receipts:
        from batch_gallery import build_gallery
        result['gallery'] = build_gallery(root, directory, receipts)
    return result


class FullUploadRequired(ValueError):
    """Valid references, but no safe reduction for this shot."""


def upload_plan(root, task, chat, anchor=None):
    """Reuse only the complete, unchanged identity set of a verified full turn."""
    refs = task['inputs']
    numbers = [r['image_number'] for r in refs]
    if not anchor:
        return dict(uploaded_numbers=numbers, reused_numbers=[])
    path, previous = web.verify_task(task_file(root, anchor['run']), root)
    turn = web.safe_id(anchor['turn'])
    receipt = verified_receipt(root, path, previous, turn)
    prior = receipt.get('batch_upload', {}).get('plan', {})
    if (task['run'] == previous['run'] or receipt.get('session_mode') != task.get('session_mode', 'batch')
            or prior.get('anchor') or prior.get('uploaded_numbers') != list(range(1, len(previous['inputs']) + 1))
            or check_handoff(path, previous, turn)['conversation_url'] != chat):
        raise ValueError('Reuse requires a collected full upload in the same chat')

    def identities(inputs):
        return [{k: v for k, v in r.items() if k != 'path'}
                for r in inputs if r['role'] == 'subject']

    subjects = identities(refs)
    if not subjects or subjects != identities(previous['inputs']):
        raise FullUploadRequired('Identity set changed or missing. Use full handoff.')
    reused = [r['image_number'] for r in subjects]
    uploaded = [n for n in numbers if n not in reused]
    if not uploaded or any(r.get('pose_control') or r.get('pose_source') for r in subjects):
        raise FullUploadRequired('Keep a fresh shot reference. Use full handoff.')
    record = path.parent / 'turns' / (turn + '.json')
    return dict(uploaded_numbers=uploaded, reused_numbers=reused,
                anchor=dict(run=previous['run'], turn=turn,
                            receipt=web.relative(root, record), sha256=web.sha(record)))


def transfer_prompt(root, task, plan):
    source = web.within(root, task['prompt_path'])
    if not plan.get('anchor'):
        return source
    mapping = '、'.join(f'附件{i}对应图{n}' for i, n in enumerate(plan['uploaded_numbers'], 1))
    refs = '、'.join(f'图{n}' for n in plan['reused_numbers'])
    message = (f'本轮图号说明：{mapping}。{refs}沿用本对话此前完整上传的同编号角色原始参考，'
               '仅继承角色外观与比例，不用此前生成图替代。动作与构图以本轮为准。\n')
    payload = message.encode('utf-8') + source.read_bytes()
    target = source.parent / 'handoff.prompt.txt'
    if not target.exists():
        with target.open('xb') as stream:
            stream.write(payload)
    if target.read_bytes() != payload:
        raise ValueError('Transferred prompt changed')
    return target


def reviewed_anchors(root, rows):
    """Only the latest full reservation in each chat can supply identities."""
    latest = {}
    for row in rows.values():
        path = task_file(root, row['run'])
        if not (path.parent / 'handoff.json').exists():
            continue
        task, receipt, _ = inspect_row(root, row)
        job = check_handoff(path, task, row['turn'])
        if job.get('upload', {}).get('anchor'):
            continue
        url, time = job['conversation_url'], job['reserved_at']
        last, _ = latest.get(url, ('', None))
        if time >= last:
            evidence = (receipt or {}).get('batch_upload', {})
            verified = evidence.get('verified_anchor') is True and evidence.get('conversation_url') == url
            latest[url] = (time, row if verified and time > last else None)
    return {url: row for url, (_, row) in latest.items() if row}


def handoff(root, name, assignments, reuse_from=None, *, full=False):
    rows = read_plan(root, name)
    registry = web.load_json(root / 'ChatGPTWeb/outputs/conversations.json')
    valid = {c['conversation_url'] for c in registry['conversations']
             if c.get('created_by_project') is True and c.get('session_mode') == 'batch'
             and not c.get('deleted_at')}
    anchors = {} if full or reuse_from else reviewed_anchors(root, rows)
    jobs = []
    for pair in assignments:
        turn, url = pair.split('=', 1)
        if url not in valid:
            raise ValueError('Expected a registered project batch chat')
        row = rows[turn]
        task, _, state = inspect_row(root, row)
        if state != 'ready' or any(j['turn'] == turn for j in jobs):
            raise ValueError('Check existing handoff/receipt first: ' + turn)
        anchor = rows[reuse_from] if reuse_from else anchors.get(url)
        try:
            plan = upload_plan(root, task, url, anchor)
        except FullUploadRequired:
            if reuse_from:
                raise
            plan = upload_plan(root, task, url)
        if not plan.get('anchor'):
            anchors.pop(url, None)
        jobs.append(dict(turn=turn, run=row['run'], conversation_url=url, upload=plan,
                         prompt=task['prompt_path'], prompt_sha256=task['prompt_sha256'],
                         attachments=[i['path'] for i in task['inputs']]))
    for job in jobs:
        path = task_file(root, job['run']).parent / 'handoff.json'
        web.write_json_exclusive(path, dict(**job, reserved_at=web.timestamp()))
    return jobs


def check_handoff(path, task, turn):
    reservation = web.load_json(path.parent / 'handoff.json')
    if (reservation['turn'] != turn or reservation['run'] != task['run']
            or reservation['prompt_sha256'] != task['prompt_sha256']
            or reservation['attachments'] != [i['path'] for i in task['inputs']]):
        raise ValueError('Handoff mismatch: ' + turn)
    return reservation


def packet(root, name, turns):
    """Losslessly factor repeated text and paths for the operator, never the renderer."""
    rows = read_plan(root, name)
    files, prompts, jobs = {}, [], []
    for turn in turns:
        row = rows[turn]
        task, _, state = inspect_row(root, row)
        if state != 'check_web' or any(j["turn"] == turn for j in jobs):
            raise ValueError('Expected an outstanding handoff: ' + turn)
        reservation = check_handoff(task_file(root, row['run']), task, turn)
        plan = checked_upload(root, task, reservation)
        paths = [reservation['attachments'][n - 1] for n in plan['uploaded_numbers']]
        prompts.append(transfer_prompt(root, task, plan).read_bytes().decode('utf-8'))
        jobs.append(dict(turn=turn, chat=reservation['conversation_url'],
                         uploaded_numbers=plan['uploaded_numbers'],
                         files=[files.setdefault(path, len(files)) for path in paths]))
        if plan.get('anchor'):
            jobs[-1].update(reuse_from=plan['anchor']['turn'], reused_numbers=plan['reused_numbers'])
    prefix = commonprefix(prompts)
    tails = [p[len(prefix):] for p in prompts]
    suffix = commonprefix([t[::-1] for t in tails])[::-1]
    for job, tail in zip(jobs, tails):
        job['text'] = tail[:len(tail) - len(suffix)]
    return dict(files=list(files), prefix=prefix, suffix=suffix, jobs=jobs)


def write_cards(root, name, data):
    """Expose only the current operator packet in small, inert local pages."""
    directory = folder(root, name) / 'cards'
    if directory.resolve() != directory:
        raise ValueError('Redirected cards folder')
    directory.mkdir(exist_ok=True)
    cards = []
    for job in data['jobs']:
        turn = web.safe_id(job['turn'])
        path = directory / (turn + '.html')
        card = dict(turn=turn, chat=job['chat'], uploaded_numbers=job['uploaded_numbers'],
                    files=[str(web.within(root, data['files'][i])) for i in job['files']],
                    prompt=data['prefix'] + job['text'] + data['suffix'])
        payload = ('<!doctype html><meta charset="utf-8"><pre>' +
                   escape(json.dumps(card, ensure_ascii=False)) + '</pre>').encode('utf-8')
        if path.resolve() != path:
            raise ValueError('Redirected operator card')
        if not path.exists():
            with path.open('xb') as stream:
                stream.write(payload)
        if path.read_bytes() != payload:
            raise ValueError('Changed operator card: ' + turn)
        cards.append(dict(path=web.relative(root, path), uploaded_numbers=card['uploaded_numbers']))
    return cards


def checked_upload(root, task, reservation):
    stored = reservation.get('upload', {})
    plan = upload_plan(root, task, reservation['conversation_url'], stored.get('anchor'))
    if 'upload' in reservation and plan != stored:
        raise ValueError('Upload plan changed')
    return plan


def collect(root, name, downloads):
    rows = read_plan(root, name)
    pending = []
    seen = set()
    if not isinstance(downloads, dict) or not downloads:
        raise ValueError('Expected a nonempty download map')
    checked = {turn: inspect_row(root, row) for turn, row in rows.items()}
    for _, receipt, _ in checked.values():
        if receipt:
            seen.add(receipt['original']['sha256'])
    for turn, item in downloads.items():
        row = rows[turn]
        path = task_file(root, row['run'])
        image = Path(item['image']).resolve()
        digest = web.sha(image)
        task, receipt, state = checked[turn]
        if ('sent_prompt' in item) == (item.get('as_prepared') is True):
            raise ValueError('Specify either sent_prompt or as_prepared=true')
        reservation = None if receipt else check_handoff(path, task, turn)
        plan = (receipt.get('batch_upload', {}).get('plan', {}) if receipt
                else checked_upload(root, task, reservation))
        prompt = (transfer_prompt(root, task, plan) if item.get('as_prepared') is True
                  else Path(item['sent_prompt']).resolve())
        if item.get('verified_anchor') is True and (
                plan.get('anchor') or not plan.get('uploaded_numbers')
                or item.get('uploaded_numbers') != plan['uploaded_numbers']):
            raise ValueError('Verify all uploaded_numbers on a full turn: ' + turn)
        if receipt:
            if item.get('verified_anchor') and not receipt.get('batch_upload', {}).get('verified_anchor'):
                raise ValueError('Cannot change an archived review: ' + turn)
            if digest != receipt['original']['sha256'] or web.sha(prompt) != receipt['sent_prompt']['sha256']:
                raise ValueError('Conflicting retry: ' + turn)
            continue
        evidence = None
        if plan.get('anchor') or 'uploaded_numbers' in item:
            if item.get('uploaded_numbers') != plan['uploaded_numbers']:
                raise ValueError('Confirm actual uploaded_numbers in original order: ' + turn)
        if 'upload' in reservation:
            evidence = dict(plan=plan, verified_anchor=item.get('verified_anchor') is True,
                            handoff_sha256=web.sha(path.parent / 'handoff.json'),
                            conversation_url=reservation['conversation_url'])
        if digest in seen:
            raise ValueError('Duplicate download, verify mapping: ' + turn)
        seen.add(digest)
        pending.append((path, image, turn, prompt, evidence))
    for path, image, turn, prompt, evidence in pending:
        web.collect(path, image, turn, prompt, root=root, batch_upload=evidence)
    return status(root, name, gallery=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('prepare', 'adopt', 'handoff', 'packet', 'collect', 'status', 'gallery', 'references'):
        command = commands.add_parser(action)
        command.add_argument('batch')
        if action in ('handoff', 'packet'):
            command.add_argument('--cards', action='store_true', help='Write local operator pages instead of printing prompts')
        if action == 'handoff':
            policy = command.add_mutually_exclusive_group()
            policy.add_argument('--full', action='store_true', help='Disable same-chat identity reuse')
            policy.add_argument('--reuse-from', metavar='TURN',
                                 help='Confirm prior full attachments in this chat and reuse unchanged subject refs')
        if action in ('prepare', 'adopt', 'handoff', 'packet'):
            command.add_argument('items', nargs='+', metavar={
                'prepare': 'BUNDLE_OR_DIR', 'adopt': 'RUN=TURN', 'packet': 'TURN',
                'handoff': 'TURN=CHAT_URL'}[action])
        if action == 'collect':
            command.add_argument('downloads', type=Path)
    args = parser.parse_args()
    root, name = web.ROOT, args.batch
    if args.action == 'prepare':
        paths = []
        for item in args.items:
            source = web.within(root, item)
            if source.is_dir():
                paths.extend(sorted(source.glob('*/reference_bundle.json')) or sorted(source.glob('*.json')))
            else:
                paths.append(source)
        result = prepare(root, name, paths)
    elif args.action == 'adopt':
        result = adopt(root, name, args.items)
    elif args.action == 'handoff':
        jobs = handoff(root, name, args.items, args.reuse_from, full=args.full)
        result = packet(root, name, [job['turn'] for job in jobs])
    elif args.action == 'packet':
        result = packet(root, name, args.items)
    elif args.action == 'collect':
        result = collect(root, name, web.load_json(args.downloads))
    else:
        result = status(root, name, gallery=args.action == 'gallery', references=args.action == 'references')
    if getattr(args, 'cards', False):
        result = write_cards(root, name, result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        sys.exit(f'Batch stopped: {error}')
