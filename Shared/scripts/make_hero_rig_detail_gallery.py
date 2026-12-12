"""Render fine_v3 joint, spine, head and wing close-up review sheets."""
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw

import hero_rig_library
from make_all_hero_skeleton_gallery import font, save_under_limit


ROOT = Path(__file__).resolve().parents[2]
WORK = 'Shared/outputs/drafts/hero_rig_library'
RENDER_ROOT = WORK + '/preview/hero_skeletons'
DETAIL_ROOT = RENDER_ROOT + '/details'
RENDER_SCRIPT = 'Shared/scripts/render_hero_rig_preview.py'
MAKOTO_INSTANCE = WORK + '/smoke_instances/makoto_yuki.blend'
FATALIS_FOLD_INSTANCE = WORK + '/smoke_instances/fatalis_wing_fold.blend'
WING_FOLD_POSE = 'Shared/assets/rigs/examples/dragon_wing_fold_pose.json'


DETAILS = [
    {
        'id': 'human_hand',
        'label': '人体 / 五指与掌骨 15 段链',
        'source': 'makoto',
        'bone_prefixes': [
            'forearm.L', 'hand.L', 'joint.wrist.L', 'palm.L', 'finger.',
        ],
        'camera_direction': [0.00, -1.50, 0.12],
        'minimum_ortho_scale': 0.16,
    },
    {
        'id': 'human_foot',
        'label': '人体 / 髋膝踝、足弓与五趾',
        'source': 'makoto',
        'bone_prefixes': [
            'joint.ankle.L', 'foot.L', 'toe.',
        ],
        'camera_direction': [0.00, -1.50, 0.28],
        'minimum_ortho_scale': 0.18,
    },
    {
        'id': 'human_pelvis_spine',
        'label': '人体 / 骨盆与 XYZ 三维脊柱',
        'source': 'makoto',
        'bone_prefixes': [
            'root', 'pelvis', 'spine.', 'chest', 'clavicle.',
            'joint.hip.',
        ],
        'camera_direction': [1.05, -1.30, 0.36],
        'minimum_ortho_scale': 0.62,
    },
    {
        'id': 'human_face',
        'label': '人体 / 圆球头与眼睑嘴鼻控制',
        'source': 'makoto',
        'bone_prefixes': [
            'neck.', 'head', 'jaw', 'eye.', 'brow.', 'eyelid.',
            'cheek.', 'mouth.', 'nose', 'tongue',
        ],
        'include_control_collections': ['CONTROL_FACE'],
        'show_head_sphere': True,
        'camera_direction': [0.00, -1.50, 0.10],
        'minimum_ortho_scale': 0.30,
    },
    {
        'id': 'velkhana_malzeno_wing',
        'label': '冰呪龙／原初爵银龙 / 4 指×5 节长翼链',
        'body_type': 'dragon_velkhana_malzeno_v1',
        'bone_prefixes': ['chest', 'scapula.', 'wing_', 'joint.wing_'],
        'camera_direction': [0.45, -1.25, 0.82],
        'minimum_ortho_scale': 2.7,
    },
    {
        'id': 'fatalis_wing',
        'label': '黑龙 / 加长前后肢对比与长翼指',
        'body_type': 'dragon_fatalis_v1',
        'bone_prefixes': [
            'pelvis', 'chest', 'scapula.', 'wing_', 'joint.wing_',
            'upper.fore', 'lower.fore', 'paw.fore',
            'upper.hind', 'lower.hind', 'paw.hind',
        ],
        'camera_direction': [1.20, -0.90, 0.52],
        'minimum_ortho_scale': 3.0,
    },
    {
        'id': 'fatalis_head',
        'label': '黑龙 / 宽吻多角头、短前肢',
        'body_type': 'dragon_fatalis_v1',
        'bone_prefixes': [
            'neck.', 'head', 'snout', 'jaw', 'eye.', 'eyelid.', 'brow.',
            'cheek.', 'lip.', 'tongue', 'crest.', 'horn.',
            'upper.fore', 'lower.fore', 'paw.fore',
        ],
        'camera_direction': [0.90, -1.40, 0.34],
        'minimum_ortho_scale': 1.35,
    },
    {
        'id': 'nergigante_head_limbs',
        'label': '歼世灭尽龙 / 多角重头与四足强化',
        'body_type': 'dragon_nergigante_v1',
        'bone_prefixes': [
            'neck.', 'head', 'snout', 'jaw', 'eye.', 'eyelid.', 'brow.',
            'cheek.', 'lip.', 'tongue', 'crest.', 'horn.', 'dorsal.',
            'upper.fore', 'lower.fore', 'paw.fore',
            'upper.hind', 'lower.hind', 'paw.hind',
        ],
        'camera_direction': [1.15, -1.25, 0.42],
        'minimum_ortho_scale': 1.65,
    },
    {
        'id': 'nergigante_wing',
        'label': '歼世灭尽龙 / 厚翼根与独立翼指开合',
        'body_type': 'dragon_nergigante_v1',
        'bone_prefixes': ['chest', 'scapula.', 'wing_', 'joint.wing_'],
        'camera_direction': [0.45, -1.25, 0.82],
        'minimum_ortho_scale': 2.5,
    },
    {
        'id': 'mizutsune_trunk',
        'label': '泡狐龙 / 10 段主干、8 段颈、26 段尾',
        'body_type': 'dragon_mizutsune_v1',
        'bone_prefixes': [
            'pelvis', 'spine.', 'chest', 'neck.', 'head', 'snout',
            'jaw', 'eye.', 'brow.', 'crest.', 'head_fin.',
        ],
        'camera_direction': [1.10, -1.25, 0.42],
        'minimum_ortho_scale': 2.35,
    },
]


def resolve_source(blender, item):
    if item.get('source') == 'makoto':
        output = ROOT / MAKOTO_INSTANCE
        hero_rig_library.instantiate_subject(
            ROOT,
            'makoto_yuki',
            output,
            blender=blender,
            force=True,
        )
        return output
    catalog = hero_rig_library.load_catalog(ROOT)
    return ROOT / catalog['body_types'][item['body_type']]['template_path']


def render_details(blender):
    detail_root = ROOT / DETAIL_ROOT
    detail_root.mkdir(parents=True, exist_ok=True)
    fold_instance = ROOT / FATALIS_FOLD_INSTANCE
    hero_rig_library.instantiate_subject(
        ROOT,
        'fatalis',
        fold_instance,
        blender=blender,
        pose=json.loads((ROOT / WING_FOLD_POSE).read_text(encoding='utf-8')),
        force=True,
    )
    items = []
    for item in DETAILS:
        source = resolve_source(blender, item)
        if not source.is_file():
            raise ValueError(str(source) + ': detail source missing')
        items.append({
            **item,
            'blend': str(source),
            'output': str(detail_root / (item['id'] + '.png')),
            'resolution': 900,
        })
    wing_compare = [
        {
            'id': 'fatalis_wing_rest_compare',
            'label': '黑龙 / 翼链展开起点',
            'blend': str(
                ROOT
                / hero_rig_library.load_catalog(ROOT)['body_types']['dragon_fatalis_v1']['template_path']
            ),
            'bone_prefixes': ['chest', 'scapula.', 'wing_', 'joint.wing_'],
            'camera_direction': [0.0, -1.50, 0.18],
            'minimum_ortho_scale': 3.0,
        },
        {
            'id': 'fatalis_wing_fold_compare',
            'label': '黑龙 / 示例翼链半收与折叠',
            'blend': str(fold_instance),
            'bone_prefixes': ['chest', 'scapula.', 'wing_', 'joint.wing_'],
            'camera_direction': [0.0, -1.50, 0.18],
            'minimum_ortho_scale': 3.0,
        },
    ]
    for item in wing_compare:
        items.append({
            **item,
            'output': str(detail_root / (item['id'] + '.png')),
            'resolution': 900,
        })
    config_path = ROOT / DETAIL_ROOT / 'render_config.json'
    result_path = ROOT / DETAIL_ROOT / 'render_result.json'
    config_path.write_text(json.dumps({
        'items': items,
        'result': str(result_path),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    run = subprocess.run([
        str(blender), '--background', '--factory-startup', '--python',
        str(ROOT / RENDER_SCRIPT), '--', str(config_path),
    ], cwd=ROOT, capture_output=True, timeout=300, check=False)
    log_path = ROOT / DETAIL_ROOT / 'render.log'
    log_path.write_bytes(run.stdout + run.stderr)
    if run.returncode or not result_path.is_file():
        raise ValueError('Hero detail render failed; see ' + str(log_path))
    return items


def make_sheet(items):
    tile_width, tile_height, image_size, label_height = 760, 500, 700, 58
    columns = 2
    rows = (len(items) + columns - 1) // columns
    canvas = Image.new(
        'RGB', (columns * tile_width, rows * tile_height), '#070c13',
    )
    draw = ImageDraw.Draw(canvas)
    title_font = font(21, bold=True)
    for index, item in enumerate(items):
        row, column = divmod(index, columns)
        x, y = column * tile_width, row * tile_height
        image = Image.open(item['output']).convert('RGB')
        image.thumbnail((image_size, image_size), Image.Resampling.LANCZOS)
        canvas.paste(
            image,
            (x + (tile_width - image.width) // 2, y + 4),
        )
        draw.rounded_rectangle(
            (x + 9, y + 5, x + tile_width - 9, y + tile_height - 9),
            radius=16,
            outline='#26384d',
            width=2,
        )
        draw.text(
            (x + 24, y + tile_height - label_height),
            item['label'],
            fill='#e8f3ff',
            font=title_font,
        )
    output = ROOT / RENDER_ROOT / 'hero_joint_detail_fine_v3.jpg'
    save_under_limit(canvas, output, max_bytes=350_000)
    return output


def main():
    blender = hero_rig_library.find_blender()
    if not blender:
        raise SystemExit('Blender executable not found')
    errors = hero_rig_library.validate_catalog(ROOT, require_templates=True)
    if errors:
        raise SystemExit('; '.join(errors))
    items = render_details(blender)
    sheet = make_sheet(items)
    manifest = {
        'schema_version': 1,
        'status': 'candidate_unapproved',
        'detail_level': 'fine_v3',
        'sheet': sheet.relative_to(ROOT).as_posix(),
        'items': items,
        'warning': (
            'Close-ups show rig controls and proportions only; they do not approve '
            'species anatomy, skinning, clothing or final image quality.'
        ),
    }
    manifest_path = ROOT / RENDER_ROOT / 'hero_joint_detail_manifest.json'
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    print(json.dumps({
        'sheet': manifest['sheet'],
        'bytes': sheet.stat().st_size,
        'detail_count': len(items),
        'manifest': manifest_path.relative_to(ROOT).as_posix(),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
