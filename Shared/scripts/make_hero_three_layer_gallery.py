"""Build per-Hero reference/current-layer comparison previews."""
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont, ImageOps

from asset_lib import inside, registry, resolve_subject
from hero_rig_library import find_blender
import three_layer_rigs


ROOT = Path(__file__).resolve().parents[2]
PREVIEW_ROOT = 'Shared/outputs/drafts/three_layer_rigs/preview'
RENDER_ROOT = PREVIEW_ROOT + '/renders'
HERO_ROOT = PREVIEW_ROOT + '/heroes'
POSTPROCESS = 'Shared/scripts/postprocess.py'
HUMAN_SHEETS = [
    ['zhuang_fangyi', 'arcane', 'female_endministrator', 'rossy'],
    ['makoto_yuki', 'mizuki', 'yu', 'dusk'],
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


def fit_image(path, size, background):
    image = Image.open(path).convert('RGBA')
    contained = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
    plate = Image.new('RGBA', contained.size, background)
    plate.alpha_composite(contained)
    return plate.convert('RGB')


def header_label(draw, x, y, width, title, subtitle):
    draw.rounded_rectangle(
        (x, y, x + width, y + 76),
        radius=14,
        fill='#101927',
        outline='#26384d',
        width=2,
    )
    draw.text((x + 20, y + 8), title, fill='#eaf5ff', font=font(26, bold=True))
    draw.text((x + 20, y + 42), subtitle, fill='#86a6c4', font=font(17))


def save_under_limit(image, path, max_bytes=350_000):
    for quality in (92, 88, 84, 80, 76, 72, 68, 64):
        image.save(path, format='JPEG', quality=quality, optimize=True)
        if path.stat().st_size <= max_bytes:
            return
    raise ValueError(str(path) + ': preview exceeds size limit')


def make_hero_preview(subject_id):
    root = ROOT
    hero = resolve_subject(root, subject_id)
    layers = three_layer_rigs.resolve_subject(root, subject_id)
    refs = sorted(hero.get('references', []), key=lambda item: item.get('priority', 999))
    if not refs:
        raise ValueError(subject_id + ': no identity reference')
    reference = inside(root, refs[0]['path'])
    model_render = inside(root, RENDER_ROOT + '/' + layers['body_type_id'] + '.png')
    output = inside(root, HERO_ROOT + '/' + subject_id + '.jpg')
    if output.exists():
        output.unlink()
    canvas = Image.new('RGB', (1800, 1120), '#070c13')
    draw = ImageDraw.Draw(canvas)
    draw.text((55, 24), hero['name'], fill='#f4f8ff', font=font(42, bold=True))
    draw.text(
        (55, 78),
        f"{subject_id}  ·  {layers['body_type_id']}  ·  candidate / Needs Review",
        fill='#84a5c5',
        font=font(20),
    )
    left_box = (55, 125, 875, 1025)
    right_box = (925, 125, 1745, 1025)
    draw.rounded_rectangle(left_box, radius=24, outline='#26384d', width=2)
    draw.rounded_rectangle(right_box, radius=24, outline='#26384d', width=2)
    header_label(
        draw, left_box[0] + 20, left_box[1] + 18, left_box[2] - left_box[0] - 40,
        '注册身份参考', refs[0]['path'],
    )
    header_label(
        draw, right_box[0] + 20, right_box[1] + 18, right_box[2] - right_box[0] - 40,
        '当前 L1_RIG + L2_BODY', layers['body_type_id'],
    )
    ref_image = fit_image(reference, (740, 780), (12, 18, 28, 255))
    canvas.paste(
        ref_image,
        (left_box[0] + 60 + (740 - ref_image.width) // 2, left_box[1] + 115 + (780 - ref_image.height) // 2),
    )
    model_image = Image.open(model_render).convert('RGB')
    model_image.thumbnail((740, 780), Image.Resampling.LANCZOS)
    canvas.paste(
        model_image,
        (right_box[0] + 60 + (740 - model_image.width) // 2, right_box[1] + 115 + (780 - model_image.height) // 2),
    )
    draw.rounded_rectangle((55, 1042, 1745, 1095), radius=14, fill='#101927')
    features = ', '.join(layers.get('optional_features', [])) or 'none'
    disabled = ', '.join(layers.get('disabled_limbs', [])) or 'none'
    draw.text(
        (75, 1053),
        f"L1 {len(layers['layers']['L1_RIG']) if layers.get('layers') else '?'} entries  ·  "
        f"L2 shared body  ·  L3 slots pending: {features}  ·  disabled limbs: {disabled}",
        fill='#6dd8ff',
        font=font(19),
    )
    draw.text(
        (75, 1080),
        '当前不是成品角色模型：L3_IDENTITY 服装、头发、耳角、尾巴与武器网格仍待制作。',
        fill='#ffcb73',
        font=font(18),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    save_under_limit(canvas, output)
    return {
        'subject_id': subject_id,
        'name': hero['name'],
        'preview': output.relative_to(root).as_posix(),
        'identity_reference': refs[0]['path'],
        'body_type_id': layers['body_type_id'],
        'optional_features': layers.get('optional_features', []),
        'disabled_limbs': layers.get('disabled_limbs', []),
        'status': 'candidate / Needs Review',
        'identity_status': layers['identity_layer_status'],
    }


def make_sheet(subject_ids, output, columns):
    tile_width, tile_height = 920, 570
    rows = (len(subject_ids) + columns - 1) // columns
    canvas = Image.new('RGB', (columns * tile_width, rows * tile_height), '#080d15')
    draw = ImageDraw.Draw(canvas)
    for index, subject_id in enumerate(subject_ids):
        row, column = divmod(index, columns)
        x, y = column * tile_width, row * tile_height
        preview = Image.open(inside(ROOT, HERO_ROOT + '/' + subject_id + '.jpg')).convert('RGB')
        preview.thumbnail((880, 530), Image.Resampling.LANCZOS)
        canvas.paste(preview, (x + (tile_width - preview.width) // 2, y + 12))
        draw.rounded_rectangle(
            (x + 10, y + 8, x + tile_width - 10, y + tile_height - 10),
            radius=18,
            outline='#26384d',
            width=2,
        )
    raw = output.with_suffix('.raw.png')
    canvas.save(raw)
    if output.exists():
        output.unlink()
    run = subprocess.run([
        sys.executable,
        str(inside(ROOT, POSTPROCESS)),
        'review',
        str(raw),
        '--output', str(output),
        '--columns', '1',
        '--cell-size', '2000',
        '--max-bytes', '350000',
    ], capture_output=True, text=True, encoding='utf-8', check=False)
    if run.returncode or not output.is_file():
        raise ValueError('Sheet compression failed: ' + run.stderr.strip())
    return output


def main():
    errors = three_layer_rigs.validate_library(ROOT, require_built=True)
    if errors:
        raise SystemExit('; '.join(errors))
    registry_subjects = [
        item['id'] for item in registry(ROOT, 'character')[1]['assets']
    ]
    records = [make_hero_preview(subject_id) for subject_id in registry_subjects]
    preview_root = inside(ROOT, PREVIEW_ROOT)
    human_sheets = []
    for index, group in enumerate(HUMAN_SHEETS, 1):
        output = preview_root / f'heroes_human_0{index}.jpg'
        make_sheet(group, output, columns=2)
        human_sheets.append(output.relative_to(ROOT).as_posix())
    monster_output = preview_root / 'heroes_monsters.jpg'
    make_sheet(MONSTER_SHEET, monster_output, columns=2)
    manifest = {
        'schema_version': 1,
        'status': 'candidate_unapproved',
        'hero_count': len(records),
        'individual_previews': records,
        'human_sheets': human_sheets,
        'monster_sheet': monster_output.relative_to(ROOT).as_posix(),
        'warning': 'The L2 body bases are shared by body type; Hero-specific L3 cosmetic meshes are pending.',
    }
    manifest_path = preview_root / 'gallery_manifest.json'
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'hero_count': len(records),
        'human_sheets': human_sheets,
        'monster_sheet': manifest['monster_sheet'],
        'manifest': manifest_path.relative_to(ROOT).as_posix(),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
