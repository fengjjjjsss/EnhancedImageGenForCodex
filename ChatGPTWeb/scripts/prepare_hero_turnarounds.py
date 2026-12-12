"""Prepare auditable registration turnaround bundles for all registered heroes.

This is route-specific reference organization. It never calls image generation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from PIL import Image, ImageOps
import yaml

ROOT = Path(__file__).resolve().parents[2]
SAFE_ID = re.compile(r"[a-z0-9_]+\Z")
SAFE_SUFFIX = re.compile(r"[a-z0-9_]+\Z")
BACKGROUND = (226, 226, 226)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inside(base: Path, value: str | Path) -> Path:
    path = Path(value)
    path = (base / path).resolve() if not path.is_absolute() else path.resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError(f"Path escapes project root: {value}")
    return path


def flatten(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "；".join(flatten(item) for item in value if item not in (None, "", [], {}))
    if isinstance(value, dict):
        return "；".join(f"{key}：{flatten(item)}" for key, item in value.items())
    return str(value).strip()


def ref_records(profile: dict, profile_path: Path | None = None) -> dict[str, dict]:
    records = {}
    groups = [profile.get("references", [])]
    groups.extend(item.get("references", []) for item in (profile.get("reference_sets") or {}).values())
    for group in groups:
        for ref in group:
            if isinstance(ref, dict) and ref.get("path"):
                records.setdefault(ref["path"], ref)
    if profile_path is not None:
        manifest_path = profile_path.with_name("image_manifest.yaml")
        if manifest_path.is_file():
            manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
            for ref in manifest.get("images", []):
                if not isinstance(ref, dict) or not ref.get("path"):
                    continue
                existing = records.get(ref["path"], {})
                records[ref["path"]] = {
                    **existing,
                    **ref,
                    "purpose": existing.get("purpose") or ref.get("purpose"),
                }
    return records


def selected_set(profile: dict, set_id: str | None) -> dict:
    if not set_id:
        return {}
    sets = profile.get("reference_sets") or {}
    if set_id not in sets:
        raise ValueError(f"Unknown reference set for {profile['id']}: {set_id}")
    return sets[set_id]


def composite_rgba(image: Image.Image) -> Image.Image:
    image = ImageOps.exif_transpose(image)
    if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (*BACKGROUND, 255))
        background.alpha_composite(rgba)
        return background.convert("RGB")
    return image.convert("RGB")


def resize_to(image: Image.Image, max_side: int) -> Image.Image:
    if max(image.size) <= max_side:
        return image.copy()
    scale = max_side / max(image.size)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS)


def process_image(source: Path, operation: str, crop=None, max_side=1600) -> tuple[Image.Image, dict]:
    with Image.open(source) as opened:
        source_size = list(opened.size)
        image = composite_rgba(opened)
    processing = {"operation": operation, "source_size": source_size}
    if operation == "full":
        pass
    elif operation == "head_crop":
        if not isinstance(crop, list) or len(crop) != 4 or any(not isinstance(x, (int, float)) for x in crop):
            raise ValueError("head_crop requires four normalized crop values")
        x0, y0, x1, y1 = crop
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError("Invalid normalized head crop")
        box = (
            round(image.width * x0),
            round(image.height * y0),
            round(image.width * x1),
            round(image.height * y1),
        )
        image = image.crop(box)
        processing["crop_normalized"] = crop
        processing["crop_pixels"] = list(box)
    else:
        raise ValueError(f"Unknown processing operation: {operation}")
    before_resize = list(image.size)
    image = resize_to(image, max_side)
    processing["size_before_resize"] = before_resize
    processing["output_size"] = list(image.size)
    processing["background_rgb"] = list(BACKGROUND)
    return image, processing


def archetype_text(archetype: str) -> tuple[str, str]:
    if archetype == "humanoid":
        return (
            "三列从左至右严格为：正面、角色自身左侧的90度纯侧面、180度背面。三个完整全身，"
            "同一角色、同一衣装、同一比例、同一自然站姿，头顶和鞋底水平对齐；无透视夸张，"
            "不要三分之四角度。双脚自然分开，肩颈放松，可见手臂略离躯干便于看清衣装，手指放松，"
            "无手持物。若角色有角、耳、尾、光环或背部身份结构，三面均须完整可辨；尾巴不得"
            "被画成第三条腿或衣摆。",
            "保持人形双臂双腿，不增加真实额外肢体；可选手持武器、场景、UI 和特效全部省略。",
        )
    if archetype == "hexapodal_dragon":
        return (
            "三列从左至右严格为：正面、主体自身左侧的90度纯侧面、180度正背面。三个完整全身，"
            "同一物种、同一甲片分区、同一比例、同一中性站立姿态，脚爪与头顶/角尖按列对齐；"
            "无透视夸张，不要三分之四角度。双翼统一保持半收展的参考姿态，三列展开角一致，"
            "不能遮住四条承重腿；长尾完整，不画成第七条腿。",
            "必须明确可数四条步行腿和一对独立双翼；翅膀不能替代前腿，尾巴只有一条。",
        )
    if archetype == "quadrupedal_leviathan":
        return (
            "三列从左至右严格为：正面、主体自身左侧的90度纯侧面、180度正背面。三个完整全身，"
            "同一物种、同一鳍片分区、同一比例、同一中性站立姿态，脚掌与头顶按列对齐；无透视夸张，"
            "不要三分之四角度。四条腿都落地且互不混淆，长尾完整，侧面清楚显示颈部、背鳍和尾部曲线。",
            "必须明确四条腿、无翅膀、单条长尾；鳍片不是翅膀，不增加额外肢体。",
        )
    raise ValueError(f"Unknown archetype: {archetype}")


def proportion_text(spec: dict) -> list[str]:
    if spec["archetype"] != "humanoid":
        return []
    return [
        "比例与体块审计（先锁定骨架，再穿服装）：",
        "- 以同一列从头顶最高点到鞋底最下缘作为总身高；正面、侧面、背面必须共享同一垂直标尺和同一骨架，"
        "背面不得因发型或衣摆遮挡而把腿画得更长。",
        "- 髋关节/裆部约在总身高中线（0.48–0.51），膝关节约在离地身高 0.27–0.29，踝关节约在 0.06–0.08，"
        "肩线约在 0.81–0.84，腰线约在 0.59–0.63；允许按已注册风格小幅调整，但不得把人整体拉成 8 头身以上。",
        "- 先确定髋、膝、踝三个关节，再叠加裤、袜、靴、裙和外衣。靴筒上沿、过膝袜口、裤脚、长外套下摆、"
        "高腰束带和裙摆都不是腿部起点，不能通过抬裆、缩短躯干或延长小腿制造额外腿长。",
        "- 上身衣物较长时保留真实腰胯位置；靴子/鞋帮较高时保留真实膝踝位置。被衣装遮住的关节只用保守轮廓补全，"
        "不得自行把服装下缘当作新的胯部或膝部。",
        f"- 本次比例说明：{spec.get('proportion_note') or flatten(spec.get('proportions')) or '严格遵守注册比例，不拉长腿身比。'}",
    ]


def build_prompt(root: Path, spec: dict, profile: dict, references: list[dict]) -> str:
    set_data = selected_set(profile, spec.get("reference_set"))
    overrides = set_data.get("visual_overrides") or {}
    clothing = overrides.get("clothing") or profile.get("clothing")
    accessories = overrides.get("accessories") or profile.get("accessories")
    columns, anatomy_rule = archetype_text(spec["archetype"])
    anatomy_rule = spec.get("anatomy_rule") or anatomy_rule
    identity_lines = [
        f"- 外观：{flatten(profile.get('appearance'))}",
        f"- 面部：{flatten(profile.get('face'))}",
        f"- 头发/头部：{flatten(profile.get('hair'))}",
        f"- 虹膜：{flatten(profile.get('iris_color'))}",
        f"- 比例：{flatten(profile.get('proportions'))}",
        f"- 固有色：{flatten(profile.get('palette'))}",
        f"- 不可变特征：{flatten(profile.get('immutable_traits'))}",
    ]
    outfit_lines = [
        f"- 本次衣装/形态：{spec['outfit']}",
        f"- 服装：{flatten(clothing) or '以主参考中的实际衣装为准，不自行加减服装层级。'}",
        f"- 装备：{flatten(accessories) or '不增加非身份必需装备。'}",
    ]
    reference_lines = [
        f"Image {ref['image_number']} [{ref['role']}]：{ref['purpose']}" for ref in references
    ]
    return "\n".join(
        [
            f"直接生成一张{spec['display_name']}的干净角色三视图设定参考，横向3:2。"
            f"用途是角色注册与后续身份、衣装/形态复用，不是插画展示，也不是新的服装或物种设计。",
            columns,
            *([spec["view_note"]] if spec.get("view_note") else []),
            "身份与衣装锁定：",
            *identity_lines,
            *outfit_lines,
            "结构约束：",
            f"- {anatomy_rule}",
            "- 以 Image 1 作为整体身份与主轮廓，以细节图核对面部和连接关系，以辅助图核对侧面、背面与结构；"
            "参考图只提供角色事实，不复制其原动作、相机、背景、画风、字样或排版。",
            "- 背面轮廓优先依据标记为 rear/back 的真实后视参考；没有后视参考的可见细节保持保守遮挡，"
            "不得新增纹章、扣件、裙层、翼膜分区或背部身份结构来填满画面。",
            *proportion_text(spec),
            f"- {spec['exclude']}",
            f"- 已知风险：{spec['known_risk']}",
            "表现规范：",
            "- 统一克制的二维角色设定稿画法，清晰轮廓、准确固有色、少量柔和体积阴影；"
            "纯浅灰背景、均匀中性柔光，无逆光、轮廓光、环境色染、景深、发光特效、强反光或照片材质。",
            "- 服装纹样必须清楚但不过度碎化；背面被头发、翼膜或披挂遮住的区域保持自然遮挡，"
            "不可见区域只作维持已有轮廓与连接所必需的保守补全，不添加新纹章、新服装层或新结构。",
            "- 不添加文字、水印、边框、标题、比例尺或额外小人物。只输出一张图，不输出解释。",
            "实际输入职责：",
            *reference_lines,
        ]
    ).strip()


def prepare_asset(root: Path, spec: dict, suffix: str = "") -> dict:
    subject_id = spec["subject_id"]
    if not SAFE_ID.fullmatch(subject_id):
        raise ValueError(f"Unsafe subject id: {subject_id}")
    if suffix and not SAFE_SUFFIX.fullmatch(suffix):
        raise ValueError(f"Unsafe run suffix: {suffix}")
    profile_path = inside(root, f"assets/characters/{subject_id}/profile.yaml")
    profile = yaml.safe_load(profile_path.read_text(encoding="utf-8"))
    records = ref_records(profile, profile_path)
    version_token = f"20261210_{suffix}" if suffix else "20261210"
    prepared_dir = inside(
        root,
        f"ChatGPTWeb/outputs/drafts/hero_registration_turnaround_{subject_id}_{version_token}_prepared",
    )
    prepared_dir.mkdir(parents=True, exist_ok=False)
    references = []
    processing_records = []
    source_items = [*spec["references"], *(spec.get("supplemental_references") or [])]
    for index, item in enumerate(source_items, 1):
        source_rel = item["source"]
        registered = records.get(source_rel)
        if registered is None and not item.get("supplemental"):
            raise ValueError(f"Reference is not registered for {subject_id}: {source_rel}")
        source = inside(root, source_rel)
        if not source.is_file():
            raise ValueError(f"Missing reference: {source_rel}")
        source_sha = digest(source)
        expected_sha = item.get("sha256") or (registered or {}).get("sha256")
        if expected_sha and expected_sha != source_sha:
            raise ValueError(f"Reference hash differs from registration: {source_rel}")
        image, processing = process_image(
            source, item["processing"], item.get("crop"), int(item.get("max_side", 1600))
        )
        filename = f"{index:02d}_{item['role']}.png"
        output = prepared_dir / filename
        image.save(output, "PNG", optimize=True)
        output_sha = digest(output)
        reference = {
            "image_number": index,
            "role": item["role"],
            "purpose": item["purpose"],
            "path": output.relative_to(root).as_posix(),
            "sha256": output_sha,
            "approved": False,
            "source_reference_id": (registered or {}).get("reference_id"),
            "source_path": source_rel,
            "source_sha256": source_sha,
            "source_origin": "route_supplement_candidate" if item.get("supplemental") else "registered_reference",
            "provenance": item.get("provenance") or (registered or {}).get("provenance"),
        }
        references.append(reference)
        processing_records.append(
            {
                **reference,
                "processing": processing,
                "output_dimensions": list(image.size),
            }
        )
    prompt = build_prompt(root, spec, profile, references)
    has_rear_reference = any(
        marker in ref["role"].lower() for ref in references for marker in ("rear", "back")
    )
    warnings = [
        "Generated side/back completion is not official design evidence.",
        "Generated views are not calibrated orthographic projections.",
        "No pose rig is claimed; task is source-reference visual normalization.",
    ]
    if spec["archetype"] == "humanoid" and not has_rear_reference:
        warnings.append("No real rear-view reference was supplied; rear details remain conservative completion.")
    review_checks = []
    if spec["archetype"] == "humanoid":
        review_checks = [
            "Head-top to sole height is identical in all three columns.",
            "Crotch/hip landmark stays near 0.48-0.51 of total height.",
            "Knees stay near 0.27-0.29 and ankles near 0.06-0.08 above the sole.",
            "Boot shafts, stockings, trousers, skirts and long coat hems do not move hip/knee/ankle landmarks.",
            "Rear silhouette follows a real rear-view reference when supplied.",
        ]
        review_checks.extend(spec.get("review_checks") or [])
    bundle = {
        "schema_version": 1,
        "mode": "registration_turnaround_visual_normalization",
        "subject_id": subject_id,
        "display_name": spec["display_name"],
        "archetype": spec["archetype"],
        "reference_set": spec.get("reference_set"),
        "outfit": spec["outfit"],
        "tool_arguments": {
            "prompt": prompt,
            "referenced_image_paths": [ref["path"] for ref in references],
            "transparent_background": False,
        },
        "references": references,
        "asset_versions": {f"character:{subject_id}": profile.get("version")},
        "review_checks": review_checks,
        "warnings": warnings,
        "candidate": True,
        "review_status": "Needs Review",
    }
    (prepared_dir / "reference_bundle.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (prepared_dir / "prompt.txt").write_text(prompt + "\n", encoding="utf-8")
    (prepared_dir / "source_processing.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "subject_id": subject_id,
                "profile_path": f"assets/characters/{subject_id}/profile.yaml",
                "profile_sha256": digest(profile_path),
                "references": processing_records,
                "proportion_policy": proportion_text(spec),
                "has_real_rear_reference": has_rear_reference,
                "note": "Rectangular crops and neutral-background compositing only; no generative editing or upscale.",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "subject_id": subject_id,
        "prepared_dir": prepared_dir.relative_to(root).as_posix(),
        "bundle": (prepared_dir / "reference_bundle.json").relative_to(root).as_posix(),
        "prompt": (prepared_dir / "prompt.txt").relative_to(root).as_posix(),
        "references": len(references),
        "run_hint": f"hero_registration_turnaround_{subject_id}_{version_token}",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("ChatGPTWeb/tasks/hero_turnaround_batch_20261210.yaml"),
    )
    parser.add_argument("--subject", action="append", help="Prepare only selected subject id(s)")
    parser.add_argument("--suffix", default="", help="Safe output/run suffix such as r2")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve()
        config_path = inside(root, args.config)
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if config.get("schema_version") != 1 or not isinstance(config.get("assets"), list):
            raise ValueError("Invalid turnaround batch configuration")
        wanted = set(args.subject or [])
        selected = [item for item in config["assets"] if not wanted or item["subject_id"] in wanted]
        if wanted and {item["subject_id"] for item in selected} != wanted:
            raise ValueError("Unknown --subject value")
        results = [prepare_asset(root, item, args.suffix) for item in selected]
        print(json.dumps({"prepared": results, "generation": "not_called"}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
        print(f"prepare_hero_turnarounds: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
