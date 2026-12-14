"""Build an offline gallery from verified web_task.collect receipts."""
from __future__ import annotations

import hashlib
from html import escape
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'Shared/scripts'))
from postprocess import build_model_review

MAX_BYTES = 350_000


def _write_changed(path, content):
    data = content.encode('utf-8')
    if path.is_file() and path.read_bytes() == data:
        return
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_bytes(data)
        staged.replace(path)


def _preview(path, sources, hashes, cached):
    if (isinstance(cached, dict) and cached.get('inputs') == hashes and path.is_file()
            and 0 < path.stat().st_size <= MAX_BYTES
            and hashlib.sha256(path.read_bytes()).hexdigest() == cached.get('sha256')):
        return cached, False
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        report = build_model_review(sources, staged, columns=2, cell_size=768, max_bytes=MAX_BYTES)
        if [s['sha256'] for s in report['sources']] != hashes:
            raise ValueError('Original changed since receipt verification')
        digest = hashlib.sha256(staged.read_bytes()).hexdigest()
        staged.replace(path)
    return {'inputs': hashes, 'sha256': digest}, True


def reference_pages(root, directory, inputs):
    """Show each distinct reference once, preserving first-use order and its labels."""
    previews = directory / 'references'
    if previews.resolve() != previews:
        raise ValueError('Reference preview directory redirected')
    previews.mkdir(exist_ok=True)
    cache = previews / 'pages.json'
    try:
        previous = json.loads(cache.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        previous = {}
    if not isinstance(previous, dict):
        previous = {}
    pages = {}
    rebuilt = 0
    distinct = {}
    for turn, ref in inputs:
        entry = distinct.setdefault(ref['sha256'], dict(path=ref['path'], uses=[]))
        entry['uses'].append([turn, ref['image_number'], ref['role']])
    hashes = list(distinct)
    for start in range(0, len(hashes), 4):
        group = hashes[start:start + 4]
        path = previews / f'page-{start // 4 + 1:03d}.jpg'
        sources = [root / distinct[h]['path'] for h in group]
        page, changed = _preview(path, sources, group, previous.get(path.name))
        pages[path.name] = {**page, 'cells': [distinct[h] for h in group]}
        rebuilt += changed
    _write_changed(cache, json.dumps(pages, ensure_ascii=False, indent=2) + '\n')
    return dict(map=cache.relative_to(root).as_posix(), pages=len(pages), rebuilt=rebuilt)


def build_gallery(root: Path, directory: Path, receipts: list[dict]) -> dict:
    """Keep input order and regenerate only pages whose original hashes changed."""
    root, directory = root.resolve(), directory.resolve()
    previews = directory / 'previews'
    if previews.resolve().parent != directory:
        raise ValueError('Preview directory escapes batch directory')
    previews.mkdir(exist_ok=True)
    cache = previews / 'gallery.json'
    try:
        previous = json.loads(cache.read_text(encoding='utf-8'))
        if not isinstance(previous, dict):
            previous = {}
    except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError):
        previous = {}
    pages = {}
    rebuilt = 0
    html = [
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>批次画廊</title><style>body{margin:2em auto;padding:0 1em;max-width:960px;'
        'font:16px/1.6 system-ui;background:#16191e;color:#eee}img{width:100%}'
        'a{color:#95d8ff}li{overflow-wrap:anywhere}section{margin:2em 0}</style>',
        f'<h1>{escape(directory.name)}</h1><p>共 {len(receipts)} 张候选图 · 待人工审核</p>',
    ]

    def url(path):
        return quote(Path(os.path.relpath(path, directory)).as_posix())

    for start in range(0, len(receipts), 4):
        group = receipts[start:start + 4]
        number = start // 4 + 1
        preview = previews / f'page-{number:03d}.jpg'
        sources = [root / r['original']['path'] for r in group]
        hashes = [r['original']['sha256'] for r in group]
        pages[preview.name], changed = _preview(
            preview, sources, hashes, previous.get(preview.name, {}))
        rebuilt += changed
        html.append(f'<section><h2>第 {number} 页</h2>'
                    f'<img loading="lazy" src="{url(preview)}" alt="第 {number} 页预览"><ol>')
        for receipt, original in zip(group, sources):
            turn = receipt['turn_id']
            record = (root / receipt['task']['path']).parent / 'turns' / f'{turn}.json'
            label = escape(f"{receipt['run']} / {turn}")
            html.append(f'<li>{label} · <a href="{url(original)}">原图</a> · '
                        f'<a href="{url(record)}">回执</a></li>')
        html.append('</ol></section>')
    html.append('</html>')
    index = directory / 'index.html'
    _write_changed(cache, json.dumps(pages, indent=2) + '\n')
    _write_changed(index, '\n'.join(html) + '\n')
    return {'index': index.relative_to(root).as_posix(), 'images': len(receipts),
            'pages': len(pages), 'rebuilt': rebuilt}
