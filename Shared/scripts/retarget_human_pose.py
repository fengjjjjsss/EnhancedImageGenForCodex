"""Retarget an audited human action onto a fine_v3 Hero rig without bone scaling."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from asset_lib import inside, load_yaml, resolve_subject
import hero_rig_library
from registered_actions import export_action


ROOT = Path(__file__).resolve().parents[2]
MAPPING = "Shared/assets/rigs/humanoid_pose_retarget.yaml"
BLENDER_SCRIPT = "Shared/scripts/retarget_human_pose_blender.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--action", required=True)
    parser.add_argument("--output-pose", required=True)
    parser.add_argument("--output-blend")
    parser.add_argument("--output-receipt")
    parser.add_argument("--tuning", type=Path)
    parser.add_argument("--blender")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    root = ROOT.resolve()
    output_pose = inside(root, args.output_pose)
    output_blend = inside(
        root,
        args.output_blend or relative(root, output_pose.with_suffix(".blend")),
    )
    output_receipt = inside(
        root,
        args.output_receipt or relative(root, output_pose.with_suffix(".retarget.json")),
    )
    if not args.force and any(path.exists() for path in (output_pose, output_blend, output_receipt)):
        raise FileExistsError("Retarget output already exists; pass --force to rebuild")
    profile = resolve_subject(root, args.subject)
    if (profile.get("anatomy") or {}).get("body_plan") != "humanoid":
        raise ValueError("This retarget adapter is humanoid-only")
    detailed = hero_rig_library.resolve_subject(root, args.subject)
    blender = hero_rig_library.find_blender(args.blender)
    if not blender:
        raise ValueError("Blender executable not found")
    tuning = None
    if args.tuning:
        tuning = json.loads(inside(root, args.tuning).read_text(encoding="utf-8"))
    source = export_action(root, args.action, profile, tuning=tuning)
    mapping_path = inside(root, MAPPING)
    mapping = load_yaml(mapping_path)
    if mapping.get("schema_version") != 1 or mapping.get("target_detail_level") != "fine_v3":
        raise ValueError("Invalid human pose retarget mapping")
    source_export = output_pose.with_suffix(".source.json")
    config_path = output_pose.with_suffix(".retarget-config.json")
    for path in (source_export, config_path):
        if path.exists() and not args.force:
            raise FileExistsError("Retarget evidence already exists: " + str(path))
        path.parent.mkdir(parents=True, exist_ok=True)
    source_export.write_text(
        json.dumps(source, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    config = {
        "schema_version": 1,
        "subject": detailed,
        "body_type_id": detailed["body_type_id"],
        "template": str(inside(root, detailed["body_type"]["template_path"])),
        "source": source,
        "source_export_sha256": sha256(source_export),
        "mapping": mapping,
        "mapping_path": MAPPING,
        "mapping_sha256": sha256(mapping_path),
        "output_blend": str(output_blend),
        "output_pose": str(output_pose),
        "output_receipt": str(output_receipt),
        "force": args.force,
    }
    config_path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    run = subprocess.run(
        [
            str(blender),
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(inside(root, BLENDER_SCRIPT)),
            "--",
            str(config_path),
        ],
        cwd=root,
        capture_output=True,
        timeout=300,
        check=False,
    )
    log_path = output_pose.with_suffix(".retarget.log")
    log_path.write_bytes(run.stdout + run.stderr)
    if run.returncode or not output_pose.is_file() or not output_receipt.is_file():
        raise ValueError("Retarget failed; see " + str(log_path))
    receipt = json.loads(output_receipt.read_text(encoding="utf-8"))
    receipt["source_export"] = relative(root, source_export)
    receipt["retarget_config"] = relative(root, config_path)
    receipt["retarget_log"] = relative(root, log_path)
    receipt["pose"] = relative(root, output_pose)
    receipt["blend"] = relative(root, output_blend)
    output_receipt.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "subject": args.subject,
        "action": args.action,
        "pose": relative(root, output_pose),
        "blend": relative(root, output_blend),
        "receipt": relative(root, output_receipt),
        "max_angular_error_degrees": receipt["max_angular_error_degrees"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"retarget_human_pose: {exc}", file=sys.stderr)
        raise SystemExit(1)
