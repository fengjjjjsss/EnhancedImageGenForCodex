#!/usr/bin/env python3
"""Dependency-free image signature and dimension verifier for C2CI."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path


def inspect_image(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        width, height = _png_dimensions(data)
        kind = "png"
    elif data[:2] == b"\xff\xd8":
        width, height = _jpeg_dimensions(data)
        kind = "jpeg"
    elif data[:4] in (b"RIFF",) and data[8:12] == b"WEBP":
        width, height = _webp_dimensions(data)
        kind = "webp"
    else:
        raise ValueError("unsupported or invalid image signature")
    if width <= 0 or height <= 0:
        raise ValueError("image dimensions must be positive")
    return {
        "path": str(path.resolve()),
        "format": kind,
        "width": width,
        "height": height,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _jpeg_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 4 or not data.endswith(b"\xff\xd9"):
        raise ValueError("truncated JPEG: missing EOI marker")
    i = 2
    sof = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    while i + 8 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        i += 2
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > len(data):
            break
        length = struct.unpack(">H", data[i : i + 2])[0]
        if marker in sof and i + 7 < len(data):
            height, width = struct.unpack(">HH", data[i + 3 : i + 7])
            return width, height
        i += length
    raise ValueError("JPEG dimensions not found")


def _png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 45:
        raise ValueError("truncated PNG")
    offset = 8
    width = height = None
    saw_idat = saw_iend = False
    while offset + 12 <= len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        end = offset + 12 + length
        if end > len(data):
            raise ValueError("truncated PNG chunk")
        payload = data[offset + 8 : offset + 8 + length]
        expected_crc = struct.unpack(">I", data[offset + 8 + length : end])[0]
        actual_crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise ValueError("invalid PNG chunk CRC")
        if offset == 8:
            if chunk_type != b"IHDR" or length != 13:
                raise ValueError("PNG must begin with a 13-byte IHDR")
            width, height = struct.unpack(">II", payload[:8])
        elif chunk_type == b"IDAT":
            saw_idat = True
        elif chunk_type == b"IEND":
            if length != 0 or end != len(data):
                raise ValueError("invalid PNG IEND or trailing bytes")
            saw_iend = True
            break
        offset = end
    if width is None or height is None or not saw_idat or not saw_iend:
        raise ValueError("incomplete PNG structure")
    return width, height


def _webp_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 20 or int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise ValueError("truncated or malformed WebP RIFF container")
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    if chunk == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
        return struct.unpack("<H", data[26:28])[0] & 0x3FFF, struct.unpack("<H", data[28:30])[0] & 0x3FFF
    if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    raise ValueError("WebP dimensions not found")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    args = parser.parse_args()
    try:
        result = inspect_image(args.image)
        if args.width is not None and result["width"] != args.width:
            raise ValueError(f"width {result['width']} != expected {args.width}")
        if args.height is not None and result["height"] != args.height:
            raise ValueError(f"height {result['height']} != expected {args.height}")
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"path": str(args.image), "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 1


if __name__ == "__main__":
    sys.exit(main())
