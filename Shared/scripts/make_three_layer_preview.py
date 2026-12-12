"""Render a compact overview of the six three-layer body bases."""
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

from asset_lib import inside, load_yaml
from hero_rig_library import find_blender
import three_layer_rigs


ROOT = Path(__file__).resolve().parents[2]
WORK = 'Shared/outputs/drafts/three_layer_rigs/preview'
RENDER_SCRIPT = 'Shared/scripts/render_mesh_preview.py'
POSTPROCESS = 'Shared/scripts/postprocess.py'


def font(size, bold=False):
    for candidate in (
        Path('C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc'),
        Path('C:/Windows/Fonts/simhei.ttf'),
    ):
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def render_bases(blender):
    catalog = load_yaml(inside(ROOT, three_layer_rigs.CATALOG))
    work = inside(ROOT, WORK)
    render_dir = work / 'renders'
    config_dir = work / 'configs'
    render_dir.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    items = []
    for body_id, body in catalog['human_body_types'].items():
        spec = json.loads(inside(ROOT, body['spec_path']).read_text(encoding='utf-8'))
        items.append({
            'id': body_id,
            'kind': 'human',
            'label': body['label'],
            'blend': str(inside(ROOT, body['output_path'])),
            'objects': [spec['body_object']],
            'rig_bones': spec['rig_bones'],
            'body_vertices': spec['body_vertices'],
            'identity_slots': len(spec['layers']['L3_IDENTITY']),
        })
    for body_id, body in catalog['dragon_body_types'].items():
        spec = json.loads(inside(ROOT, body['spec_path']).read_text(encoding='utf-8'))
        items.append({
            'id': body_id,
            'kind': 'dragon',
            'label': body['label'],
            'blend': str(inside(ROOT, body['output_path'])),
            'objects': spec['layers']['L2_BODY'],
            'rig_bones': spec['rig_bones'],
            'body_vertices': None,
            'identity_slots': len(spec['layers']['L3_IDENTITY']),
        })
    for item in items:
        item['render'] = str(render_dir / (item['id'] + '.png'))
        config = {
            'blend': item['blend'],
            'objects': item['objects'],
            'output': item['render'],
        }
        config_path = config_dir / (item['id'] + '.json')
        config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
        run = subprocess.run([
            str(blender), '--background', '--factory-startup', '--python',
            str(inside(ROOT, RENDER_SCRIPT)), '--', str(config_path),
        ], capture_output=True, timeout=180, check=False)
        log = config_dir / (item['id'] + '.log')
        log.write_bytes(run.stdout + run.stderr)
        if run.returncode or not Path(item['render']).is_file():
            raise ValueError(item['id'] + ': preview failed; see ' + str(log))
    return items


def compose(items, output):
    columns = 3
    tile_width, image_height, label_height = 760, 700, 140
    tile_height = image_height + label_height
    rows = (len(items) + columns - 1) // columns
    canvas = Image.new('RGB', (columns * tile_width, rows * tile_height), '#080d15')
    draw = ImageDraw.Draw(canvas)
    title_font = font(30, bold=True)
    id_font = font(18)
    stats_font = font(19)
    layer_font = font(18)
    for index, item in enumerate(items):
        row, column = divmod(index, columns)
        x, y = column * tile_width, row * tile_height
        image = Image.open(item['render']).convert('RGB')
        image.thumbnail((700, 660), Image.Resampling.LANCZOS)
        canvas.paste(image, (x + (tile_width - image.width) // 2, y + 8))
        draw.rounded_rectangle(
            (x + 16, y + 6, x + tile_width - 16, y + tile_height - 12),
            radius=22,
            outline='#26384d',
            width=2,
        )
        draw.text((x + 30, y + image_height + 0), item['label'], fill='#f3f7ff', font=title_font)
        draw.text((x + 30, y + image_height + 39), item['id'], fill='#8faecb', font=id_font)
        stats = f"L1 {item['rig_bones']} bones  ·  L3 {item['identity_slots']} slots"
        draw.text((x + 30, y + image_height + 70), stats, fill='#68d8ff', font=stats_font)
        draw.text(
            (x + 30, y + image_height + 101),
            'L2 BODY kept separate from L3 IDENTITY',
            fill='#86d39f',
            font=layer_font,
        )
    raw_path = output.with_suffix('.raw.png')
    canvas.save(raw_path)
    if output.exists():
        output.unlink()
    run = subprocess.run([
        sys.executable,
        str(inside(ROOT, POSTPROCESS)),
        'review',
        str(raw_path),
        '--output', str(output),
        '--columns', '1',
        '--cell-size', '1800',
        '--max-bytes', '350000',
    ], capture_output=True, text=True, encoding='utf-8', check=False)
    if run.returncode or not output.is_file():
        raise ValueError('Preview compression failed: ' + run.stderr.strip())
    return raw_path


def main():
    blender = find_blender()
    if not blender:
        raise SystemExit('Blender executable not found')
    errors = three_layer_rigs.validate_library(ROOT, require_built=True)
    if errors:
        raise SystemExit('; '.join(errors))
    items = render_bases(blender)
    output = inside(ROOT, WORK + '/three_layer_bases.jpg')
    raw = compose(items, output)
    print(json.dumps({
        'preview': str(output),
        'bytes': output.stat().st_size,
        'raw': str(raw),
        'body_type_count': len(items),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
