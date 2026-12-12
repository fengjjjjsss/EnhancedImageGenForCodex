"""Audit pose-specific structure references declared by a Hero showcase plan."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PLAN = "ChatGPTWeb/tasks/hero_rig_turnaround_showcase_20261211.yaml"
DEFAULT_OUTPUT = "Shared/outputs/drafts/hero_pose_retarget_20261211/manifest.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inside(root: Path, value: str | Path) -> Path:
    path = Path(value)
    path = (root / path).resolve() if not path.is_absolute() else path.resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Path escapes project root: " + str(value))
    return path


def relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", default=DEFAULT_PLAN)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    root = ROOT.resolve()
    plan_path = inside(root, args.plan)
    plan = yaml.safe_load(plan_path.read_text(encoding="utf-8"))
    shots = plan.get("shots")
    if not isinstance(shots, list):
        raise ValueError("Plan requires shots")
    records = []
    for shot in shots:
        pose_path = shot.get("pose_reference")
        source_path = shot.get("pose_source")
        receipt_path = shot.get("pose_receipt")
        if not any((pose_path, source_path, receipt_path)):
            continue
        if not all((pose_path, source_path, receipt_path)):
            raise ValueError(f"Shot {shot.get('ordinal')}: incomplete pose provenance")
        pose = inside(root, pose_path)
        source = inside(root, source_path)
        receipt_file = inside(root, receipt_path)
        for path in (pose, source, receipt_file):
            if not path.is_file():
                raise FileNotFoundError(path)
        receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
        pose_document = json.loads(source.read_text(encoding="utf-8"))
        if receipt.get("output_sha256") != digest(pose):
            raise ValueError(f"Shot {shot.get('ordinal')}: pose receipt hash mismatch")
        records.append(
            {
                "ordinal": shot["ordinal"],
                "subject_id": shot["subject_id"],
                "title": shot["title"],
                "pose_reference": relative(root, pose),
                "pose_reference_sha256": digest(pose),
                "pose_source": relative(root, source),
                "pose_source_sha256": digest(source),
                "pose_receipt": relative(root, receipt_file),
                "pose_receipt_sha256": digest(receipt_file),
            "body_envelope": bool(receipt.get("show_body_envelope")),
            "chain_validation": pose_document.get("chain_validation", {}),
                "pose_specific_required": bool(shot.get("pose_specific_required")),
                "review_status": "candidate / Needs Review",
            }
        )
    required_missing = [
        shot["ordinal"]
        for shot in shots
        if shot.get("pose_specific_required") and not shot.get("pose_reference")
    ]
    result = {
        "schema_version": 1,
        "plan": relative(root, plan_path),
        "plan_sha256": digest(plan_path),
        "pose_specific_count": len(records),
        "required_missing": required_missing,
        "all_required_present": not required_missing,
        "records": records,
        "candidate": True,
        "review_status": "Needs Review",
    }
    output = inside(root, args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "output": relative(root, output),
        "pose_specific_count": len(records),
        "required_missing": required_missing,
    }, ensure_ascii=False))
    return 0 if not required_missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
