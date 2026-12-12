"""Create compact review sheets for the shared detailed Hero rig library."""
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

from asset_lib import inside, load_yaml, registry
import hero_rig_library


ROOT = Path(__file__).resolve().parents[2]
CATALOG = hero_rig_library.CATALOG
MANIFEST = hero_rig_library.MANIFEST
RENDER_SCRIPT = 'Shared/scripts/render_hero_rig_preview.py'
POSTPROCESS = 'Shared/scripts/postprocess.py'
PREVIEW_DIR = 'Shared/outputs/drafts/hero_rig_library/preview'
POSE_FILE = 'Shared/assets/rigs/examples/relaxed_three_quarter_pose.json'


def font(size, bold=False):
    candidates = [
        Path('C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc'),
        Path('C:/Windows/Fonts/simhei.ttf'),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def run_blender_renders(blender):
    catalog = load_yaml(inside(ROOT, CATALOG))
    manifest = json.loads(inside(ROOT, MANIFEST).read_text(encoding='utf-8'))
    render_dir = inside(ROOT, PREVIEW_DIR + '/renders')
    render_dir.mkdir(parents=True, exist_ok=True)
    items = []
    for body_id, body in catalog['body_types'].items():
        items.append({
            'id': body_id,
            'blend': str(inside(ROOT, body['template_path'])),
            'output': str(render_dir / (body_id + '.png')),
        })
    pose_output = inside(ROOT, PREVIEW_DIR + '/instances/makoto_yuki_pose.blend')
    hero_rig_library.instantiate_subject(
        ROOT,
        'makoto_yuki',
        pose_output,
        blender=blender,
        pose=json.loads(inside(ROOT, POSE_FILE).read_text(encoding='utf-8')),
        force=True,
    )
    rest_id = 'humanoid_young_slim_masculine_v1'
    items.extend([
        {
            'id': 'makoto_rest',
            'blend': str(inside(ROOT, catalog['body_types'][rest_id]['template_path'])),
            'output': str(render_dir / 'makoto_rest.png'),
        },
        {
            'id': 'makoto_pose',
            'blend': str(pose_output),
            'output': str(render_dir / 'makoto_pose.png'),
        },
    ])
    config_path = inside(ROOT, PREVIEW_DIR + '/preview_render_config.json')
    result_path = inside(ROOT, PREVIEW_DIR + '/preview_render_result.json')
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps({
        'items': items,
        'result': str(result_path),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    run = subprocess.run([
        str(blender), '--background', '--factory-startup', '--python',
        str(inside(ROOT, RENDER_SCRIPT)), '--', str(config_path),
    ], capture_output=True, timeout=300, check=False)
    log_path = inside(ROOT, PREVIEW_DIR + '/render.log')
    log_path.write_bytes(run.stdout + run.stderr)
    if run.returncode or not result_path.is_file():
        raise ValueError('Blender preview render failed; see ' + str(log_path))
    return catalog, manifest, render_dir


def make_sheet(catalog, manifest, render_dir, body_ids, labels, output, columns):
    tile_width, image_height, label_height = 760, 720, 132
    tile_height = image_height + label_height
    rows = (len(body_ids) + columns - 1) // columns
    canvas = Image.new('RGB', (columns * tile_width, rows * tile_height), '#090d14')
    draw = ImageDraw.Draw(canvas)
    title_font = font(31, bold=True)
    subtitle_font = font(20)
    count_font = font(18)
    for index, (body_id, label) in enumerate(zip(body_ids, labels)):
        row, column = divmod(index, columns)
        x = column * tile_width
        y = row * tile_height
        image_path = render_dir / (body_id + '.png')
        image = Image.open(image_path).convert('RGB')
        image.thumbnail((image_height, image_height), Image.Resampling.LANCZOS)
        canvas.paste(image, (x + (tile_width - image.width) // 2, y + 14))
        draw.rounded_rectangle(
            (x + 18, y + 10, x + tile_width - 18, y + tile_height - 14),
            radius=22,
            outline='#26384d',
            width=2,
        )
        draw.text((x + 34, y + image_height + 2), label, fill='#f2f7ff', font=title_font)
        draw.text((x + 34, y + image_height + 42), body_id, fill='#8eabc8', font=subtitle_font)
        count = manifest['body_types'][body_id]['bone_count']
        draw.text((x + 34, y + image_height + 78), f'{count} bones', fill='#62d7ff', font=count_font)
    raw_path = output.with_suffix('.raw.png')
    canvas.save(raw_path)
    return raw_path


def make_pose_sheet(render_dir, output):
    tile_width, image_height, label_height = 760, 720, 120
    canvas = Image.new('RGB', (tile_width * 2, image_height + label_height), '#090d14')
    draw = ImageDraw.Draw(canvas)
    title_font = font(29, bold=True)
    subtitle_font = font(19)
    items = [
        ('makoto_rest', '共享模板：中性站立', 'humanoid_young_slim_masculine_v1 · FK'),
        ('makoto_pose', '应用示例 Pose JSON 后', 'upper_arm.L = -24° · thigh.L = [-7°, 0°, 4°]'),
    ]
    for index, (render_id, title, subtitle) in enumerate(items):
        x = index * tile_width
        image = Image.open(render_dir / (render_id + '.png')).convert('RGB')
        image.thumbnail((image_height, image_height), Image.Resampling.LANCZOS)
        canvas.paste(image, (x + (tile_width - image.width) // 2, 8))
        draw.rounded_rectangle(
            (x + 18, 6, x + tile_width - 18, image_height + label_height - 10),
            radius=22,
            outline='#26384d',
            width=2,
        )
        draw.text((x + 34, image_height + 2), title, fill='#f2f7ff', font=title_font)
        draw.text((x + 34, image_height + 46), subtitle, fill='#8eabc8', font=subtitle_font)
    raw_path = output.with_suffix('.raw.png')
    canvas.save(raw_path)
    return raw_path


def compact_review(raw_path, output, cell_size):
    if output.exists():
        output.unlink()
    run = subprocess.run([
        sys.executable,
        str(inside(ROOT, POSTPROCESS)),
        'review',
        str(raw_path),
        '--output', str(output),
        '--columns', '1',
        '--cell-size', str(cell_size),
        '--max-bytes', '350000',
    ], capture_output=True, text=True, encoding='utf-8', check=False)
    if run.returncode or not output.is_file():
        raise ValueError('Preview compression failed: ' + run.stderr.strip())
    return output


def main():
    blender = hero_rig_library.find_blender()
    if not blender:
        raise SystemExit('Blender executable not found')
    errors = hero_rig_library.validate_catalog(ROOT, require_templates=True)
    if errors:
        raise SystemExit('; '.join(errors))
    catalog, manifest, render_dir = run_blender_renders(blender)
    body_ids = list(catalog['body_types'])
    labels = [catalog['body_types'][body_id]['label'] for body_id in body_ids]
    preview_dir = inside(ROOT, PREVIEW_DIR)
    preview_dir.mkdir(parents=True, exist_ok=True)
    library_output = preview_dir / 'hero_rig_library_sheet.jpg'
    pose_output = preview_dir / 'hero_rig_pose_compare.jpg'
    library_raw = make_sheet(
        catalog, manifest, render_dir, body_ids, labels,
        library_output, columns=3,
    )
    pose_raw = make_pose_sheet(render_dir, pose_output)
    compact_review(library_raw, library_output, cell_size=1800)
    compact_review(pose_raw, pose_output, cell_size=1500)
    print(json.dumps({
        'library_preview': str(library_output),
        'library_preview_bytes': library_output.stat().st_size,
        'pose_preview': str(pose_output),
        'pose_preview_bytes': pose_output.stat().st_size,
        'raw_sources': [str(library_raw), str(pose_raw)],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
