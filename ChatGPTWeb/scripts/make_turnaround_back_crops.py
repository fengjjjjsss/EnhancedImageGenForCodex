"""Extract one clean back-view crop per registered Hero turnaround.

The source remains the complete three-view candidate. These single-view
derivatives prevent the web renderer from copying a three-column layout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
FRONT_MANIFEST = (
    "Shared/outputs/drafts/hero_rig_library/"
    "turnaround_front_crops_20261211/manifest.json"
)
DEFAULT_OUTPUT = (
    "Shared/outputs/drafts/hero_rig_library/"
    "turnaround_back_crops_20261211"
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inside(root: Path, value: str | Path) -> Path:
    path = Path(value)
    path = (root / path).resolve() if not path.is_absolute() else path.resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes project root: {value}")
    return path


def relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def extract(root: Path, output_root: Path) -> dict:
    manifest_path = inside(root, FRONT_MANIFEST)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assets = manifest.get("assets")
    if not isinstance(assets, list) or not assets:
        raise ValueError("Front-crop manifest requires assets")
    output_root.mkdir(parents=True, exist_ok=False)
    records = []
    for item in assets:
        subject_id = item["subject_id"]
        source = inside(root, item["source"])
        if digest(source) != item["source_sha256"]:
            raise ValueError(f"{subject_id}: source turnaround hash changed")
        with Image.open(source) as opened:
            opened.load()
            image = opened.convert("RGB")
            if image.width % 3:
                raise ValueError(f"{subject_id}: three-view source width is not divisible by three")
            column = image.width // 3
            margin_x = int(item["crop_box"][0])
            y0, y1 = int(item["crop_box"][1]), int(item["crop_box"][3])
            box = (2 * column + margin_x, y0, image.width - margin_x, y1)
            crop = image.crop(box)
        output = output_root / f"{subject_id}.png"
        crop.save(output, "PNG", optimize=True)
        records.append(
            {
                "subject_id": subject_id,
                "source": item["source"],
                "source_sha256": item["source_sha256"],
                "crop": relative(root, output),
                "crop_sha256": digest(output),
                "crop_box": list(box),
                "crop_size": list(crop.size),
                "role": "back_view_crop_from_latest_clean_turnaround",
                "approved": False,
                "review_status": "Needs Review",
            }
        )
    result = {
        "schema_version": 1,
        "batch": "hero_turnaround_back_crops_20261211",
        "source_manifest": FRONT_MANIFEST,
        "source_manifest_sha256": digest(manifest_path),
        "note": (
            "Single-view back crops isolate the 180-degree figure from the latest "
            "three-view candidates. The source three-view remains authoritative."
        ),
        "assets": records,
    }
    (output_root / "manifest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        root = args.root.resolve()
        result = extract(root, inside(root, args.output))
        print(json.dumps({
            "manifest": relative(root, inside(root, args.output) / "manifest.json"),
            "assets": len(result["assets"]),
        }, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
