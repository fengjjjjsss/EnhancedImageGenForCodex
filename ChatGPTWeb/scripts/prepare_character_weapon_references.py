"""Prepare character-bound, weapon-only visual reference bundles.

Weapons are intentionally not registered as standalone assets. This script
binds each reference bundle to an existing character and never calls generation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

import yaml

from prepare_hero_turnarounds import digest, inside, process_image

ROOT = Path(__file__).resolve().parents[2]
SAFE_ID = re.compile(r"[a-z0-9_]+\Z")


def build_prompt(spec: dict, references: list[dict]) -> str:
    reference_lines = [
        f"Image {ref['image_number']} [{ref['role']}]：{ref['purpose']}"
        for ref in references
    ]
    return "\n".join(
        [
            f"直接生成一张仅展示武器的干净参考图：{spec['display_name']}人物绑定的"
            f"「{spec['weapon_name']}」。横向3:2，单图内分栏展示同一件武器的完整造型，"
            "用途是后续角色插画、姿势和构图时核对武器事实；不是角色立绘、商品展示或新武器设计。",
            "版式与视角：",
            "- 同一张浅灰背景图内安排四个无边框视图：1个大型彩色三分之四英雄视角，"
            "左、右各一个严格正交侧视，1个顶视或必要的背侧机构视图。四个视图保持同一比例、"
            "同一配色、同一零件数量与连接关系。",
            "- 武器完整轮廓必须全部入画，不被裁切；复杂长武器可以横向跨栏，但不能缩成不可辨的小图。",
            "- 不画角色身体、服装、脸部、手或场景。只有理解握持关系所必需时，可画一只中性灰手部剪影，"
            "且不得成为主体。",
            *[f"- {item}" for item in spec.get("view_notes", [])],
            "武器锁定：",
            f"- 武器类型：{spec['weapon_type']}",
            f"- 外观事实：{spec['appearance']}",
            *[f"- {item}" for item in spec.get("features", [])],
            "结构与一致性：",
            "- 以 Image 1 为主轮廓，其余图片只核对枪口、刃形、伞骨、握柄、护手、挂点、机构、"
            "材质和固有色；参考图中的角色、动作、背景、文字、UI、特效和排版全部忽略。",
            "- 相同部件的数量必须一致。不要把成对武器误合成单件，也不要把单件武器重复成一对。",
            "- 不把光晕、火焰、源石技艺、尾迹或动态残影当成实体部件；实体机构与特效必须分开理解。",
            "- 不用对称化补齐未知的背面机构；被遮挡处仅按现有轮廓作保守补全，不新增纹饰、刻字或功能结构。",
            f"- 特别排除：{spec['exclude']}",
            "表现规范：",
            "- 克制、清晰的二维工业设定图或武器设定稿画法；干净轮廓、准确固有色、少量柔和体积阴影，"
            "金属、漆面、皮革、布料或发光部分材质区分明确。",
            "- 纯浅灰背景、均匀中性柔光，无环境色、逆光、景深、强反光、噪点和照片景深。",
            "- 不添加文字、水印、边框、标题、尺寸标尺、品牌标志或额外小物件。只输出一张图，不输出解释。",
            f"- 已知风险：{spec['known_risk']}",
            "实际输入职责：",
            *reference_lines,
        ]
    ).strip()


def build_cutout_prompt(spec: dict, references: list[dict]) -> str:
    reference_lines = [
        f"Image {ref['image_number']} [{ref['role']}]：{ref['purpose']}"
        for ref in references
    ]
    cutout_name = spec.get("cutout_name") or spec["weapon_name"]
    cutout_description = spec.get("cutout_description") or spec["appearance"]
    details = spec.get("cutout_details") or []
    return "\n".join(
        [
            f"生成一张游戏道具抠图参考：从参考原画中完整抠出{spec['display_name']}的"
            f"「{cutout_name}」。这是完全虚构、非功能性的游戏美术道具，仅用于角色插画参考；"
            "不是现实器械，不展示使用方法、操作方式或现实功能。",
            "输出要求：",
            f"- 画布为横向3:2，浅灰色纯背景，画面中只出现这一件（或这组原本成套的）道具，"
            "居中、完整、清晰。",
            "- 只保留一个最清楚的彩色主视图，不排多视图，不画左右镜像，不生成第二款变体。"
            "所有可见零件都必须属于同一件原版设计。",
            "- 尽量逐像素式保持原图中的轮廓、长度比例、部件数量、连接方式、固有色、材质和装饰细节；"
            "不要重新设计，不要合并不同立绘中的版本。",
            "- 将人物、手、服装、场景、背景、文字、UI和特效全部去除；若人物手部遮住道具边缘，"
            "只对被遮挡的小范围做保守补全，不添加新结构。",
            *[f"- {item}" for item in details],
            "道具事实：",
            f"- 游戏道具名称：{cutout_name}",
            f"- 外观：{cutout_description}",
            "表现规范：",
            "- 清晰干净的二维游戏道具设定稿画法，轮廓完整，少量柔和体积阴影；金属、漆面、"
            "布料、透明膜面与发光部件材质区分明确。",
            "- 均匀中性柔光，无场景、环境色、逆光、景深、动态姿势、强反光和夸张战斗特效。",
            "- 不添加标题、标签、水印、边框、比例尺或额外小物件。只输出一张图，不输出解释。",
            "实际输入职责：",
            *reference_lines,
        ]
    ).strip()


def prepare_asset(root: Path, spec: dict, suffix: str, prompt_mode: str) -> dict:
    subject_id = spec["subject_id"]
    if not SAFE_ID.fullmatch(subject_id):
        raise ValueError(f"Unsafe subject id: {subject_id}")
    attachment_id = spec.get("attachment_id") or subject_id
    if not SAFE_ID.fullmatch(attachment_id):
        raise ValueError(f"Unsafe attachment id: {attachment_id}")
    run_stem = f"character_weapon_reference_{attachment_id}_{suffix}"
    prepared_dir = inside(root, f"ChatGPTWeb/outputs/drafts/{run_stem}_prepared")
    prepared_dir.mkdir(parents=True, exist_ok=False)
    references = []
    processing_records = []
    for index, item in enumerate(spec["references"], 1):
        source = inside(root, item["source"])
        if not source.is_file():
            raise ValueError(f"Missing weapon source: {item['source']}")
        source_sha = digest(source)
        image, processing = process_image(source, "full", max_side=int(item.get("max_side", 1600)))
        filename = f"{index:02d}_{item['role']}.png"
        output = prepared_dir / filename
        image.save(output, "PNG", optimize=True)
        reference = {
            "image_number": index,
            "role": item["role"],
            "purpose": item["purpose"],
            "path": output.relative_to(root).as_posix(),
            "sha256": digest(output),
            "approved": False,
            "source_path": item["source"],
            "source_sha256": source_sha,
            "source_origin": item.get("source_origin") or "official_or_game_reference",
            "source_url": item.get("source_url"),
            "provenance": item.get("provenance"),
        }
        references.append(reference)
        processing_records.append(
            {
                **reference,
                "processing": processing,
                "output_dimensions": list(image.size),
            }
        )
    prompt = (
        build_cutout_prompt(spec, references)
        if prompt_mode == "cutout"
        else build_prompt(spec, references)
    )
    bundle = {
        "schema_version": 1,
        "mode": "character_bound_weapon_reference",
        "subject_id": subject_id,
        "attachment_id": attachment_id,
        "display_name": spec["display_name"],
        "weapon_name": spec["weapon_name"],
        "weapon_type": spec["weapon_type"],
        "prompt_mode": prompt_mode,
        "binding_scope": "attached_to_character_only_no_weapon_asset_registration",
        "tool_arguments": {
            "prompt": prompt,
            "referenced_image_paths": [ref["path"] for ref in references],
            "transparent_background": False,
        },
        "references": references,
        "asset_versions": {f"character:{subject_id}": spec.get("character_version")},
        "warnings": [
            "Weapon sheets are visual normalization references, not calibrated orthographic engineering drawings.",
            "No standalone weapon asset or identity anchor is registered.",
            "Generated details outside the visible source evidence remain conservative inference.",
        ],
        "review_checks": [
            "Weapon silhouette, scale segments and part count match the official or game-model references.",
            "No character body, costume, scene or unrelated effects remain.",
            "The sheet does not merge alternate weapon variants or invent additional components.",
            "Colors and material boundaries remain consistent across all views.",
        ],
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
                "weapon_name": spec["weapon_name"],
                "binding_scope": "attached_to_character_only_no_weapon_asset_registration",
                "references": processing_records,
                "note": "Neutral-background compositing and deterministic resizing only; no generative editing.",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "subject_id": subject_id,
        "attachment_id": attachment_id,
        "weapon_name": spec["weapon_name"],
        "prepared_dir": prepared_dir.relative_to(root).as_posix(),
        "bundle": (prepared_dir / "reference_bundle.json").relative_to(root).as_posix(),
        "prompt": (prepared_dir / "prompt.txt").relative_to(root).as_posix(),
        "references": len(references),
        "run_hint": run_stem,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("ChatGPTWeb/tasks/hero_weapon_references_20261210.yaml"),
    )
    parser.add_argument("--subject", action="append", help="Prepare only selected subject id(s)")
    parser.add_argument("--attachment", action="append", help="Prepare only selected attachment id(s)")
    parser.add_argument("--suffix", default="20261210", help="Safe output/run suffix")
    parser.add_argument(
        "--prompt-mode",
        choices=("cutout", "multi_view"),
        default="cutout",
        help="Use a single exact game-prop cutout prompt or the legacy multi-view prompt",
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve()
        config_path = inside(root, args.config)
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if config.get("schema_version") != 1 or not isinstance(config.get("assets"), list):
            raise ValueError("Invalid character weapon reference configuration")
        wanted = set(args.subject or [])
        wanted_attachments = set(args.attachment or [])
        selected = [
            item
            for item in config["assets"]
            if (not wanted or item["subject_id"] in wanted)
            and (
                not wanted_attachments
                or item.get("attachment_id", item["subject_id"]) in wanted_attachments
            )
        ]
        if wanted and {item["subject_id"] for item in selected} != wanted:
            raise ValueError("Unknown --subject value")
        if wanted_attachments and {
            item.get("attachment_id", item["subject_id"]) for item in selected
        } != wanted_attachments:
            raise ValueError("Unknown --attachment value")
        results = [prepare_asset(root, item, args.suffix, args.prompt_mode) for item in selected]
        print(json.dumps({"prepared": results, "generation": "not_called"}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
        print(f"prepare_character_weapon_references: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
