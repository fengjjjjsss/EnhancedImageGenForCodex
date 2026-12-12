"""Create and validate honest image-generation records; never calls a model."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import uuid

import yaml
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
STATES = {'prepared', 'running', 'generated', 'saved', 'approved', 'blocked', 'failed'}


def local_path(root, value):
    if not isinstance(value, str) or not value or Path(value).is_absolute() or Path(value).drive:
        raise ValueError('路径必须是非空项目相对路径')
    path = (root / value).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('路径越出项目根目录')
    return path


def validate(record, root):
    if not isinstance(record, dict):
        raise ValueError('记录必须是 YAML 映射')
    required = yaml.safe_load((root / 'templates/generation_record.yaml').read_text(encoding='utf-8'))
    missing = set(required) - set(record)
    if missing:
        raise ValueError('缺少字段: ' + ', '.join(sorted(missing)))
    if record['schema_version'] != 1:
        raise ValueError('schema_version 必须是 1')
    uuid.UUID(record['task_id'])
    datetime.fromisoformat(record['created_at'])
    if not isinstance(record['request'], str) or not record['request'].strip():
        raise ValueError('request 不能为空')
    if record['status'] not in STATES:
        raise ValueError('未知任务状态')
    for key in ('references', 'outputs', 'postprocessing'):
        if not isinstance(record[key], list):
            raise ValueError(key + ' 必须是列表')
    if not isinstance(record['tool_arguments'], dict) or not isinstance(record['asset_versions'], dict):
        raise ValueError('tool_arguments/asset_versions 必须是映射')
    if type(record['user_confirmed']) is not bool:
        raise ValueError('user_confirmed 必须是布尔值')
    if record.get('structure_id') is not None:
        from structure_assets import resolve
        resolve(root, record['structure_id'])
    if record.get('subject_reference_set') is not None:
        from asset_lib import resolve_subject
        resolve_subject(root, record['character_id'], record['subject_reference_set'])
    for group, field in [('characters', 'character_id'), ('styles', 'style_id'), ('poses', 'pose_id')]:
        asset_id = record[field]
        if asset_id is not None:
            registry = yaml.safe_load((root / 'assets' / group / 'registry.yaml').read_text(encoding='utf-8'))
            if not any(item['id'] == asset_id for item in registry['assets']):
                raise ValueError('未注册资产: ' + str(asset_id))
    for ref in record['references']:
        if not isinstance(ref, dict) or not isinstance(ref.get('purpose'), str) or not ref['purpose'].strip():
            raise ValueError('参考图需要 path/purpose')
        if ref.get('source') == 'conversation' and ref.get('path') is None:
            if type(ref.get('image_number')) is not int or ref['image_number'] < 1 or not ref.get('note'):
                raise ValueError('会话引用需要 image_number 和归档限制 note')
        else:
            with Image.open(local_path(root, ref.get('path'))) as image:
                image.verify()
    for output in record['outputs']:
        if not isinstance(output, dict) or output.get('role') not in {'raw', 'processed', 'approved'}:
            raise ValueError('输出需要 path 及 raw/processed/approved role')
        with Image.open(local_path(root, output.get('path'))) as image:
            image.verify()
    for operation in record['postprocessing']:
        if not isinstance(operation, dict) or not operation.get('operation') or not isinstance(operation.get('parameters'), dict):
            raise ValueError('后处理需要 operation/parameters/input/output')
        for key in ('input', 'output'):
            if not local_path(root, operation.get(key)).is_file():
                raise ValueError('后处理文件不存在')
    if record['status'] in {'running', 'generated', 'saved', 'approved'}:
        if not record['engine'] or not isinstance(record['prompt'], str) or not record['prompt'].strip():
            raise ValueError('已调用任务必须记录实际 engine 和 prompt')
    if record['status'] in {'saved', 'approved'}:
        if not any(item['role'] == 'raw' for item in record['outputs']):
            raise ValueError('已保存任务必须保留 raw 原始图片')
    if record['status'] in {'blocked', 'failed'} and not record['error']:
        raise ValueError('失败或受阻任务必须说明 error')
    if record['status'] == 'approved':
        if not record['user_confirmed'] or not record['reviewed_at'] or not record['approval_note']:
            raise ValueError('审核通过需用户确认、时间及说明')
        datetime.fromisoformat(record['reviewed_at'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('create', help='生成 UUID 与 prepared YAML 记录')
    create.add_argument('--request', required=True)
    create.add_argument('--route', choices=['imagegen', 'comfyui', 'shared'])
    check = sub.add_parser('validate', help='校验记录内容、引用和实际输出文件')
    check.add_argument('record', type=Path)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == 'create':
            data = yaml.safe_load((root / 'templates/generation_record.yaml').read_text(encoding='utf-8'))
            data.update(task_id=str(uuid.uuid4()), created_at=datetime.now(timezone.utc).isoformat(), request=args.request)
            validate(data, root)
            route = {'imagegen': 'ImageGen', 'comfyui': 'ComfyUI', 'shared': 'Shared'}.get(args.route)
            if route:
                data['route'] = args.route
            path = root / (route or '.') / 'outputs/records' / (data['task_id'] + '.yaml')
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('x', encoding='utf-8') as handle:
                yaml.safe_dump(data, handle, allow_unicode=True, sort_keys=False)
            print(path)
        else:
            validate(yaml.safe_load(args.record.read_text(encoding='utf-8')), root)
            print('记录校验通过')
        return 0
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as error:
        print('错误: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
