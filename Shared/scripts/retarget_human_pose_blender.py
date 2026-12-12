"""Blender-only transfer of an exported human action to a fine_v3 Hero rig."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import instantiate_hero_rig as hero
import pose_retarget as retarget


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vector(values):
    if not isinstance(values, list) or len(values) != 3:
        raise ValueError("Expected a three-number vector")
    return Vector(tuple(float(value) for value in values))


def main():
    config_path = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    source = config["source"]
    mapping = config["mapping"]
    template = Path(config["template"]).resolve()
    output_blend = Path(config["output_blend"]).resolve()
    output_pose = Path(config["output_pose"]).resolve()
    output_receipt = Path(config["output_receipt"]).resolve()
    for path in (output_blend, output_pose, output_receipt, output_blend.with_suffix('.instance.json')):
        if path.exists() and not config.get("force"):
            raise FileExistsError("Refusing to overwrite: " + str(path))
        path.parent.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(
        filepath=str(template),
        load_ui=False,
        use_scripts=True,
    )
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if len(armatures) != 1:
        raise ValueError("Fine_v3 template requires exactly one armature")
    armature = armatures[0]
    if armature.get("body_type_id") != config["body_type_id"]:
        raise ValueError("Template/body type mismatch")
    if armature.get("detail_level") != "fine_v3":
        raise ValueError("Target is not a fine_v3 rig")
    subject = config['subject']
    if sha256(template) != subject['built']['template_sha256']:
        raise ValueError('Template hash mismatch')
    hero.apply_subject_channels(armature, subject)
    original = retarget.topology(armature)

    root_lift = float(source.get("root_lift", 0.0))
    joints = source.get("joints") or {}
    directions, skipped = {}, []
    for segment in sorted(mapping["segments"], key=lambda item: int(item["order"])):
        head_name = segment["source_head"]
        tail_name = segment["source_tail"]
        name = segment["target_bone"]
        if name in armature.data.bones and not retarget.active(armature.data.bones[name]):
            skipped.append(name)
            continue
        if head_name not in joints or tail_name not in joints:
            raise ValueError(f"Source action misses {head_name}/{tail_name}")
        directions[name] = list((vector(joints[tail_name]) - vector(joints[head_name])).normalized())
    intent = dict(schema_version=2, directions=directions)
    if root_lift:
        root = armature.data.bones["root"]
        intent["root_translation"] = list(root.matrix_local.to_3x3().inverted() @ Vector((0, 0, root_lift)))
    applied = hero.apply_pose(armature, intent)
    alignments = []
    for name, error in applied["residuals"]["direction_deg"].items():
        b = armature.pose.bones[name]
        alignments.append(dict(bone=name, desired_direction=directions[name],
                               actual_direction=list((b.tail - b.head).normalized()),
                               angular_error_degrees=error))
    max_error = max(item["angular_error_degrees"] for item in alignments)
    if max_error > 1.0:
        raise ValueError(f"Retarget direction error exceeds 1 degree: {max_error}")
    pose = {
        "schema_version": 1,
        "bones": applied["bones"],
        "locations": applied["locations"],
        "use_limb_ik": False,
        "note": (
            "fine_v3 retarget from audited human action; direction transfer preserves "
            "target bone lengths. No contact, balance, skin or cloth approval."
        ),
    }
    output_pose.write_text(
        json.dumps(pose, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    hero.save_instance(armature, subject, template, output_blend, pose, original, applied)
    receipt = {
        "schema_version": 1,
        "status": "candidate_unapproved",
        "source_action": source.get("action_id"),
        "source_rig": source.get("rig_type"),
        "target_body_type_id": config["body_type_id"],
        "target_detail_level": armature.get("detail_level"),
        "target_template": str(template),
        "target_template_sha256": sha256(template),
        "source_export_sha256": config["source_export_sha256"],
        "mapping_path": config["mapping_path"],
        "mapping_sha256": config["mapping_sha256"],
        "output_blend_sha256": sha256(output_blend),
        "output_pose_sha256": sha256(output_pose),
        "alignments": alignments,
        "skipped_disabled": skipped,
        "max_angular_error_degrees": max_error,
        "pose_json_note": (
            "Pose JSON includes nontrivial fine_v3 bone rotations in target local XYZ. "
            "FK only; no IK/contact solve."
        ),
        "limitations": [
            "Source joint directions do not encode twist, cloth, grip or contact.",
            "The retarget preserves fine_v3 bone lengths and topology.",
            "Visual review of pose and camera remains required.",
        ],
    }
    output_receipt.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "pose": str(output_pose),
        "blend": str(output_blend),
        "receipt": str(output_receipt),
        "max_angular_error_degrees": max_error,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
