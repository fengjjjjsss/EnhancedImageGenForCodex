"""Render a skeleton-only preview for every registered Hero."""
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont, ImageOps

from asset_lib import inside, registry, resolve_subject
import hero_rig_library


ROOT = Path(__file__).resolve().parents[2]
WORK = 'Shared/outputs/drafts/hero_rig_library'
INSTANCE_ROOT = WORK + '/smoke_instances'
RENDER_ROOT = WORK + '/preview/hero_skeletons'
RENDER_SCRIPT = 'Shared/scripts/render_hero_rig_preview.py'
POSTPROCESS = 'Shared/scripts/postprocess.py'
HUMAN_SHEETS = [
    ['zhuang_fangyi', 'makoto_yuki', 'arcane', 'female_endministrator'],
    ['rossy', 'dusk', 'mizuki', 'yu'],
    ['lappland_the_decadenza', 'exusiai_the_new_covenant', 'talulah', 'w'],
]
MONSTER_SHEET = ['velkhana', 'primordial_malzeno', 'ruiner_nergigante', 'fatalis', 'mizutsune_wilds']


def font(size, bold=False):
    for candidate in (
        Path('C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc'),
        Path('C:/Windows/Fonts/simhei.ttf'),
    ):
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def fit(path, size, fill='#0b111b'):
    image = Image.open(path).convert('RGBA')
    contained = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
    plate = Image.new('RGBA', size, fill)
    plate.alpha_composite(
        contained,
        ((size[0] - contained.width) // 2, (size[1] - contained.height) // 2),
    )
    return plate.convert('RGB')


def save_under_limit(image, path, max_bytes=350_000):
    path.parent.mkdir(parents=True, exist_ok=True)
    for quality in (92, 88, 84, 80, 76, 72, 68, 64, 60):
        image.save(path, format='JPEG', quality=quality, optimize=True)
        if path.stat().st_size <= max_bytes:
            return
    raise ValueError(str(path) + ': preview exceeds review budget')


def render_all(blender):
    manifest = json.loads(
        (ROOT / hero_rig_library.MANIFEST).read_text(encoding='utf-8')
    )
    items = []
    hero_assets = registry(ROOT, 'character')[1]['assets']
    for hero_asset in hero_assets:
        subject_id = hero_asset['id']
        detailed = hero_rig_library.resolve_subject(ROOT, subject_id)
        body_id = detailed['body_type_id']
        blend = ROOT / INSTANCE_ROOT / (subject_id + '.blend')
        output = ROOT / RENDER_ROOT / 'renders' / (subject_id + '.png')
        hero_rig_library.instantiate_subject(
            ROOT,
            subject_id,
            blend,
            blender=blender,
            force=True,
        )
        if not blend.is_file():
            raise ValueError(subject_id + ': skeleton instance missing')
        items.append({
            'id': subject_id,
            'blend': str(blend),
            'output': str(output),
            'body_type_id': body_id,
            'bone_count': manifest['body_types'][body_id]['bone_count'],
            'detail_level': manifest['body_types'][body_id].get('detail_level'),
            'species_id': manifest['body_types'][body_id].get('species_id'),
            'optional_features': detailed.get('optional_features', []),
            'disabled_limbs': detailed.get('disabled_limbs', []),
            'show_head_sphere': body_id.startswith('humanoid_'),
        })
    config_path = ROOT / RENDER_ROOT / 'render_config.json'
    result_path = ROOT / RENDER_ROOT / 'render_result.json'
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps({
        'items': items,
        'result': str(result_path),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    run = subprocess.run([
        str(blender), '--background', '--factory-startup', '--python',
        str(ROOT / RENDER_SCRIPT), '--', str(config_path),
    ], cwd=ROOT, capture_output=True, timeout=300, check=False)
    log_path = ROOT / RENDER_ROOT / 'render.log'
    log_path.write_bytes(run.stdout + run.stderr)
    if run.returncode or not result_path.is_file():
        raise ValueError('Hero skeleton render failed; see ' + str(log_path))
    return items


def make_hero_sheet(subject, render_path):
    profile = resolve_subject(ROOT, subject['id'])
    refs = sorted(profile.get('references', []), key=lambda item: item.get('priority', 999))
    if not refs:
        raise ValueError(subject['subject_id'] + ': no reference image')
    reference = ROOT / refs[0]['path']
    canvas = Image.new('RGB', (1800, 940), '#070c13')
    draw = ImageDraw.Draw(canvas)
    draw.text((46, 24), profile['name'], fill='#f4f8ff', font=font(40, bold=True))
    draw.text(
        (48, 78),
        (
            f"{subject['body_type_id']}  ·  {subject['bone_count']} bones  ·  "
            f"{subject['detail_level']} skeleton-only candidate / Needs Review"
        ),
        fill='#84a5c5',
        font=font(20),
    )
    left = (42, 126, 858, 858)
    right = (900, 126, 1758, 858)
    draw.rounded_rectangle(left, radius=22, outline='#26384d', width=2)
    draw.rounded_rectangle(right, radius=22, outline='#26384d', width=2)
    draw.text((64, 140), '注册身份参考', fill='#dcecff', font=font(22, bold=True))
    draw.text((922, 140), '精细骨架 / 可选肢链', fill='#dcecff', font=font(22, bold=True))
    canvas.paste(fit(reference, (780, 675)), (60, 185))
    canvas.paste(fit(render_path, (820, 675), '#090d14'), (919, 185))
    optional = ', '.join(subject.get('optional_features', [])) or 'none'
    disabled = ', '.join(subject.get('disabled_limbs', [])) or 'none'
    draw.rounded_rectangle((42, 874, 1758, 922), radius=14, fill='#101927')
    draw.text(
        (62, 884),
        f'optional: {optional}  ·  disabled: {disabled}  ·  无外部成品网格，仅显示骨骼结构',
        fill='#6dd8ff',
        font=font(19),
    )
    output = ROOT / RENDER_ROOT / 'heroes' / (subject['id'] + '.jpg')
    save_under_limit(canvas, output)
    return output


def make_contact(subject_ids, sheet_records, output):
    tile_width, tile_height = 900, 535
    columns = 2
    rows = (len(subject_ids) + columns - 1) // columns
    canvas = Image.new('RGB', (columns * tile_width, rows * tile_height), '#080d15')
    draw = ImageDraw.Draw(canvas)
    for index, subject_id in enumerate(subject_ids):
        row, column = divmod(index, columns)
        x, y = column * tile_width, row * tile_height
        image = Image.open(sheet_records[subject_id]).convert('RGB')
        image.thumbnail((870, 500), Image.Resampling.LANCZOS)
        canvas.paste(image, (x + (tile_width - image.width) // 2, y + 10))
        draw.rounded_rectangle(
            (x + 10, y + 6, x + tile_width - 10, y + tile_height - 8),
            radius=18,
            outline='#26384d',
            width=2,
        )
    save_under_limit(canvas, output)


def main():
    blender = hero_rig_library.find_blender()
    if not blender:
        raise SystemExit('Blender executable not found')
    errors = hero_rig_library.validate_catalog(ROOT, require_templates=True)
    if errors:
        raise SystemExit('; '.join(errors))
    items = render_all(blender)
    by_id = {item['id']: item for item in items}
    sheet_records = {
        subject_id: make_hero_sheet(
            by_id[subject_id],
            ROOT / RENDER_ROOT / 'renders' / (subject_id + '.png'),
        )
        for subject_id in by_id
    }
    output_root = ROOT / RENDER_ROOT
    sheets = []
    for index, subjects in enumerate(HUMAN_SHEETS, 1):
        output = output_root / f'heroes_human_skeleton_fine_{index:02d}.jpg'
        make_contact(subjects, sheet_records, output)
        sheets.append(output)
    monsters = output_root / 'heroes_dragon_skeletons_fine.jpg'
    make_contact(MONSTER_SHEET, sheet_records, monsters)
    sheets.append(monsters)
    detail_run = subprocess.run([
        sys.executable,
        str(ROOT / 'Shared/scripts/make_hero_rig_detail_gallery.py'),
    ], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=False)
    detail_log = output_root / 'detail_gallery.log'
    detail_log.write_text(
        (detail_run.stdout or '') + (detail_run.stderr or ''),
        encoding='utf-8',
    )
    if detail_run.returncode:
        raise ValueError('Hero detail gallery failed; see ' + str(detail_log))
    detail_sheet = output_root / 'hero_joint_detail_fine_v3.jpg'
    detail_manifest = output_root / 'hero_joint_detail_manifest.json'
    if not detail_sheet.is_file() or not detail_manifest.is_file():
        raise ValueError('Hero detail gallery outputs are missing')
    manifest = {
        'schema_version': 1,
        'status': 'candidate_unapproved',
        'hero_count': len(items),
        'mode': 'skeleton_only',
        'warning': 'Skeleton previews contain no external finished character mesh.',
        'heroes': {
            item['id']: {
                'body_type_id': item['body_type_id'],
                'bone_count': item['bone_count'],
                'detail_level': item['detail_level'],
                'species_id': item['species_id'],
                'optional_features': item['optional_features'],
                'disabled_limbs': item['disabled_limbs'],
                'individual_preview': sheet_records[item['id']].relative_to(ROOT).as_posix(),
                'skeleton_render': (
                    ROOT
                    / RENDER_ROOT
                    / 'renders'
                    / (item['id'] + '.png')
                ).relative_to(ROOT).as_posix(),
            }
            for item in items
        },
        'sheets': [path.relative_to(ROOT).as_posix() for path in sheets],
        'detail_sheet': detail_sheet.relative_to(ROOT).as_posix(),
        'detail_manifest': detail_manifest.relative_to(ROOT).as_posix(),
    }
    manifest_path = output_root / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'hero_count': len(items),
        'mode': 'skeleton_only',
        'sheets': manifest['sheets'],
        'detail_sheet': manifest['detail_sheet'],
        'manifest': manifest_path.relative_to(ROOT).as_posix(),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
