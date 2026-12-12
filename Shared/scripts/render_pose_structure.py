"""Render one saved fine_v3 pose to a camera-directed structure reference."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from asset_lib import inside
import hero_rig_library
import pose_retarget


ROOT = Path(__file__).resolve().parents[2]
RENDER_SCRIPT = "Shared/scripts/render_hero_rig_preview.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def vec3(values):
    if len(values) != 3 or any(not math.isfinite(value) for value in values):
        raise ValueError("Camera vectors require three finite numbers")
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blend", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--id", required=True)
    parser.add_argument("--camera-position", nargs=3, type=float, required=True)
    parser.add_argument("--target", nargs=3, type=float, required=True)
    parser.add_argument("--resolution", type=int, default=1200)
    parser.add_argument("--resolution-y", type=int, help="Optional image height for projected framing")
    parser.add_argument("--show-head-sphere", action="store_true")
    parser.add_argument("--show-body-envelope", action="store_true")
    parser.add_argument("--continuous-envelope", action="store_true",
                        help="Render a connected torso surface and visible limb/wing masses")
    parser.add_argument("--envelope-framing", choices=("full", "torso"), default="full")
    parser.add_argument("--blender")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if min(args.resolution, args.resolution_y or args.resolution) <= 0:
        parser.error("Image dimensions must be positive")
    if args.envelope_framing == "torso" and not args.continuous_envelope:
        parser.error("Torso framing requires --continuous-envelope")

    root = ROOT.resolve()
    blend = inside(root, args.blend)
    output = inside(root, args.output)
    if not blend.is_file():
        raise FileNotFoundError(blend)
    if output.exists() and not args.force:
        raise FileExistsError(output)
    camera_position = vec3(args.camera_position)
    target = vec3(args.target)
    direction = [
        camera_position[index] - target[index]
        for index in range(3)
    ]
    length = math.sqrt(sum(value * value for value in direction))
    if length < 1e-8:
        raise ValueError("Camera position equals target")
    direction = [value / length for value in direction]
    blender = hero_rig_library.find_blender(args.blender)
    if not blender:
        raise ValueError("Blender executable not found")
    output.parent.mkdir(parents=True, exist_ok=True)
    config_path = output.with_suffix(".render-config.json")
    result_path = output.with_suffix(".render-result.json")
    log_path = output.with_suffix(".render.log")
    receipt_path = output.with_suffix(".structure.json")
    for path in (config_path, result_path, log_path, receipt_path):
        if path.exists() and not args.force:
            raise FileExistsError(path)
    audit = pose_retarget.verify_instance(blend)
    subject = hero_rig_library.resolve_subject(root, audit['subject_id'])
    pose_retarget.verify_instance(blend, subject)
    if sha256(inside(root, subject['built']['template_path'])) != audit['template_sha256']:
        raise ValueError('Registered template changed')
    config = {
        "items": [{
            "id": args.id,
            "require_hero": True,
            "blend": str(blend),
            "output": str(output),
            "camera_direction": direction,
            "resolution": args.resolution,
            "resolution_y": args.resolution_y or args.resolution,
            "minimum_ortho_scale": 1.0,
            "show_head_sphere": args.show_head_sphere,
            "show_body_envelope": args.show_body_envelope or args.continuous_envelope,
            "continuous_envelope": args.continuous_envelope,
            "projected_framing": args.continuous_envelope or args.resolution_y is not None,
            "envelope_framing": args.envelope_framing,
        }],
        "result": str(result_path),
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
            str(inside(root, RENDER_SCRIPT)),
            "--",
            str(config_path),
        ],
        cwd=root,
        capture_output=True,
        timeout=300,
        check=False,
    )
    log_path.write_bytes(run.stdout + run.stderr)
    if run.returncode or not output.is_file() or not result_path.is_file():
        raise ValueError("Pose structure render failed; see " + str(log_path))
    result = json.loads(result_path.read_text(encoding="utf-8"))
    receipt = {
        "schema_version": 1,
        "status": "candidate_unapproved",
        "id": args.id,
        "blend": relative(root, blend),
        "blend_sha256": sha256(blend),
        "output": relative(root, output),
        "output_sha256": sha256(output),
        "camera_position": camera_position,
        "target": target,
        "camera_direction": direction,
        "resolution": args.resolution,
        "resolution_y": args.resolution_y or args.resolution,
        "show_body_envelope": args.show_body_envelope or args.continuous_envelope,
        "continuous_envelope": args.continuous_envelope,
        "envelope_framing": args.envelope_framing,
        "renderer": RENDER_SCRIPT,
        "render_result": result,
        "retarget_audit": audit,
        "limitations": [
            "Colored skeleton is a visual reference, not a web ControlNet lock.",
            "Orthographic structure framing is not the final illustration camera.",
            "No contact, balance, skin or cloth approval.",
        ],
    }
    pose_retarget.verify_render(root, receipt)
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
        print(f"render_pose_structure: {exc}", file=sys.stderr)
        raise SystemExit(1)
