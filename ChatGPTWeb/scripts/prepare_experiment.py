"""Prepare experiment groups offline; never generate images or delete chats.

Paths in the JSON config are relative to the project root. Each group contains
run, prepared and optionally session_mode. Experiments default to ephemeral;
an explicit group mode overrides the experiment mode.
"""
from __future__ import annotations

import argparse
import json
import sys

from web_task import ROOT, SESSION_MODES, load_json, prepare, safe_id, within


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--session-mode', choices=SESSION_MODES,
                        help='Default for groups without an explicit mode')
    args = parser.parse_args(argv)
    try:
        config = load_json(within(ROOT, args.config))
        if not isinstance(config, dict):
            raise ValueError('Experiment config must be a JSON object')
        default = args.session_mode if args.session_mode is not None else config.get('session_mode', 'ephemeral')
        if default not in SESSION_MODES:
            raise ValueError('session_mode must be batch or ephemeral')
        groups = config['groups']
        if not isinstance(groups, list) or not groups:
            raise ValueError('groups must be a non-empty list')
        runs = set()
        # Validate group settings before writing; existing run outputs never overwrite.
        for group in groups:
            if not isinstance(group, dict):
                raise ValueError('Each group must be a JSON object')
            run = safe_id(group['run'])
            if run in runs:
                raise ValueError('Duplicate run: ' + run)
            runs.add(run)
            if group.get('session_mode', default) not in SESSION_MODES:
                raise ValueError('session_mode must be batch or ephemeral')
            within(ROOT, group['prepared'])
        for group in groups:
            result = prepare(group['prepared'], group['run'],
                             session_mode=group.get('session_mode', default))
            print(json.dumps({'run': group['run'], 'task': str(result)}, ensure_ascii=False), flush=True)
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'prepare_experiment: {exc}; already prepared groups are retained', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
