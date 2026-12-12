"""Apply explicit target-local Euler deltas to a fine_v3 Pose JSON."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from asset_lib import inside


ROOT = Path(__file__).resolve().parents[2]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def parse_delta(value: str) -> tuple[str, list[float]]:
    bone, separator, numbers = value.partition("=")
    if not separator or not bone:
        raise ValueError("Rotation delta must use BONE=X,Y,Z")
    parts = [part.strip() for part in numbers.split(",")]
    if len(parts) != 3:
        raise ValueError("Rotation delta must use BONE=X,Y,Z")
    return bone, [float(part) for part in parts]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--rotation", action="append", default=[], metavar="BONE=X,Y,Z")
    parser.add_argument("--note", default="")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    root = ROOT.resolve()
    source = inside(root, args.input)
    output = inside(root, args.output)
    receipt_path = output.with_suffix(".tuning.json")
    if not args.force and any(path.exists() for path in (output, receipt_path)):
        raise FileExistsError("Pose tuning output exists; pass --force")
    pose = json.loads(source.read_text(encoding="utf-8"))
    if pose.get("schema_version") != 1 or not isinstance(pose.get("bones"), dict):
        raise ValueError("Invalid fine_v3 Pose JSON")
    applied = {}
    for value in args.rotation:
        bone, delta = parse_delta(value)
        current = pose["bones"].get(bone, [0.0, 0.0, 0.0])
        if not isinstance(current, list) or len(current) != 3:
            raise ValueError("Invalid existing rotation for " + bone)
        pose["bones"][bone] = [
            round(float(current[index]) + delta[index], 6)
            for index in range(3)
        ]
        applied[bone] = {
            "delta": delta,
            "before": current,
            "after": pose["bones"][bone],
        }
    if args.note:
        pose["note"] = args.note
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(pose, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    receipt = {
        "schema_version": 1,
        "status": "candidate_unapproved",
        "input": relative(root, source),
        "input_sha256": digest(source),
        "output": relative(root, output),
        "output_sha256": digest(output),
        "applied": applied,
        "note": args.note,
        "limitations": [
            "Deltas are target-local XYZ Euler degrees, not anatomical limits.",
            "No contact, balance, cloth or IK solve.",
        ],
    }
    receipt_path.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "output": relative(root, output),
        "receipt": relative(root, receipt_path),
        "sha256": receipt["output_sha256"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"tune_fine_pose: {exc}", file=sys.stderr)
        raise SystemExit(1)
