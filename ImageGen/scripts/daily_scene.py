"""Reuse a pinned neutral scene; optional deterministic transforms, never generates."""
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import uuid

from asset_lib import inside, image_valid


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vector(value):
    if not isinstance(value, list) or len(value) != 3 or any(type(n) not in (int, float) or not math.isfinite(n) for n in value):
        raise ValueError('Expected three finite numbers')
    return value


def prepare_daily(root, preset, request, adjustments=None, *, blender=None):
    """Return a normal scene task plus a cache receipt. Approval stays unchanged."""
    from reference_inputs import build_scene_bundle
    root = root.resolve()
    if not isinstance(preset, dict) or preset.get('schema_version') != 1:
        raise ValueError('Expected daily preset schema_version: 1')
    task = copy.deepcopy(preset['scene_task'])
    if not isinstance(request, str) or not request.strip():
        raise ValueError('Non-empty daily request required')
    task['request'] = request
    # Check identity registration, licensing, image and snapshot hashes before rendering.
    build_scene_bundle(root, task, allow_candidates=True)
    adjustments = copy.deepcopy({} if adjustments is None else adjustments)
    if not isinstance(adjustments, dict) or set(adjustments) - {'instances', 'camera'}:
        raise ValueError('Only instances and camera adjustments are supported')
    if not adjustments:
        return task, {'mode': 'reuse_existing', 'rendered': False}
    template = preset['template']
    model = inside(root, template['path'])
    if digest(model) != template['sha256']:
        raise ValueError('Pinned scene template changed')
    bindings = template['object_prefixes']
    instance_ids = {i['instance_id'] for i in task['subject_instances']}
    if set(bindings) != instance_ids or any(not isinstance(p, str) or not p for p in bindings.values()):
        raise ValueError('Template object prefixes must bind every instance uniquely')
    if any(a.startswith(b) for ka, a in bindings.items() for kb, b in bindings.items() if ka != kb):
        raise ValueError('Template object prefixes overlap')
    changes = adjustments.get('instances', {})
    if not isinstance(changes, dict) or set(changes) - instance_ids:
        raise ValueError('Unknown instance adjustment')
    # Keep the template's registered base actions during camera/layout-only renders.
    actions = copy.deepcopy(task.get('action_bindings', {}))
    for iid, change in changes.items():
        if not isinstance(change, dict) or set(change) - {'translation', 'yaw_degrees', 'scale', 'action', 'tuning'}:
            raise ValueError('Supported transforms: translation, yaw_degrees, scale, registered action and tuning; no joint solver')
        if 'action' in change or 'tuning' in change:
            from registered_actions import export_action
            from asset_lib import resolve_subject
            instance = next(i for i in task['subject_instances'] if i['instance_id'] == iid)
            action_id = change.get('action', actions.get(iid, {}).get('action_id'))
            if not action_id:
                raise ValueError('Tuning needs an explicit or inherited registered action')
            actions[iid] = export_action(root, action_id, resolve_subject(root, instance['subject_id'], instance.get('reference_set')), tuning=change.get('tuning'))
            if template.get('rigs', {}).get(iid, {}).get('rig_type') != actions[iid]['rig_type']:
                raise ValueError('Action needs a compatible prebuilt rig template: ' + iid)
        vector(change.get('translation', [0, 0, 0]))
        for key, default in [('yaw_degrees', 0), ('scale', 1)]:
            n = change.get(key, default)
            if type(n) not in (int, float) or not math.isfinite(n) or (key == 'scale' and n <= 0):
                raise ValueError('Invalid finite transform or positive scale')
    camera = adjustments.get('camera', {})
    if any(template.get('rigs', {}).get(iid, {}).get('rig_type') != action['rig_type'] for iid, action in actions.items()):
        raise ValueError('Inherited action needs a compatible prebuilt rig template')
    if not isinstance(camera, dict) or set(camera) - {'position', 'target', 'lens_mm'}:
        raise ValueError('Supported camera settings: position, target, lens_mm')
    for key in ('position', 'target'):
        if key in camera: vector(camera[key])
    lens = camera.get('lens_mm', 50)
    if type(lens) not in (float, int) or not math.isfinite(lens) or lens <= 0:
        raise ValueError('Camera lens must be positive and finite')
    script = root / 'ImageGen/scripts/render_daily_scene.py'
    config = {'template': str(model), 'template_sha256': template['sha256'],
              'snapshot': json.loads(inside(root, task['scene_reference']['snapshot']['path']).read_text(encoding='utf-8')),
              'object_prefixes': bindings, 'adjustments': adjustments, 'renderer_sha256': digest(script),
              'rig_helper_sha256': digest(root / 'ImageGen/scripts/humanoid_rig_geometry.py') if actions else None,
              'rigs': template.get('rigs', {}), 'actions': actions}
    key = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    cache = root / 'ImageGen/outputs/scene_cache' / key
    manifest_path = cache / 'receipt.json'
    rendered = False
    if not manifest_path.exists():
        if not blender or not Path(blender).is_file():
            raise ValueError('First render requires --blender pointing to the installed executable')
        work = cache.parent / (key + '.pending-' + uuid.uuid4().hex)
        work.mkdir(parents=True)
        config['output'] = str(work)
        config_path = work / 'config.json'
        config_path.write_text(json.dumps(config), encoding='utf-8')
        try:
            with (work / 'render.log').open('w', encoding='utf-8') as log:
                result = subprocess.run([str(blender), '--background', '--factory-startup', '--disable-autoexec', '--python', str(script), '--', str(config_path)], stdout=log, stderr=subprocess.STDOUT, timeout=300)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('Blender timed out; evidence retained in ' + str(work)) from exc
        if result.returncode or not (work / 'snapshot.json').exists():
            raise ValueError('Blender export failed; evidence retained in ' + str(work))
        image_valid(work / 'scene.png')
        receipt = {'cache_key': key, 'template_sha256': template['sha256'], 'renderer_sha256': digest(script),
                   'blender_executable': str(blender), 'files': {name: digest(work / name) for name in ('scene.png', 'snapshot.json')}}
        (work / 'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
        work.rename(cache)
        rendered = True
    receipt = json.loads(manifest_path.read_text(encoding='utf-8'))
    if receipt['cache_key'] != key or any(digest(cache / name) != receipt['files'][name] for name in ('scene.png', 'snapshot.json')):
        raise ValueError('Cached render changed; refusing to use it')
    scene = task['scene_reference']
    scene.update(path=(cache / 'scene.png').relative_to(root).as_posix(), sha256=receipt['files']['scene.png'])
    scene['snapshot'] = {'path': (cache / 'snapshot.json').relative_to(root).as_posix(), 'sha256': receipt['files']['snapshot.json']}
    scene['provenance'] = {**scene['provenance'], 'source_path': 'ImageGen/scripts/render_daily_scene.py',
                           'template': template, 'adjustments': adjustments, 'cache_key': key}
    if actions:
        task['action_bindings'] = actions
    for instance in task['subject_instances']:
        change = changes.get(instance['instance_id'])
        if change:
            instance['position'] += '; 本次相对模板的世界空间变换：' + json.dumps(change, ensure_ascii=False)
        if instance['instance_id'] in actions:
            # Replace stale template action text; keep scene placement as supplied by the preset.
            description = {k: v for k, v in actions[instance['instance_id']]['description'].items() if k not in {'camera', 'framing', 'coordinate_convention', 'default_view_id'}}
            instance['position'] = '保留模板该实例的位置与朝向；执行已注册动作：' + json.dumps(description, ensure_ascii=False) + '; 整体变换：' + json.dumps(change, ensure_ascii=False)
    return task, {'mode': 'transformed_template', 'rendered': rendered, 'cache_key': key,
                  'receipt': manifest_path.relative_to(root).as_posix()}
