"""Deterministic image operations. Originals and existing outputs are never replaced."""
import argparse
from io import BytesIO
import hashlib
import json
import math
from pathlib import Path
import sys

from PIL import Image, ImageColor, ImageOps, ImageFilter, ImageDraw


def mirror_region(image, box, axis_top=None, axis_bottom=None, feather=2, mask_image=None):
    """Reflect a local region about a vertical/slanted axis; preserve pixels outside box."""
    left, top, right, bottom = box
    if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
        raise ValueError('选区必须是图像范围内的非空矩形')
    if feather < 0 or feather * 2 >= min(right - left, bottom - top):
        raise ValueError('羽化必须非负且小于选区短边的一半')
    if (axis_top is None) != (axis_bottom is None):
        raise ValueError('axis-top 和 axis-bottom 必须同时提供')
    # Pixel-center convention: a full-width vertical flip maps x to width-1-x.
    axis_top = (left + right - 1) / 2 if axis_top is None else axis_top
    axis_bottom = axis_top if axis_bottom is None else axis_bottom
    if not all(math.isfinite(value) and left <= value < right for value in (axis_top, axis_bottom)):
        raise ValueError('镜像轴端点必须位于选区内')
    dx, dy = axis_bottom - axis_top, bottom - top - 1
    if dy == 0:
        dx, dy = 0, 1
    length_squared = dx * dx + dy * dy
    a = (dx * dx - dy * dy) / length_squared
    b = 2 * dx * dy / length_squared
    d = -a
    # Pillow transforms use corner coordinates; +0.5 converts pixel-center axis.
    px, py = axis_top + 0.5, top + 0.5
    c, f = px - a * px - b * py, py - b * px - d * py
    if dx == 0:
        # Integer-coordinate exact mirror, without interpolation blur.
        mirrored = image.transform(image.size, Image.Transform.AFFINE,
                                   (-1, 0, 2 * px, 0, 1, 0), Image.Resampling.NEAREST)
    else:
        mirrored = image.transform(image.size, Image.Transform.AFFINE,
                                   (a, b, c, b, d, f), Image.Resampling.BICUBIC)
    width, height = right - left, bottom - top
    mask = Image.new('L', (width, height), 255 if feather == 0 else 0)
    if mask_image is not None:
        if mask_image.size != image.size or mask_image.mode != 'L':
            raise ValueError('掩膜必须为与原图同尺寸的L模式灰度图')
        mask = mask_image.crop(box)
        if feather:
            mask = mask.filter(ImageFilter.GaussianBlur(feather / 2))
    elif feather:
        ImageDraw.Draw(mask).rectangle((feather, feather, width - feather - 1, height - feather - 1), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(feather / 2))
    result = image.copy()
    result.paste(mirrored.crop(box), (left, top), mask)
    return result


def mirror_object(image, box, object_mask, axis_top=None, axis_bottom=None, feather=1, erase_mask=None):
    """Mirror a masked object; fill vacated pixels from a smooth left background strip."""
    # Validation and reflection use the same coordinate convention as mirror-region.
    reflected = mirror_region(image, box, axis_top, axis_bottom, 0)
    mirrored_mask = mirror_region(object_mask, box, axis_top, axis_bottom, 0)
    if object_mask.size != image.size or object_mask.mode != 'L':
        raise ValueError('物体掩膜必须为与原图同尺寸的L模式灰度图')
    left, top, right, bottom = box
    clean = image.copy()
    strip_width = min(5, right - left)
    background = image.crop((left, top, left + strip_width, bottom)).resize((1, bottom - top), Image.Resampling.BOX)
    background = background.filter(ImageFilter.GaussianBlur(3)).resize((right - left, bottom - top))
    # Clear antialiased edges around the old silhouette as well as its interior.
    if erase_mask is not None and (erase_mask.size != image.size or erase_mask.mode != 'L'):
        raise ValueError('清除掩膜必须为与原图同尺寸的L模式灰度图')
    erase = (erase_mask or object_mask).crop(box).filter(ImageFilter.MaxFilter(5))
    paste = mirrored_mask.crop(box)
    if feather:
        erase = erase.filter(ImageFilter.GaussianBlur(feather / 2))
        paste = paste.filter(ImageFilter.GaussianBlur(feather / 2))
    clean.paste(background, (left, top), erase)
    clean.paste(reflected.crop(box), (left, top), paste)
    return clean


def positive(value):
    value = int(value)
    if value <= 0:
        raise argparse.ArgumentTypeError("必须是正整数")
    return value


def read_image(path):
    with Image.open(path) as source:
        source.load()
        result = ImageOps.exif_transpose(source).copy()
        result.info["source_format"] = source.format
        return result


def save_new(image, path, image_format=None):
    path = Path(path)
    if path.exists():
        raise ValueError(f"输出已存在，拒绝覆盖: {path}")
    fmt = image_format.upper() if image_format else Image.registered_extensions().get(path.suffix.lower())
    if fmt == "JPG":
        fmt = "JPEG"
    if not fmt:
        raise ValueError("无法根据后缀识别格式，请指定 --format")
    if fmt == "JPEG" and image.mode not in ("RGB", "L"):
        raise ValueError("JPEG 不支持透明通道；请先明确填充背景（pad），再转换")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation protects existing output even if another writer races us.
    with path.open("xb") as handle:
        try:
            image.save(handle, format=fmt)
        except Exception:
            handle.close()
            path.unlink(missing_ok=True)
            raise
    return {"output": str(path.resolve()), "size": list(image.size), "format": fmt}


def build_model_review(paths, output, *, columns=2, cell_size=768, max_bytes=350_000, background="#202020"):
    """Build a compact JPEG for model inspection; never modify the source images."""
    paths = [Path(path) for path in paths]
    if not paths:
        raise ValueError("至少需要一张审核图片")
    if columns <= 0 or cell_size < 128:
        raise ValueError("columns 必须为正数，cell-size 必须至少为 128")
    if max_bytes < 20_000:
        raise ValueError("max-bytes 必须至少为 20000")
    if output.suffix.lower() not in {".jpg", ".jpeg"}:
        raise ValueError("模型审核预览必须输出 JPEG，以便稳定控制请求体大小")
    if output.exists():
        raise ValueError(f"输出已存在，拒绝覆盖: {output}")
    background_rgba = ImageColor.getcolor(background, "RGBA")
    sources = []
    prepared = []
    for path in paths:
        before = path.read_bytes()
        digest = hashlib.sha256(before).hexdigest()
        image = read_image(path)
        sources.append({
            "path": str(path.resolve()),
            "bytes": len(before),
            "sha256": digest,
            "width": image.width,
            "height": image.height,
            "format": image.info.get("source_format"),
        })
        prepared.append(image)
    columns = min(columns, len(prepared))
    rows = math.ceil(len(prepared) / columns)
    label_height = 30
    canvas = Image.new("RGB", (columns * cell_size, rows * cell_size), background_rgba[:3])
    draw = ImageDraw.Draw(canvas)
    for index, image in enumerate(prepared):
        x = (index % columns) * cell_size
        y = (index // columns) * cell_size
        content_size = (cell_size - 20, cell_size - label_height - 16)
        fitted = ImageOps.contain(image.convert("RGBA"), content_size, Image.Resampling.LANCZOS)
        plate = Image.new("RGBA", fitted.size, background_rgba)
        plate.alpha_composite(fitted)
        canvas.paste(
            plate.convert("RGB"),
            (x + (cell_size - fitted.width) // 2, y + 8 + (content_size[1] - fitted.height) // 2),
        )
        draw.text((x + 8, y + cell_size - label_height + 4), f"Image {index + 1}", fill="#f2f2f2")
    current = canvas
    encoded = None
    for _ in range(10):
        for quality in (85, 80, 75, 70, 65, 60, 55, 50, 45):
            buffer = BytesIO()
            current.save(buffer, format="JPEG", quality=quality, optimize=True)
            if buffer.tell() <= max_bytes:
                encoded = buffer.getvalue()
                break
        if encoded is not None:
            break
        if current.width <= 320 or current.height <= 320:
            break
        current = ImageOps.contain(
            current,
            (max(1, int(current.width * 0.85)), max(1, int(current.height * 0.85))),
            Image.Resampling.LANCZOS,
        )
    if encoded is None:
        raise ValueError(f"无法在 {max_bytes} 字节内生成模型审核预览")
    for source in sources:
        path = Path(source["path"])
        after = hashlib.sha256(path.read_bytes()).hexdigest()
        if after != source["sha256"]:
            raise ValueError(f"审核过程中源图发生变化: {path}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        try:
            stream.write(encoded)
        except Exception:
            stream.close()
            output.unlink(missing_ok=True)
            raise
    return {
        "operation": "review",
        "output": str(output.resolve()),
        "bytes": len(encoded),
        "size": list(current.size),
        "format": "JPEG",
        "model_safe": len(encoded) <= max_bytes,
        "sources": sources,
        "source_files_unchanged": True,
    }


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    for command in ("resize", "pad", "trim", "convert", "check"):
        item = sub.add_parser(command, help={"resize": "等比例缩放到边界内", "pad": "居中填充画布（不缩放）", "trim": "裁掉全透明边缘", "convert": "转换格式（不执行智能抠图）", "check": "检查尺寸、格式及 alpha"}[command])
        item.add_argument("input", type=Path)
        if command != "check":
            item.add_argument("output", type=Path)
        if command in ("resize", "pad", "check"):
            item.add_argument("--width", type=positive, required=command != "check")
            item.add_argument("--height", type=positive, required=command != "check")
        if command == "pad":
            item.add_argument("--background", default="#00000000", help="Pillow 颜色，如 #ffffffff")
        if command == "convert":
            item.add_argument("--format", help="PNG / JPEG / WEBP 等 Pillow 格式")
    sheet = sub.add_parser("sheet", help="按输入顺序拼接 Sprite Sheet，不缩放；单图不得超过单元格")
    sheet.add_argument("inputs", nargs="+", type=Path)
    sheet.add_argument("--output", required=True, type=Path)
    sheet.add_argument("--cell-width", required=True, type=positive)
    sheet.add_argument("--cell-height", required=True, type=positive)
    sheet.add_argument("--columns", default=4, type=positive)
    sheet.add_argument("--background", default="#00000000")
    review = sub.add_parser("review", help="生成体积受限的 JPEG 模型审核预览；不改源图")
    review.add_argument("inputs", nargs="+", type=Path)
    review.add_argument("--output", required=True, type=Path)
    review.add_argument("--columns", default=2, type=positive)
    review.add_argument("--cell-size", default=768, type=positive)
    review.add_argument("--max-bytes", default=350_000, type=positive)
    review.add_argument("--background", default="#202020", help="透明区域填充色，如 #202020")
    mirror = sub.add_parser('mirror-region', help='仅镜像矩形选区，PNG无损另存；可指定倾斜轴衔接手腕')
    mirror.add_argument('input', type=Path)
    mirror.add_argument('output', type=Path)
    mirror.add_argument('--box', nargs=4, type=int, required=True, metavar=('X0', 'Y0', 'X1', 'Y1'))
    mirror.add_argument('--axis-top', type=float, help='选区顶部的镜像轴像素中心X坐标')
    mirror.add_argument('--axis-bottom', type=float, help='选区底部的镜像轴像素中心X坐标')
    mirror.add_argument('--feather', type=int, default=2, help='仅在矩形内部羽化的像素宽度，默认2')
    mirror.add_argument('--mask', type=Path, help='可选原图同尺寸灰度L掩膜；白色修改，黑色保留，框外总是保留')
    mirror.add_argument('--object-mask', type=Path, help='物体轮廓L掩膜；只镜像物体，用选区左缘背景色平滑填补原位置（仅适合简单背景）')
    mirror.add_argument('--erase-mask', type=Path, help='可选原位置清除L掩膜，须配合object-mask，适合单独清理旧轮廓')
    return parser


def execute(args):
    if args.operation == "review":
        return build_model_review(
            args.inputs,
            args.output,
            columns=args.columns,
            cell_size=args.cell_size,
            max_bytes=args.max_bytes,
            background=args.background,
        )
    if args.operation == "sheet":
        images = [read_image(path).convert("RGBA") for path in args.inputs]
        for image in images:
            if image.width > args.cell_width or image.height > args.cell_height:
                raise ValueError("图片超过单元格尺寸；请先 resize，拒绝裁切溢出内容")
        canvas = Image.new("RGBA", (args.columns * args.cell_width, math.ceil(len(images) / args.columns) * args.cell_height), ImageColor.getcolor(args.background, "RGBA"))
        for index, image in enumerate(images):
            x = (index % args.columns) * args.cell_width + (args.cell_width - image.width) // 2
            y = (index // args.columns) * args.cell_height + (args.cell_height - image.height) // 2
            canvas.alpha_composite(image, (x, y))
        return save_new(canvas, args.output)
    image = read_image(args.input)
    if args.operation == 'mirror-region':
        if args.output.suffix.lower() != '.png':
            raise ValueError('局部像素编辑必须输出PNG，以便验证选区外像素不变')
        if args.mask and args.object_mask:
            raise ValueError('mask 与 object-mask 不可同时指定')
        if args.erase_mask and not args.object_mask:
            raise ValueError('erase-mask 须配合 object-mask')
        if args.object_mask:
            object_mask = read_image(args.object_mask)
            if object_mask.size != image.size or object_mask.mode != 'L':
                raise ValueError('物体掩膜必须为与原图同尺寸的L模式灰度图')
            # Run the shared argument checks even when using object compositing.
            mirror_region(image, tuple(args.box), args.axis_top, args.axis_bottom, args.feather)
            erase_mask = read_image(args.erase_mask) if args.erase_mask else None
            result = mirror_object(image, tuple(args.box), object_mask, args.axis_top, args.axis_bottom, args.feather, erase_mask)
        else:
            mask = read_image(args.mask) if args.mask else None
            result = mirror_region(image, tuple(args.box), args.axis_top, args.axis_bottom, args.feather, mask)
        report = save_new(result, args.output, 'PNG')
        report.update(operation='mirror-region', box=args.box, axis_top=args.axis_top, axis_bottom=args.axis_bottom, feather=args.feather)
        report.update(mask=str(args.mask) if args.mask else None, object_mask=str(args.object_mask) if args.object_mask else None, erase_mask=str(args.erase_mask) if args.erase_mask else None)
        return report
    if args.operation == "check":
        alpha = "A" in image.getbands() or "transparency" in image.info
        result = {"input": str(args.input.resolve()), "width": image.width, "height": image.height, "format": image.info.get("source_format"), "mode": image.mode, "has_alpha": alpha, "has_transparent_pixels": image.convert("RGBA").getchannel("A").getextrema()[0] < 255}
        result["matches_expected"] = (args.width is None or args.width == image.width) and (args.height is None or args.height == image.height)
        return result
    if args.operation == "resize":
        image = ImageOps.contain(image, (args.width, args.height), Image.Resampling.LANCZOS)
    elif args.operation == "pad":
        if image.width > args.width or image.height > args.height:
            raise ValueError("输入超过画布尺寸，请先 resize")
        color = ImageColor.getcolor(args.background, "RGBA")
        canvas = Image.new("RGBA", (args.width, args.height), color)
        canvas.alpha_composite(image.convert("RGBA"), ((args.width - image.width) // 2, (args.height - image.height) // 2))
        image = canvas.convert("RGB") if color[3] == 255 else canvas
    elif args.operation == "trim":
        if "A" not in image.getbands() and "transparency" not in image.info:
            raise ValueError("图片没有透明通道，不能执行透明区域裁切")
        image = image.convert("RGBA")
        bounds = image.getchannel("A").getbbox()
        if bounds is None:
            raise ValueError("图片完全透明，没有可裁切的非透明区域")
        image = image.crop(bounds)
    return save_new(image, args.output, getattr(args, "format", None))


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = execute(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("matches_expected", True) else 1
    except (OSError, ValueError, KeyError) as error:
        print(f"错误: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
