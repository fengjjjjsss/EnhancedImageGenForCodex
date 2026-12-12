"""Inspect/export one shared subject appearance for either drawing route; never generates."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from asset_lib import ROOT, inside, resolve_subject


def export_subject(root, subject_id, reference_set=None):
    profile = resolve_subject(root, subject_id, reference_set)
    references = []
    for ref in sorted(profile['references'], key=lambda r: r['priority']):
        path = inside(root, ref['path'])
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if ref.get('sha256') and ref['sha256'] != digest:
            raise ValueError('Registered reference SHA256 mismatch: ' + ref['path'])
        references.append({**ref, 'absolute_path': str(path), 'sha256': digest})
    return {'schema_version': 1, 'subject_id': subject_id, 'subject_reference_set': reference_set,
            'profile': {k: v for k, v in profile.items() if k not in {'reference_sets', 'references'}},
            'references': references, 'available_reference_sets': list(profile.get('reference_sets', {})),
            'generation_invoked': False, 'note': 'Engine-neutral input. Explicitly choose a set; upload images to a local workflow or pass real images to ImageGen.'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('subject_id')
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--reference-set')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    try:
        payload = json.dumps(export_subject(args.root.resolve(), args.subject_id, args.reference_set), ensure_ascii=False, indent=2) + '\n'
        if args.output:
            with args.output.open('x', encoding='utf-8') as stream:
                stream.write(payload)
            print(args.output)
        else:
            print(payload)
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
