"""Build a labeled reference contact sheet and purpose manifest; never overwrite inputs."""
import argparse
import json
import math
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
from asset_lib import ROOT, inside, image_valid, resolve_asset

def prepare(root, assets, images, output, columns=3, cell_size=512):
    if columns < 1 or cell_size < 32:
        raise ValueError("columns must be positive and cell-size must be >= 32")
    entries = []
    for selector in assets:
        profile = resolve_asset(root, selector)
        for ref in sorted(profile["references"], key=lambda r: r["priority"]):
            entries.append({**ref, "asset": selector})
    for index, path in enumerate(images):
        entries.append({"path": str(path), "purpose": "user-supplied temporary reference; confirm role before generation", "asset": None})
    if not entries:
        raise ValueError("No references selected; registered assets may have no approved images yet")
    output = output.resolve()
    manifest = output.with_suffix(output.suffix + ".json")
    if output.exists() or manifest.exists():
        raise ValueError("Output or manifest already exists; choose a new filename")
    if output.suffix.lower() not in [".png", ".jpg", ".jpeg", ".webp"]:
        raise ValueError("Output must be PNG, JPEG or WebP")
    paths = []
    for entry in entries:
        path = inside(root, entry["path"]) if entry["asset"] else Path(entry["path"]).resolve()
        image_valid(path)
        if path in [output, manifest]:
            raise ValueError("Output cannot overwrite a reference")
        paths.append(path)
    rows = math.ceil(len(entries) / columns)
    sheet = Image.new("RGB", (columns * cell_size, rows * (cell_size + 40)), "white")
    draw = ImageDraw.Draw(sheet)
    for index, (entry, path) in enumerate(zip(entries, paths)):
        x, y = (index % columns) * cell_size, (index // columns) * (cell_size + 40)
        with Image.open(path) as source:
            thumb = ImageOps.contain(ImageOps.exif_transpose(source).convert("RGBA"), (cell_size, cell_size))
            sheet.paste(thumb, (x + (cell_size - thumb.width) // 2, y + (cell_size - thumb.height) // 2), thumb)
        draw.text((x + 4, y + cell_size + 4), f"Image {index + 1}: {entry['asset'] or 'temporary'}", fill="black")
        entry["image_number"] = index + 1
        entry["resolved_path"] = str(path)
        entry["region"] = [x, y, x + cell_size, y + cell_size]
    output.parent.mkdir(parents=True, exist_ok=True)
    written = []
    try:
        with output.open("xb") as stream:
            written.append(output)
            sheet.save(stream, format={".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[output.suffix.lower()])
        with manifest.open("x", encoding="utf-8") as stream:
            written.append(manifest)
            json.dump({"schema_version": 1, "sheet": str(output), "references": entries}, stream, ensure_ascii=False, indent=2)
    except Exception:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    return output, manifest

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", action="append", default=[], help="kind:id; repeat to combine assets")
    parser.add_argument("--images", type=Path, nargs="+", default=[], help="Explicit temporary references")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--columns", type=int, default=3)
    parser.add_argument("--cell-size", type=int, default=512)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        for path in prepare(args.root.resolve(), args.asset, args.images, args.output, args.columns, args.cell_size):
            print(path)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")

if __name__ == "__main__":
    main()
