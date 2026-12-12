"""Prepare Hero rig and registered turnaround references for the web route."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Shared/scripts"))
sys.path.insert(0, str(ROOT / "ImageGen/scripts"))
sys.path.insert(0, str(ROOT / "ChatGPTWeb/scripts"))

from asset_lib import inside, resolve_subject  # noqa: E402
from generation_contract import (  # noqa: E402
    render_prompt_block,
    resolve_contract,
    validate_config as validate_generation_contracts,
)
from reference_inputs import build_scene_bundle, save_bundle  # noqa: E402
import hero_rig_library  # noqa: E402
import web_task  # noqa: E402


def reference_suffix(*, pose_specific: bool, back_reference: bool) -> str:
    back_text = (
        "另有一张独立背面裁片，只用于核对衣摆、披风开衩和背部服装边界；"
        "它不是动作、站姿或多视图排版参考。"
        if back_reference
        else "本任务没有提供独立背面裁片；不可见的背面服装只作保守延续。"
    )
    pose_text = (
        "最后一张结构图是为本动作准备的专用视觉参考，只继承其动作方向、"
        "关节投影、骨长、附肢数量和半透明躯干体块包络。"
        if pose_specific
        else "最后一张结构图是中性 fine_v3 骨架检查图，不是本次动作锁定；"
        "只继承骨长、骨链拓扑和附肢数量，不复制其站姿，动作按本次文字完成。"
    )
    return (
        "只生成一张完整单幅插画，不要输出三视图、拼贴、棋盘格、编号、文字、"
        "水印、边框或解释。Image 2 是从最新干净三视图中隔离出的单一正面裁片，"
        "只用于核对面部、服装和正视图中的肢体数量，不得复制浅灰背景、站姿或"
        "任何多视图排版。" + back_text + pose_text +
        "不能把彩色骨架或黑色背景画进成图。动作、镜头和场景按本次文字需求与"
        "上述职责共同完成；结构参考不是 ControlNet，不虚报硬锁定。"
    )


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def first_identity_reference(profile: dict) -> dict:
    refs = [
        ref
        for ref in profile.get("references", [])
        if ref.get("path") and ref.get("approved") is True
    ]
    if not refs:
        raise ValueError(f"{profile.get('id')}: no approved identity reference")
    return sorted(refs, key=lambda item: item.get("priority", 999))[0]


def checked_file(value: str, expected: str) -> Path:
    path = inside(ROOT, value)
    if not expected or file_hash(path) != expected:
        raise ValueError(f"Registration asset hash mismatch: {value}")
    return path


def registration_crops(plan: dict) -> dict:
    manifests = plan.get("registration_crop_manifests")
    if manifests is None:
        directory = inside(ROOT, "Shared/outputs/drafts/hero_rig_library")
        manifests = [rel(path) for path in directory.glob("turnaround_*_crops_*/manifest.json")]
    if not isinstance(manifests, list) or not manifests:
        raise ValueError("registration_crop_manifests must list at least one manifest")
    result = {}
    for value in manifests:
        path = inside(ROOT, value)
        manifest = json.loads(path.read_text(encoding="utf-8-sig"))
        if manifest.get("schema_version") != 1:
            raise ValueError(f"Unsupported registration crop manifest: {value}")
        for row in manifest["assets"]:
            if str(row.get("review_status", "")).lower() in {"rejected", "superseded", "作废"}:
                continue
            view = row["role"].split("_", 1)[0]
            if view not in {"front", "back"}:
                continue
            source_run = Path(row["source"]).parent.parent.name
            source_match = re.search(r"_(\d{8})(?:_r(\d+))?$", source_run)
            dated_manifest = re.findall(r"\d{8}", path.parent.name)
            crop_revision = re.search(r"[_-]v(\d+)$", path.parent.name)
            key = (
                int(source_match[1]) if source_match else 0,
                int(source_match[2] or 0) if source_match else 0,
                int(dated_manifest[-1]) if dated_manifest else 0,
                int(row.get("crop_revision", crop_revision[1] if crop_revision else 0)),
            )
            result.setdefault((row["subject_id"], view), []).append((key, row, value))
    return result


def select_crop(crops: dict, subject_id: str, view: str, subject_plan: dict) -> dict:
    candidates = []
    for key, row, manifest in crops.get((subject_id, view), []):
        if "reference_set" in row and row["reference_set"] != subject_plan.get("reference_set"):
            continue
        candidates.append((key, row, manifest))
    if not candidates:
        raise ValueError(f"{subject_id}: no registered {view} turnaround crop for this reference set")
    best_key = max(key for key, _, _ in candidates)
    newest = [(row, manifest) for key, row, manifest in candidates if key == best_key]
    if len({(row["source_sha256"], row["crop_sha256"]) for row, _ in newest}) > 1:
        raise ValueError(f"{subject_id}: conflicting latest {view} crops, specify a manifest or crop_revision")
    row, manifest = newest[0]
    source = checked_file(row["source"], row["source_sha256"])
    crop = checked_file(row["crop"], row["crop_sha256"])
    return dict(row, source=rel(source), crop=rel(crop), manifest=manifest)


def resolve_shot_assets(shot: dict, subject_plan: dict, crops: dict) -> dict:
    subject_id = shot["subject_id"]
    front = select_crop(crops, subject_id, "front", subject_plan)
    back = None
    if shot.get("back_reference_required"):
        back = select_crop(crops, subject_id, "back", subject_plan)
        if back["source_sha256"] != front["source_sha256"]:
            raise ValueError(f"{subject_id}: front and back crops must come from the same turnaround")
    rig = hero_rig_library.resolve_subject(ROOT, subject_id)
    built = rig.get("built")
    if not built:
        raise ValueError(f"{subject_id}: registered rig has not been built")
    if built["template_path"] != rig["body_type"]["template_path"]:
        raise ValueError(f"{subject_id}: current rig catalog and build manifest disagree")
    checked_file(built["template_path"], built["template_sha256"])
    skeleton = shot.get("pose_reference")
    receipt_path = shot.get("pose_receipt")
    if not skeleton and (shot.get("pose_specific_required") or shot.get("body_envelope_required")
                         or shot.get("continuous_envelope_required") or receipt_path or shot.get("pose_source")):
        raise ValueError(f"{shot['run']}: required pose reference is missing")
    receipt = {}
    instance_path = None
    if skeleton:
        if not shot.get("pose_source") or not receipt_path:
            raise ValueError(f"{shot['run']}: pose reference needs a pose source and structure render receipt")
        if inside(ROOT, receipt_path) != inside(ROOT, skeleton).with_suffix(".structure.json"):
            raise ValueError(f"{shot['run']}: pose receipt must belong to the selected image")
        receipt, _ = web_task.checked_hero_render(
            ROOT, skeleton, subject_id, pose_source=shot["pose_source"], neutral=False,
        )
        instance_path = inside(ROOT, receipt["blend"]).with_suffix(".instance.json")
        if shot.get("body_envelope_required") and not receipt.get("show_body_envelope"):
            raise ValueError(f"{shot['run']}: render receipt does not include the required body envelope")
        if shot.get("continuous_envelope_required") and not receipt.get("continuous_envelope"):
            raise ValueError(f"{shot['run']}: continuous posed body envelope is required")
    return {
        "front": front, "back": back, "skeleton": skeleton, "receipt": receipt,
        "rig": {
            "body_type_id": rig["body_type_id"], "library_version": rig["library_version"],
            "template": built["template_path"], "template_sha256": built["template_sha256"],
            "instance_receipt": rel(instance_path) if instance_path else None,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--plan",
        default="ChatGPTWeb/tasks/hero_rig_turnaround_showcase_20261211.yaml",
    )
    parser.add_argument("--output", default="ChatGPTWeb/outputs/drafts")
    parser.add_argument(
        "--ordinal",
        action="append",
        type=int,
        dest="ordinals",
        help="Prepare only this shot ordinal; repeat to select multiple shots",
    )
    parser.add_argument(
        "--batch-id",
        help="Optional output batch ID override for a targeted rerun",
    )
    parser.add_argument(
        "--run-prefix",
        help="Optional run prefix override for a targeted rerun",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate contracts, pose authority and required crops without writing runs",
    )
    args = parser.parse_args()

    plan_argument = Path(args.plan)
    if plan_argument.is_absolute():
        plan_path = plan_argument.resolve()
        if not plan_path.is_relative_to(ROOT.resolve()):
            raise ValueError("Plan path escapes the project")
    else:
        plan_path = inside(ROOT, args.plan)
    plan = yaml.safe_load(plan_path.read_text(encoding="utf-8"))
    if plan.get("schema_version") != 1:
        raise ValueError("Expected showcase schema_version 1")
    subjects = plan.get("subjects", {})
    shots = plan.get("shots", [])
    if not isinstance(subjects, dict) or not isinstance(shots, list) or not shots:
        raise ValueError("Showcase requires a nonempty shots list and a subjects map")
    ordinals = [shot.get("ordinal") for shot in shots]
    if any(type(value) is not int or value < 1 for value in ordinals) or len(set(ordinals)) != len(shots):
        raise ValueError("Shot ordinals must be unique positive integers")
    if len({shot.get("run") for shot in shots}) != len(shots):
        raise ValueError("Shot run IDs must be unique")
    if {shot.get("subject_id") for shot in shots} != set(subjects):
        raise ValueError("All and only the configured subjects must appear")
    selected_ordinals = set(args.ordinals or ordinals)
    unknown_ordinals = selected_ordinals - set(ordinals)
    if unknown_ordinals:
        raise ValueError(
            "Unknown shot ordinal(s): "
            + ", ".join(str(value) for value in sorted(unknown_ordinals))
        )
    selected_shots = [
        shot for shot in shots if shot["ordinal"] in selected_ordinals
    ]
    contract_errors = validate_generation_contracts(ROOT)
    if contract_errors:
        raise ValueError("Generation contract validation failed: " + "; ".join(contract_errors))
    rig_errors = hero_rig_library.validate_catalog(ROOT, require_templates=True)
    if rig_errors:
        raise ValueError("Current rig library validation failed: " + "; ".join(rig_errors))
    crops = registration_crops(plan)
    shot_assets = {
        shot["ordinal"]: resolve_shot_assets(shot, subjects[shot["subject_id"]], crops)
        for shot in selected_shots
    }
    if args.validate_only:
        checked = []
        for shot in selected_shots:
            assets = shot_assets[shot["ordinal"]]
            checked.append({
                "ordinal": shot["ordinal"],
                "subject_id": shot["subject_id"],
                "pose_control": (
                    "pose_specific_reference" if assets["skeleton"] else "text_only_neutral_skeleton"
                ),
                "body_envelope_required": bool(shot.get("body_envelope_required")),
                "back_reference_required": bool(assets["back"]),
                "contract_version": resolve_contract(ROOT, shot["subject_id"])["contract_version"],
                "registration_assets": assets,
            })
        print(json.dumps({"validated": len(checked), "shots": checked}, ensure_ascii=False))
        return 0

    output_root = inside(ROOT, args.output)
    batch_id = args.batch_id or plan["batch_id"]
    run_prefix = args.run_prefix or plan["run_prefix"]
    if Path(batch_id).name != batch_id:
        raise ValueError("batch-id must be a single path component")
    if not run_prefix or any(char in run_prefix for char in "\\/"):
        raise ValueError("run-prefix must be a non-empty single path component")
    snapshot_root = output_root / batch_id / "snapshots"
    snapshot_root.mkdir(parents=True, exist_ok=False)
    batch_records = []

    for shot in selected_shots:
        subject_id = shot["subject_id"]
        subject_plan = subjects[subject_id]
        date_marker = "_20261211"
        date_index = shot["run"].find(date_marker)
        if date_index < 0:
            raise ValueError(f"{shot['run']}: expected date marker {date_marker}")
        run_id = run_prefix + shot["run"][date_index + len(date_marker):]
        reference_set = subject_plan.get("reference_set")
        profile = resolve_subject(ROOT, subject_id, reference_set)
        identity = first_identity_reference(profile)
        quality_contract = resolve_contract(ROOT, subject_id)

        assets = shot_assets[shot["ordinal"]]
        front = assets["front"]
        back = assets["back"]
        turnaround_path = inside(ROOT, front["source"])
        front_crop_rel = front["crop"]
        front_crop_path = inside(ROOT, front_crop_rel)
        back_crop_rel = back["crop"] if back else None
        back_crop_path = inside(ROOT, back_crop_rel) if back else None
        back_reference_required = bool(back)
        pose_source_rel = shot.get("pose_source")
        pose_receipt_rel = shot.get("pose_receipt")
        body_envelope_required = bool(shot.get("body_envelope_required"))
        pose_receipt_document = assets["receipt"]
        pose_specific = bool(assets["skeleton"])
        if pose_specific:
            skeleton_path = inside(ROOT, assets["skeleton"])
        else:
            neutral_path = snapshot_root / run_id / "neutral.blend"
            instance = hero_rig_library.instantiate_subject(ROOT, subject_id, neutral_path)
            skeleton_path = neutral_path.with_suffix(".png")
            render = subprocess.run(
                [
                    sys.executable, str(ROOT / "Shared/scripts/render_pose_structure.py"),
                    "--blend", rel(neutral_path), "--output", rel(skeleton_path),
                    "--id", run_id, "--camera-position", *map(str, shot["camera"]),
                    "--target", *map(str, shot["target"]), "--show-body-envelope",
                ],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            )
            if render.returncode:
                raise ValueError(f"{run_id}: neutral structure render failed: {render.stderr.strip()}")
            pose_receipt_path = skeleton_path.with_suffix(".structure.json")
            pose_receipt_rel = rel(pose_receipt_path)
            pose_receipt_document, _ = web_task.checked_hero_render(
                ROOT, skeleton_path, subject_id, neutral=True,
            )
            assets["rig"]["instance_receipt"] = instance["instance_manifest"]
        skeleton_rel = rel(skeleton_path)

        instance_id = f"{subject_id}_{shot['ordinal']:02d}"
        snapshot = {
            "schema_version": 1,
            "description": (
                f"{shot['title']} registration/rig binding. This snapshot records "
                "the single subject instance and intended camera. It is not a "
                "rigid pose unless pose_specific is true, and it is not an identity approval."
            ),
            "pose_control": "pose_specific_reference" if pose_specific else "text_only_neutral_skeleton",
            "pose_specific": pose_specific,
            "pose_source": pose_source_rel,
            "pose_receipt": pose_receipt_rel,
            "retarget_audit": pose_receipt_document["retarget_audit"],
            "body_envelope_required": body_envelope_required,
            "registration_rig": assets["rig"],
            "registration_turnaround": {"front": front, "back": back},
            "camera": {
                "position": pose_receipt_document.get("camera_position", shot["camera"]),
                "target": pose_receipt_document.get("target", shot["target"]),
                "projection": "orthographic",
                "intended_final_lens_mm": shot["lens_mm"],
            },
            "instances": [
                {
                    "instance_id": instance_id,
                    "subject_id": subject_id,
                    "position": shot["position"],
                    "reference_set": reference_set,
                    "quality_contract_version": quality_contract["contract_version"],
                }
            ],
        }
        snapshot_path = snapshot_root / f"{run_id}.json"
        snapshot_path.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        request = "\n\n".join([
            shot["request"].strip(),
            render_prompt_block(
                quality_contract,
                pose_specific=pose_specific,
                back_reference_supplied=back_reference_required,
            ),
            reference_suffix(
                pose_specific=pose_specific,
                back_reference=back_reference_required,
            ),
        ])
        pose_references = [
            {
                "instance_id": instance_id,
                "path": front_crop_rel,
                "sha256": file_hash(front_crop_path),
                "approved": False,
                "purpose": (
                    "最新干净注册三视图的单正面裁片，用于核对身份、服装和"
                    "正视肢体数量；不是动作、相机、背景或排版参考。"
                ),
                "provenance": {
                    "origin": "project_created",
                    "author": "Codex + ChatGPT web route",
                    "source_path": front_crop_rel,
                    "source_kind": "front_crop_from_latest_registration_turnaround",
                    "source_turnaround": front["source"],
                    "source_turnaround_sha256": front["source_sha256"],
                    "registration_manifest": front["manifest"],
                    "license_status": "project_created",
                },
            }
        ]
        if back_reference_required:
            pose_references.append(
                {
                    "instance_id": instance_id,
                    "path": back_crop_rel,
                    "sha256": file_hash(back_crop_path),
                    "approved": False,
                    "purpose": (
                        "最新干净注册三视图的单背面裁片，只核对背面衣摆、披风、开衩、"
                        "发束和背部结构数量；不是动作、相机、背景或排版参考。"
                    ),
                    "provenance": {
                        "origin": "project_created",
                        "author": "Codex + ChatGPT web route",
                        "source_path": back_crop_rel,
                        "source_kind": "back_crop_from_latest_registration_turnaround",
                        "source_turnaround": back["source"],
                        "source_turnaround_sha256": back["source_sha256"],
                        "registration_manifest": back["manifest"],
                        "license_status": "project_created",
                    },
                }
            )
        scene_task = {
            "schema_version": 1,
            "request": request,
            "style_id": plan["style_id"],
            "quality_contract": quality_contract,
            "subject_instances": [
                {
                    "instance_id": instance_id,
                    "subject_id": subject_id,
                    "reference_set": reference_set,
                    "reference_paths": [identity["path"]],
                    "position": shot["position"],
                }
            ],
            "scene_reference": {
                "path": skeleton_rel,
                "sha256": file_hash(skeleton_path),
                "approved": False,
                "provenance": {
                    "origin": "project_created",
                    "author": "project deterministic Blender preview",
                    "source_path": skeleton_rel,
                    "source_kind": (
                        (
                            "pose_specific_structure_with_body_envelope"
                            if body_envelope_required
                            else "pose_specific_structure_render"
                        )
                        if pose_specific
                        else "fine_v3_neutral_skeleton_render"
                    ),
                    "license_status": "project_created",
                    "note": (
                        "Pose-specific structure reference only." if pose_specific else
                        "Neutral skeleton visual reference only; not a shot-specific "
                        "pose lock, skinned model or identity approval."
                    ),
                    "body_envelope": bool(
                        pose_receipt_document.get("show_body_envelope")
                    ),
                },
                "snapshot": {
                    "path": rel(snapshot_path),
                    "sha256": file_hash(snapshot_path),
                },
            },
            "pose_references": pose_references,
        }
        bundle = build_scene_bundle(ROOT, scene_task, allow_candidates=True)
        bundle_dir, record_path = save_bundle(ROOT, bundle)
        task_path = web_task.prepare(
            bundle_dir / "reference_bundle.json",
            run_id,
            session_mode=plan["session_mode"],
        )
        quality_path = task_path.parent / "quality_contract.json"
        quality_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "subject_id": subject_id,
                    "contract": quality_contract,
                    "pose_control": (
                        "pose_specific_reference" if pose_specific else "text_only_neutral_skeleton"
                    ),
                    "pose_specific": pose_specific,
                    "back_reference_required": back_reference_required,
                    "back_reference": back_crop_rel if back_reference_required else None,
                    "pose_source": pose_source_rel,
                    "pose_receipt": pose_receipt_rel,
                    "retarget_audit": pose_receipt_document["retarget_audit"],
                    "body_envelope": bool(
                        pose_receipt_document.get("show_body_envelope")
                    ),
                    "review_profile": {
                        "review_status": "Needs Review",
                        "required_regions": quality_contract["review_regions"],
                        "known_feedback": quality_contract["known_feedback"],
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        batch_records.append(
            {
                "ordinal": shot["ordinal"],
                "run": run_id,
                "chapter": shot["chapter"],
                "subject_id": subject_id,
                "title": shot["title"],
                "identity_reference": identity["path"],
                "turnaround": rel(turnaround_path),
                "turnaround_sha256": front["source_sha256"],
                "registration_rig": assets["rig"],
                "front_crop": front_crop_rel,
                "back_crop": back_crop_rel if back_reference_required else None,
                "skeleton": skeleton_rel,
                "pose_source": pose_source_rel,
                "pose_receipt": pose_receipt_rel,
                "retarget_audit": pose_receipt_document["retarget_audit"],
                "body_envelope": bool(
                    pose_receipt_document.get("show_body_envelope")
                ),
                "pose_control": (
                    "pose_specific_reference" if pose_specific else "text_only_neutral_skeleton"
                ),
                "quality_contract": rel(quality_path),
                "bundle": rel(bundle_dir / "reference_bundle.json"),
                "record": rel(record_path),
                "web_task": rel(task_path),
                "prompt": rel(task_path.parent / "prompt.txt"),
            }
        )

    selected_coverage = {
        record["subject_id"] for record in batch_records
    }
    manifest = {
        "schema_version": 1,
        "batch": batch_id,
        "created_for": "2026-12-11 Hero fine_v3 rig and clean-turnaround visual test",
        "session_mode": plan["session_mode"],
        "style_id": plan["style_id"],
        "shot_count": len(batch_records),
        "subject_count": len(selected_coverage),
        "coverage": sorted(selected_coverage),
        "chapters": {
            str(chapter): [
                record["run"] for record in batch_records if record["chapter"] == chapter
            ]
            for chapter in sorted({record["chapter"] for record in batch_records})
        },
        "shots": batch_records,
        "selection_ordinals": [record["ordinal"] for record in batch_records],
        "candidate": True,
        "review_status": "Needs Review",
        "limitations": [
            "Skeleton previews are visual references, not ControlNet or rigid pose locks.",
            "Registration turnarounds remain candidate / Needs Review.",
            "No generated image has been approved or promoted by this preparation step.",
        ],
    }
    manifest_path = output_root / batch_id / "batch_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {"manifest": rel(manifest_path), "shots": len(batch_records)},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"prepare_hero_showcase: {exc}", file=sys.stderr)
        raise SystemExit(1)
