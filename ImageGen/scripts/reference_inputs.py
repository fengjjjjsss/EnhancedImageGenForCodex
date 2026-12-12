"""Prepare auditable ImageGen single-subject or scene input bundles. Never generates."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
from string import Template
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Shared/scripts'))
import yaml
from asset_lib import inside, image_valid, resolve_asset, resolve_subject, STYLE_ANALYSIS_FIELDS
from structure_assets import resolve as resolve_structure
import task_record

ROLES = ('subject', 'style', 'structure')
ROLE_INSTRUCTIONS = {
    'subject': '仅决定主体身份、物种、肢体数量、面部、外观、服装和不可变特征；不复制原动作、相机、构图、背景或原画风。',
    'style': '仅决定线条、明暗、配色关系、纹理、边缘、细节分布与照明表现；不复制画中人物/生物身份、服饰、动作、镜头或物件。',
    'structure': '仅决定动作、身体朝向、相机、透视、重心和基础空间布局；不复制木偶/草图材质、颜色、脸、服装、物种或额外肢体。',
}
PRIORITY = '用户明确的本次要求优先；冲突按维度处理：身份/物种/解剖拓扑以主体为准，动作/透视/相机以结构为准，美术表现以画风为准。画风不能改变身份标志色或肢体数量；结构不能把双足/四足/翼足数量强加给主体。画风的composition字段只用于节奏/留白，不覆盖结构相机或动作。不可同时满足的解剖要求必须记录冲突并向用户确认，不擅自补造肢体。'


def _check_anatomy(subject, structure):
    anatomy = subject.get('anatomy', {})
    if anatomy.get('human_pose_compatible') is False and structure['type'] == 'humanoid':
        raise ValueError('Non-humanoid subject is incompatible with a human skeleton reference')
    if anatomy.get('locomotor_legs') == 4 and anatomy.get('wings') == 2 and 'wyvern' in structure.get('tags', []):
        raise ValueError('Four legs plus independent wings cannot use a forelimb-wing wyvern structure')


def _select(root, profile, role, allow_candidates):
    refs = profile.get('reference_images' if role == 'structure' else 'references', [])
    if refs:
        return [{**ref, 'selection_status': 'approved'} for ref in sorted(refs, key=lambda r: r['priority'])]
    if not allow_candidates:
        return []
    selected = []
    for ref in profile.get('candidates', []):
        if not isinstance(ref, dict) or not ref.get('path'):
            continue
        provenance = ref.get('provenance', {})
        if provenance.get('license_status') not in {'verified', 'project_created'}:
            continue
        if ref.get('approved') is not False:
            raise ValueError('Candidate must explicitly have approved: false')
        image_valid(inside(root, ref['path']))
        selected.append({**ref, 'selection_status': 'unapproved_experiment'})
    return selected


def build_bundle(root, subject_id, style_id, structure_id, request, *, subject_reference_set=None, allow_candidates=False, allow_text_style=False, structure_text_only=False, transparent=False):
    root = root.resolve()
    if not isinstance(request, str) or not request.strip():
        raise ValueError('Non-empty request required')
    profiles = {
        'subject': resolve_subject(root, subject_id, subject_reference_set),
        'style': resolve_asset(root, 'style:' + style_id),
        'structure': resolve_structure(root, structure_id),
    }
    _check_anatomy(profiles['subject'], profiles['structure'])
    references, warnings, digests = [], [], {}
    role_counts = {}
    for role in ROLES:
        # Subject identity always requires approved references. Candidate opt-in only
        # permits style/structure studies, never an invented registered identity.
        selected = _select(root, profiles[role], role, allow_candidates and role != 'subject')
        if role == 'structure' and structure_text_only:
            selected = []
        if not selected:
            if role == 'style' and allow_text_style:
                warnings.append('画风没有选中图片；本次仅使用文字分析，不是完整三图输入验收。')
            elif role == 'structure' and structure_text_only:
                warnings.append('动作对照基线：仅使用相同结构文字描述，不传结构图片；不是三图输入验收。')
            else:
                raise ValueError(f'{role} has no eligible images; register/approve references first (candidate experiments require explicit opt-in)')
        role_counts[role] = len(selected)
        for ref in selected:
            path = inside(root, ref['path'])
            image_valid(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if ref.get('sha256') and ref['sha256'] != digest:
                raise ValueError('Reference content differs from registered source hash: ' + ref['path'])
            if digest in digests:
                raise ValueError(f'Duplicate image content across selections: {role} and {digests[digest]}; select distinct responsibility images')
            digests[digest] = role
            references.append({
                **ref, 'image_number': len(references) + 1, 'role': role,
                'asset_id': profiles[role]['id'], 'sha256': digest,
                'source_purpose': ref['purpose'], 'purpose': ROLE_INSTRUCTIONS[role],
            })
            if ref['selection_status'] != 'approved':
                warnings.append(f"Image {len(references)} 是待审核候选，仅供本次明确启用的实验，不自动入正式库。")
    subject, style, structure = (profiles[k] for k in ROLES)
    subject_fields = ('appearance', 'face', 'hair', 'iris_color', 'proportions', 'anatomy', 'clothing', 'accessories', 'palette', 'immutable_traits', 'mutable_traits', 'optional_elements', 'selected_reference_set', 'variant_description', 'form_description')
    style_fields = STYLE_ANALYSIS_FIELDS if style.get('analysis_version') == 2 else ('linework', 'coloring', 'lighting', 'palette', 'proportions', 'detail_density', 'avoid')
    def block(profile, fields):
        return yaml.safe_dump({key: profile[key] for key in fields if key in profile}, allow_unicode=True, sort_keys=False).strip()
    prompt = Template((root / 'ImageGen/prompt_template.md').read_text(encoding='utf-8')).substitute(
        request=request, priority=PRIORITY,
        reference_map='\n'.join(f"Image {ref['image_number']} [{ref['role']}]：{ref['purpose']}" for ref in references),
        subject_block=block(subject, subject_fields), style_block=block(style, style_fields),
        structure_block=block(structure, ('summary', 'camera_angle', 'body_orientation', 'limb_notes', 'perspective_notes')),
        warnings='\n'.join(warnings) if warnings else '所有选中输入均为正式批准参考；这不表示生成效果已通过验收。',
    ).strip()
    arguments = {'prompt': prompt, 'transparent_background': bool(transparent), 'referenced_image_paths': [str(inside(root, ref['path'])) for ref in references]}
    bundle = {
        'schema_version': 2, 'route': 'imagegen', 'subject_id': subject_id, 'style_id': style_id,
        'structure_id': structure_id, 'request': request, 'reference_priority': PRIORITY,
        'subject_reference_set': subject_reference_set,
        'structure_mode': 'text_only_baseline' if structure_text_only else 'image',
        'style_mode': 'image' if role_counts['style'] else 'text_only',
        'role_counts': role_counts, 'full_three_image_roles': all(role_counts.values()),
        'experimental': any(r['selection_status'] != 'approved' for r in references),
        'references': references, 'warnings': warnings, 'tool_arguments': arguments,
        'asset_versions': {f"{'character' if role == 'subject' else role}:{p['id']}": p['version'] for role, p in profiles.items()},
        'execution_status': 'not_called', 'generation_quality': 'not_tested',
    }
    validate_bundle(root, bundle)
    return bundle


def build_scene_bundle(root, scene_task, *, allow_candidates=False):
    """Organize existing registered identities and external scene receipts, not a renderer."""
    root = root.resolve()
    task = copy.deepcopy(scene_task)
    if not isinstance(task, dict) or task.get('schema_version') != 1:
        raise ValueError('Expected scene task schema_version: 1')
    request = task.get('request')
    instances = task.get('subject_instances')
    if not isinstance(request, str) or not request.strip() or not isinstance(instances, list) or not instances:
        raise ValueError('Scene task requires request and subject_instances')
    if not allow_candidates:
        raise ValueError('External scene is an unapproved candidate; explicit --allow-candidates required')
    scene = task.get('scene_reference', {})
    if scene.get('approved') is not False or scene.get('provenance', {}).get('license_status') not in {'verified', 'project_created'}:
        raise ValueError('Scene must be an explicitly unapproved, attributable candidate')
    def checked_file(ref, image=False):
        if not isinstance(ref, dict) or not isinstance(ref.get('path'), str) or not ref.get('sha256'):
            raise ValueError('Scene image/snapshot requires a relative path and sha256')
        path = inside(root, ref['path'])
        if hashlib.sha256(path.read_bytes()).hexdigest() != ref['sha256']:
            raise ValueError('Scene image/snapshot hash changed: ' + ref['path'])
        if image:
            image_valid(path)
        return path
    scene_path = checked_file(scene, image=True)
    snapshot_path = checked_file(scene.get('snapshot'))
    snapshot = json.loads(snapshot_path.read_text(encoding='utf-8'))
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get('instances'), list):
        raise ValueError('Scene snapshot requires an explicit instances list')
    if 'composition' in task:
        from composition_scene import validate_composition
        validate_composition(root, task['composition'], snapshot)
    snapshot_instances = snapshot['instances']
    if any(not isinstance(i, dict) or not i.get('instance_id') or not i.get('subject_id') for i in snapshot_instances):
        raise ValueError('Snapshot instances require instance_id and subject_id')
    snapshot_map = {i['instance_id']: i['subject_id'] for i in snapshot_instances}
    if len(snapshot_map) != len(snapshot_instances) or not snapshot.get('camera'):
        raise ValueError('Snapshot requires unique instance IDs and camera metadata')
    refs, mapped, versions, blocks, seen, ids = [], [], {}, [], {}, set()
    action_bindings = task.get('action_bindings', {})
    if not isinstance(action_bindings, dict) or set(action_bindings) - set(snapshot_map):
        raise ValueError('Action bindings must refer to scene instances')
    for instance in instances:
        if not isinstance(instance, dict):
            raise ValueError('Each subject instance must be a mapping')
        instance_id, subject_id = instance.get('instance_id'), instance.get('subject_id')
        if not isinstance(instance_id, str) or not instance_id.strip() or instance_id in ids or not isinstance(instance.get('position'), str) or not instance['position'].strip():
            raise ValueError('Instances require unique IDs and an explicit position/orientation description')
        ids.add(instance_id)
        if snapshot_map.get(instance_id) != subject_id:
            raise ValueError('Scene snapshot identity binding differs from task: ' + instance_id)
        profile = resolve_subject(root, subject_id, instance.get('reference_set'))
        if instance_id in action_bindings:
            from registered_actions import resolve_action, validate_tuning
            action = action_bindings[instance_id]
            current = resolve_action(root, action['action_id'], profile)
            # Revalidate source/profile metadata without rerunning Node or Blender.
            if action.get('binding') != current:
                raise ValueError('Registered action source or profile changed; prepare again')
            validate_tuning(current, action.get('tuning'))
            saved_action = next(i for i in snapshot_instances if i['instance_id'] == instance_id).get('action')
            if saved_action != action:
                raise ValueError('Action binding differs from rendered snapshot')
            versions['pose:' + action['action_id']] = current['profile_version']
        selected = _select(root, profile, 'subject', False)
        paths = instance.get('reference_paths')
        if paths is not None:
            if not isinstance(paths, list) or not paths or len(set(paths)) != len(paths) or not set(paths).issubset({r['path'] for r in selected}):
                raise ValueError('reference_paths must select approved images from this subject/set')
            selected = [r for r in selected if r['path'] in paths]
        if not selected:
            raise ValueError('Subject identity requires approved images: ' + str(subject_id))
        numbers = []
        for ref in selected:
            path = inside(root, ref['path']); image_valid(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if ref.get('sha256') and ref['sha256'] != digest:
                raise ValueError('Registered identity image changed: ' + ref['path'])
            if digest in seen:
                owner, number = seen[digest]
                if owner != subject_id:
                    raise ValueError('Same identity image cannot bind different subjects')
            else:
                number = len(refs) + 1
                refs.append({**ref, 'image_number': number, 'role': 'subject', 'asset_id': subject_id,
                             'sha256': digest, 'source_purpose': ref['purpose'], 'purpose': ROLE_INSTRUCTIONS['subject']})
                seen[digest] = subject_id, number
            numbers.append(number)
        versions['character:' + subject_id] = profile['version']
        mapped.append({'instance_id': instance_id, 'subject_id': subject_id, 'reference_set': instance.get('reference_set'),
                       'reference_image_numbers': numbers, 'position': instance['position']})
        fields = ('appearance', 'face', 'hair', 'iris_color', 'proportions', 'anatomy', 'clothing', 'immutable_traits', 'mutable_traits', 'selected_reference_set')
        blocks.append(yaml.safe_dump({'instance_id': instance_id, **{k: profile[k] for k in fields if k in profile}}, allow_unicode=True, sort_keys=False))
    if ids != set(snapshot_map):
        raise ValueError('Every scene instance must have exactly one task identity binding')
    # Optional project-authored, instance-bound pose close-ups supplement the
    # final layout image. They never replace approved subject identity inputs.
    pose_refs = task.get('pose_references', [])
    if not isinstance(pose_refs, list):
        raise ValueError('pose_references must be a list')
    for pose in pose_refs:
        if not isinstance(pose, dict) or pose.get('instance_id') not in ids:
            raise ValueError('Pose reference requires a bound scene instance')
        if pose.get('approved') is not False or pose.get('provenance', {}).get('license_status') not in {'verified', 'project_created'}:
            raise ValueError('Pose reference must be an attributable explicit candidate')
        if not isinstance(pose.get('purpose'), str) or not pose['purpose'].strip():
            raise ValueError('Pose reference requires its current action purpose')
        path = checked_file(pose, image=True)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen or digest == scene['sha256']:
            raise ValueError('Pose image duplicates an identity/pose/scene image')
        seen[digest] = 'pose:' + pose['instance_id'], len(refs) + 1
        refs.append({**pose, 'sha256': digest, 'image_number': len(refs) + 1,
                     'role': 'structure', 'selection_status': 'unapproved_experiment',
                     'purpose': '仅供实例 ' + pose['instance_id'] + ' 的局部关节动作：' + pose['purpose'] + '；不是身份、材质或整体布局参考。'})
    style_id = task.get('style_id')
    style_block = '未选择独立画风资产。'
    style_warning = '未选择画风资产；按本次需求组织画风，不计三类参考联合验收。'
    if style_id:
        style = resolve_asset(root, 'style:' + style_id)
        versions['style:' + style_id] = style['version']
        style_block = yaml.safe_dump({k:style[k] for k in ('id','version',*STYLE_ANALYSIS_FIELDS) if k in style},allow_unicode=True,sort_keys=False)
        selected_style = _select(root, style, 'style', allow_candidates)
        style_warning = '画风来自已注册配置；无批准图片时为文字或明确候选实验，不能冒充已验收画风。'
        for ref in selected_style:
            path = inside(root, ref['path']); image_valid(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if (ref.get('sha256') and ref['sha256'] != digest) or digest in seen or digest == scene['sha256']:
                raise ValueError('Style image changed or duplicates another role')
            seen[digest] = style_id, len(refs)+1
            refs.append({**ref,'sha256':digest,'image_number':len(refs)+1,'role':'style','asset_id':style_id,
                         'source_purpose':ref['purpose'],'purpose':ROLE_INSTRUCTIONS['style']})
    if scene['sha256'] in seen:
        raise ValueError('Scene image cannot double as an identity image')
    refs.append({'path': scene['path'], 'sha256': scene['sha256'], 'image_number': len(refs) + 1,
                 'role': 'structure', 'purpose': ROLE_INSTRUCTIONS['structure'], 'approved': False,
                 'selection_status': 'unapproved_experiment', 'provenance': scene['provenance']})
    warnings = ['整体场景为待审核视觉参考，不是骨骼硬约束或ControlNet；姿势／相机可复现不表示生成质量已通过。',
                style_warning]
    prompt = Template((root / 'ImageGen/prompt_template.md').read_text(encoding='utf-8')).substitute(
        request=request, priority=PRIORITY,
        reference_map='\n'.join(f"Image {r['image_number']} [{r['role']}]：{r['purpose']}" for r in refs),
        subject_block='\n'.join(blocks), style_block=style_block,
        structure_block=yaml.safe_dump({'subject_instances': mapped, 'instruction': '以最后一张整体场景图组织相对位置、尺度、动作和相机；不复制中性几何材质。'}, allow_unicode=True, sort_keys=False),
        warnings='\n'.join(warnings)).strip()
    return {'schema_version': 3, 'mode': 'scene', 'route': 'imagegen', 'scene_task': task,
            'allow_candidates': True, 'subject_id': None, 'style_id': style_id, 'structure_id': None,
            'request': request, 'subject_instances': mapped, 'references': refs, 'asset_versions': versions,
            'experimental': True, 'warnings': warnings, 'full_three_image_roles': False,
            'tool_arguments': {'prompt': prompt, 'transparent_background': False,
                               'referenced_image_paths': [str(inside(root, r['path'])) for r in refs]},
            'execution_status': 'not_called', 'generation_quality': 'not_tested'}


def validate_bundle(root, bundle):
    """Verify the exact image ordering/content before a manual built-in tool call."""
    if bundle.get('schema_version') == 3 and bundle.get('mode') == 'scene':
        expected = build_scene_bundle(root, bundle['scene_task'], allow_candidates=bundle.get('allow_candidates', False))
        if bundle != expected:
            raise ValueError('Scene inputs, registration, versions, prompt or mapping changed; prepare again')
        return True
    if bundle.get('schema_version') != 2 or bundle.get('route') != 'imagegen':
        raise ValueError('Expected I-V0.2 ImageGen reference bundle')
    refs = bundle['references']
    args = bundle['tool_arguments']
    profiles = {
        'subject': resolve_subject(root, bundle['subject_id'], bundle.get('subject_reference_set')),
        'style': resolve_asset(root, 'style:' + bundle['style_id']),
        'structure': resolve_structure(root, bundle['structure_id']),
    }
    _check_anatomy(profiles['subject'], profiles['structure'])
    expected_versions = {f"{'character' if role == 'subject' else role}:{p['id']}": p['version'] for role, p in profiles.items()}
    if bundle['asset_versions'] != expected_versions:
        raise ValueError('Registered asset versions changed; prepare again')
    if set(args) != {'prompt', 'transparent_background', 'referenced_image_paths'} or not args['prompt'].strip() or type(args['transparent_background']) is not bool:
        raise ValueError('Invalid current built-in tool argument schema')
    if len(refs) != len(args['referenced_image_paths']):
        raise ValueError('Image argument/order mismatch')
    counts = dict.fromkeys(ROLES, 0)
    seen = set()
    for index, (ref, arg) in enumerate(zip(refs, args['referenced_image_paths']), 1):
        if ref['role'] not in ROLES or ref['image_number'] != index:
            raise ValueError('Invalid role/image number')
        if ref.get('selection_status') not in {'approved', 'unapproved_experiment'} or ref.get('approved') is not (ref['selection_status'] == 'approved'):
            raise ValueError('Selection/approval mismatch')
        if ref['role'] == 'subject' and ref['selection_status'] != 'approved':
            raise ValueError('Subject identity requires approved images')
        role = ref['role']
        profile = profiles[role]
        collection = ('reference_images' if role == 'structure' else 'references') if ref['selection_status'] == 'approved' else 'candidates'
        registered = [item for item in profile.get(collection, []) if item.get('path') == ref['path']]
        if len(registered) != 1 or ref['asset_id'] != profile['id'] or registered[0].get('approved') is not ref['approved']:
            raise ValueError('Reference is not in the registered approval collection; prepare again')
        original = registered[0]
        if ref.get('source_purpose') != original['purpose'] or ref.get('provenance') != original.get('provenance') or ref['purpose'] != ROLE_INSTRUCTIONS[role]:
            raise ValueError('Reference role/provenance differs from registration')
        if ref['selection_status'] != 'approved' and original.get('provenance', {}).get('license_status') not in {'verified', 'project_created'}:
            raise ValueError('Candidate source is not eligible')
        path = inside(root, ref['path'])
        if str(path) != arg or hashlib.sha256(path.read_bytes()).hexdigest() != ref['sha256']:
            raise ValueError('Reference content/path changed after preparation')
        image_valid(path)
        if ref['sha256'] in seen:
            raise ValueError('Duplicate reference content')
        seen.add(ref['sha256'])
        counts[ref['role']] += 1
    if bundle.get('structure_mode') not in {'image', 'text_only_baseline'}:
        raise ValueError('Unknown structure input mode')
    if bundle.get('style_mode') not in {'image', 'text_only'} or (bundle['style_mode'] == 'image') != bool(counts['style']):
        raise ValueError('Style image/text mode mismatch')
    if bundle['experimental'] != any(r['selection_status'] != 'approved' for r in refs):
        raise ValueError('Experimental flag mismatch')
    if (bundle['structure_mode'] == 'image' and not counts['structure']) or (bundle['structure_mode'] == 'text_only_baseline' and counts['structure']):
        raise ValueError('Structure image/baseline mode mismatch')
    if counts != bundle['role_counts'] or bool(all(counts.values())) != bundle['full_three_image_roles'] or not counts['subject']:
        raise ValueError('Role counts or required images mismatch')
    return True


def save_bundle(root, bundle):
    root = root.resolve()
    validate_bundle(root, bundle)
    task_id = str(uuid.uuid4())
    directory = root / 'ImageGen/outputs/drafts' / task_id
    directory.mkdir(parents=True, exist_ok=False)
    record_path = root / 'ImageGen/outputs/records' / (task_id + '.yaml')
    try:
        record = yaml.safe_load((root / 'templates/generation_record.yaml').read_text(encoding='utf-8'))
        record.update(task_id=task_id, created_at=datetime.now(timezone.utc).isoformat(), request=bundle['request'], route='imagegen', character_id=bundle['subject_id'], subject_reference_set=bundle.get('subject_reference_set'), style_id=bundle['style_id'], structure_id=bundle['structure_id'], prompt=bundle['tool_arguments']['prompt'], tool_arguments=bundle['tool_arguments'], references=bundle['references'], asset_versions=bundle['asset_versions'], reference_contract_version=bundle['schema_version'])
        if bundle.get('mode') == 'scene':
            record['subject_instances'] = bundle['subject_instances']
            record['scene_snapshot'] = bundle['scene_task']['scene_reference']['snapshot']
            record['reference_bundle_mode'] = 'scene'
        # engine remains null and outputs empty: preparation is never a tool invocation.
        task_record.validate(record, root)
        (directory / 'raw').mkdir()
        (directory / 'processed').mkdir()
        (directory / 'reference_bundle.json').write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        (directory / 'prompt.txt').write_text(bundle['tool_arguments']['prompt'] + '\n', encoding='utf-8')
        record_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_record = directory / 'generation_record.yaml.tmp'
        temporary_record.write_text(yaml.safe_dump(record, allow_unicode=True, sort_keys=False), encoding='utf-8')
        if record_path.exists():
            raise FileExistsError('Record already exists; refusing to overwrite')
        temporary_record.replace(record_path)
    except Exception:
        shutil.rmtree(directory)
        raise
    return directory, record_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('list-actions', help='List registered pose execution support without generating')
    composition = sub.add_parser('prepare-composition', help='Execute a complete Agent creative brief with registered rigs; never generates')
    composition.add_argument('--plan', type=Path, required=True)
    composition.add_argument('--blender')
    composition.add_argument('--allow-candidates', action='store_true')
    prepare = sub.add_parser('prepare')
    prepare.add_argument('--subject', required=True)
    prepare.add_argument('--subject-set', dest='subject_reference_set', help='Explicit appearance/form set; never mixes all collected variants')
    prepare.add_argument('--style', required=True)
    prepare.add_argument('--structure', required=True)
    prepare.add_argument('--request', required=True)
    prepare.add_argument('--allow-candidates', action='store_true', help='Explicit experimental style/structure opt-in; never auto approves')
    prepare.add_argument('--allow-text-style', action='store_true', help='Allow text-only style; cannot pass full three-image acceptance')
    prepare.add_argument('--structure-text-only', action='store_true', help='Matched action baseline: same structure text, no structure image')
    prepare.add_argument('--transparent', action='store_true')
    scene = sub.add_parser('prepare-scene', help='Prepare registered identities and a hashed external scene; never generates')
    scene.add_argument('--task', type=Path, required=True)
    scene.add_argument('--allow-candidates', action='store_true', help='Explicit opt-in for an unapproved external scene reference')
    daily = sub.add_parser('prepare-daily', help='Reuse a pinned scene preset and registered identities; optional cached template transforms')
    daily.add_argument('--preset', type=Path, required=True)
    daily.add_argument('--request', required=True)
    daily.add_argument('--adjustments', type=Path, help='YAML with instance transforms and camera parameters')
    daily.add_argument('--action', action='append', default=[], metavar='INSTANCE=POSE', help='Select an executable registered pose for an instance; repeat for multiple instances')
    daily.add_argument('--blender', help='Installed Blender executable; only needed for a first transformed render')
    daily.add_argument('--allow-candidates', action='store_true')
    check = sub.add_parser('validate')
    check.add_argument('bundle', type=Path)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve()
        if args.command == 'list-actions':
            from registered_actions import list_actions
            print(json.dumps(list_actions(root), ensure_ascii=False, indent=2))
        elif args.command == 'validate':
            validate_bundle(root, json.loads(args.bundle.read_text(encoding='utf-8')))
            print('Reference ordering, roles and hashes verified; generation not invoked.')
        elif args.command == 'prepare-composition':
            if not args.allow_candidates:
                raise ValueError('Neutral blockouts are candidates; --allow-candidates required')
            from composition_scene import prepare_composition
            task, receipt = prepare_composition(root, yaml.safe_load(args.plan.read_text(encoding='utf-8')), blender=args.blender)
            bundle = build_scene_bundle(root, task, allow_candidates=True)
            directory, record = save_bundle(root, bundle)
            print(json.dumps({'directory':str(directory), 'record':str(record), 'composition':receipt},ensure_ascii=False,indent=2))
        elif args.command == 'prepare-daily':
            if not args.allow_candidates:
                raise ValueError('Daily scene templates remain candidates; --allow-candidates required')
            from daily_scene import prepare_daily
            preset = yaml.safe_load(args.preset.read_text(encoding='utf-8'))
            adjustments = yaml.safe_load(args.adjustments.read_text(encoding='utf-8')) if args.adjustments else None
            if args.action:
                adjustments = {} if adjustments is None else adjustments
                if not isinstance(adjustments, dict) or not isinstance(adjustments.setdefault('instances', {}), dict):
                    raise ValueError('Expected adjustment mapping with instances')
                for binding in args.action:
                    iid, separator, pose = binding.partition('=')
                    if not separator or not iid or not pose:
                        raise ValueError('--action expects INSTANCE=POSE')
                    instance = adjustments['instances'].setdefault(iid, {})
                    if not isinstance(instance, dict) or 'action' in instance:
                        raise ValueError('Duplicate/conflicting action for instance: ' + iid)
                    instance['action'] = pose
            task, receipt = prepare_daily(root, preset, args.request, adjustments, blender=args.blender)
            bundle = build_scene_bundle(root, task, allow_candidates=True)
            directory, record = save_bundle(root, bundle)
            (directory / 'daily_preparation.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
            print(json.dumps({'directory': str(directory), 'record': str(record), 'preparation': receipt, 'generation': 'not_called'}, ensure_ascii=False, indent=2))
        elif args.command == 'prepare-scene':
            bundle = build_scene_bundle(root, yaml.safe_load(args.task.read_text(encoding='utf-8')), allow_candidates=args.allow_candidates)
            directory, record = save_bundle(root, bundle)
            print(json.dumps({'directory': str(directory), 'record': str(record), 'instances': len(bundle['subject_instances']), 'warnings': bundle['warnings'], 'generation': 'not_called'}, ensure_ascii=False, indent=2))
        else:
            bundle = build_bundle(root, args.subject, args.style, args.structure, args.request, subject_reference_set=args.subject_reference_set, allow_candidates=args.allow_candidates, allow_text_style=args.allow_text_style, structure_text_only=args.structure_text_only, transparent=args.transparent)
            directory, record = save_bundle(root, bundle)
            print(json.dumps({'directory': str(directory), 'record': str(record), 'full_three_image_roles': bundle['full_three_image_roles'], 'warnings': bundle['warnings'], 'generation': 'not_called'}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
