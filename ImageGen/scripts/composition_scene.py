"""Portable creative brief -> cached neutral blockout -> existing scene bundle.

The Agent writes the brief. This module validates and executes it, never calls a
generator, scores aesthetics, infers anatomy from pixels, or retargets creatures.
"""
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import uuid
import yaml

from asset_lib import inside, resolve_subject
from registered_actions import export_action, resolve_action, validate_tuning
from subject_rigs import resolve_subject_rig

TOPOLOGIES = 'Shared/assets/rigs/neutral_topologies.yaml'
HERO_RIG_CATALOG = 'Shared/assets/rigs/hero_body_types.yaml'
HERO_RIG_MANIFEST = 'Shared/assets/rigs/library/library_manifest.json'
SOURCES = ['ImageGen/scripts/composition_scene.py', 'ImageGen/scripts/render_composition_scene.py',
           'ImageGen/scripts/humanoid_rig_geometry.py', TOPOLOGIES,
           'Shared/scripts/subject_rigs.py', 'Shared/scripts/hero_rig_library.py',
           'Shared/assets/rigs/subject_bindings.yaml', HERO_RIG_CATALOG, HERO_RIG_MANIFEST]
DESIGN = ('intent', 'focal_hierarchy', 'spatial_layers', 'environment', 'lighting', 'palette', 'style', 'narrative', 'negative_space', 'assumptions', 'unimplemented')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vector(value):
    if not isinstance(value, list) or len(value) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) for v in value):
        raise ValueError('Expected finite XYZ vector')
    return value


def compile_plan(root, plan):
    """Bind explicit Agent decisions to current assets and actual executable rigs."""
    if not isinstance(plan, dict) or plan.get('schema_version') != 1:
        raise ValueError('Expected composition plan schema_version: 1')
    if not isinstance(plan.get('request'), str) or not plan['request'].strip():
        raise ValueError('Original request required')
    design = plan.get('design', {})
    if any(not isinstance(design.get(k), str) or not design[k].strip() for k in DESIGN):
        raise ValueError('Agent must complete design fields: ' + ', '.join(DESIGN))
    camera = plan.get('camera', {})
    vector(camera.get('position')); vector(camera.get('target'))
    if sum((a-b)**2 for a,b in zip(camera['position'], camera['target'])) < .0001:
        raise ValueError('Camera position equals target')
    lens = camera.get('lens_mm', 50)
    if type(lens) not in (int, float) or not math.isfinite(lens) or not 10 <= lens <= 200:
        raise ValueError('Camera lens must be finite in [10,200]')
    items = plan.get('instances')
    if not isinstance(items, list) or not items:
        raise ValueError('Composition instances required')
    ids, compiled = set(), []
    for raw in items:
        if not isinstance(raw, dict):
            raise ValueError('Each instance must be a mapping')
        item = copy.deepcopy(raw)
        iid = item.get('instance_id')
        if not isinstance(iid, str) or not iid or iid in ids:
            raise ValueError('Unique instance IDs required')
        ids.add(iid)
        if any(a != b and a.startswith(b+'_') for a in ids for b in ids):
            raise ValueError('Instance object prefixes overlap')
        profile = resolve_subject(root, item['subject_id'], item.get('reference_set'))
        # Use one approved, versioned identity image by default, not every variant.
        refs = sorted(profile.get('references', []), key=lambda r: r['priority'])
        if not refs:
            raise ValueError('Approved identity references required')
        item.setdefault('reference_paths', [refs[0]['path']])
        item['binding'] = resolve_subject_rig(root, item['subject_id'])
        if item['binding']['status'] != 'candidate':
            raise ValueError('Unsupported subject rig: ' + item['subject_id'])
        vector(item.get('translation'))
        for key, lo, hi in [('scale', .05, 10), ('yaw_degrees', -360, 360)]:
            value = item.get(key, 1 if key == 'scale' else 0)
            if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
                raise ValueError('Invalid bounded ' + key)
            item[key] = value
        if not isinstance(item.get('position'), str) or not item['position'].strip():
            raise ValueError('Position/narrative relation description required')
        if item['binding']['rig_type'] == 'humanoid_ai_library_v1':
            item['action'] = export_action(root, item.get('action_id', 'standing_neutral'), profile, tuning=item.get('tuning'))
            item['executed'] = item['action']['action_id']
        elif item['binding']['rig_type'] in {'quadruped_wingless_v1', 'quadruped_winged_v1'}:
            if item.get('action_id', 'neutral') != 'neutral' or item.get('tuning'):
                raise ValueError('Creature action/joint tuning unavailable; neutral blockout and whole-instance transforms only')
            item['executed'] = 'neutral_topology_only'
        else:
            raise ValueError('No renderer for rig type')
        compiled.append(item)
    return {'schema_version': 1, 'plan': copy.deepcopy(plan), 'instances': compiled,
            'source_hashes': {p: sha(inside(root, p)) for p in SOURCES}}


def validate_composition(root, composition, snapshot):
    """Recheck all source/asset bindings without invoking Node or Blender."""
    if composition.get('source_hashes') != {p: sha(inside(root, p)) for p in SOURCES}:
        raise ValueError('Composition implementation/topology changed; prepare again')
    if snapshot.get('composition') != composition:
        raise ValueError('Composition differs from rendered snapshot')
    for item in composition['instances']:
        if item['binding'] != resolve_subject_rig(root, item['subject_id']):
            raise ValueError('Subject rig/profile changed; prepare again')
        if 'action' in item:
            current = resolve_action(root, item['action']['action_id'], resolve_subject(root, item['subject_id'], item.get('reference_set')))
            if item['action']['binding'] != current:
                raise ValueError('Action source changed; prepare again')
            validate_tuning(current, item['action'].get('tuning'))


def prepare_composition(root, plan, *, blender=None):
    from reference_inputs import build_scene_bundle
    composition = compile_plan(root, plan)
    key = hashlib.sha256(json.dumps(composition, sort_keys=True).encode()).hexdigest()
    cache = root / 'ImageGen/outputs/composition_cache' / key
    rendered = False
    if not (cache / 'receipt.json').exists():
        if not blender or not Path(blender).is_file():
            raise ValueError('First blockout render requires installed --blender; do not silently skip structure')
        work = cache.parent / (key + '.pending-' + uuid.uuid4().hex)
        work.mkdir(parents=True)
        config = {'root': str(root), 'output': str(work), 'composition': composition,
                  'topologies': yaml.safe_load(inside(root, TOPOLOGIES).read_text(encoding='utf-8'))}
        config_path = work / 'config.json'
        config_path.write_text(json.dumps(config, ensure_ascii=False), encoding='utf-8')
        run = subprocess.run([str(blender), '--background', '--factory-startup', '--python',
                              str(root / 'ImageGen/scripts/render_composition_scene.py'), '--', str(config_path)],
                             capture_output=True, timeout=180, check=False)
        (work / 'render.log').write_bytes(run.stdout + run.stderr)
        if run.returncode or not (work / 'snapshot.json').is_file():
            raise ValueError('Blockout render failed; evidence preserved at ' + str(work))
        receipt = {'cache_key': key, 'files': {p: sha(work / p) for p in ['scene.png', 'snapshot.json', 'neutral_scene.blend']},
                   'generation_invoked': False, 'approved': False}
        (work / 'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
        work.rename(cache); rendered = True
    receipt = json.loads((cache / 'receipt.json').read_text(encoding='utf-8'))
    if receipt.get('cache_key') != key or set(receipt.get('files', {})) != {'scene.png','snapshot.json','neutral_scene.blend'} or any(sha(cache / p) != h for p,h in receipt['files'].items()):
        raise ValueError('Cached blockout changed')
    snapshot = json.loads((cache / 'snapshot.json').read_text(encoding='utf-8'))
    validate_composition(root, composition, snapshot)
    def ref(name):
        return {'path': (cache / name).relative_to(root).as_posix(), 'sha256': receipt['files'][name]}
    design = json.dumps(plan['design'], ensure_ascii=False)
    task = {'schema_version': 1, 'request': plan['request'] + '\nAgent补全的本次构思（服从用户明确要求）：' + design,
            'style_id': plan.get('style_id'),
            'subject_instances': [{k:v for k,v in item.items() if k in {'instance_id','subject_id','reference_set','reference_paths','position'}} for item in composition['instances']],
            'scene_reference': {**ref('scene.png'), 'approved': False, 'snapshot': ref('snapshot.json'),
                                'provenance': {'license_status': 'project_created', 'source_path': 'ImageGen/scripts/render_composition_scene.py',
                                               'source': 'AI Library pinned MIT humanoid FK + project-authored neutral creature topology; no third-party creature mesh'}},
            'action_bindings': {i['instance_id']: i['action'] for i in composition['instances'] if 'action' in i},
            'composition': composition}
    build_scene_bundle(root, task, allow_candidates=True)
    template = {'path': (cache / 'neutral_scene.blend').relative_to(root).as_posix(),
                'sha256': receipt['files']['neutral_scene.blend'],
                'object_prefixes': {i['instance_id']: i['instance_id']+'_' for i in composition['instances']},
                'rigs': {i['instance_id']: {'rig_type': i['binding']['rig_type'],
                         'root_transform': next(r['matrix_world'] for r in snapshot['instances'] if r['instance_id']==i['instance_id'])}
                         for i in composition['instances'] if 'action' in i}}
    # Subsequent position/camera/human-action changes use existing prepare-daily,
    # which opens this pinned .blend rather than rebuilding geometry.
    preset_task = copy.deepcopy(task)
    preset_task.pop('composition')
    preset = {'schema_version': 1, 'id': 'composition_'+key[:12], 'status': 'candidate',
              'scene_task': preset_task, 'template': template}
    (cache / 'daily_preset.yaml').write_text(yaml.safe_dump(preset,allow_unicode=True,sort_keys=False),encoding='utf-8')
    return task, {**receipt, 'rendered': rendered, 'directory': cache.relative_to(root).as_posix()}
