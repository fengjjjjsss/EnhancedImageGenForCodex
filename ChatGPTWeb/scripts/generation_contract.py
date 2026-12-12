"""Resolve reusable anatomy, costume and user-feedback constraints for rendering."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yaml


CONFIG_PATH = "ChatGPTWeb/assets/hero_generation_contracts.yaml"
SAFE_ID = re.compile(r"[a-z0-9_]+\Z")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected a YAML object: {path}")
    return data


def _registered_subjects(root: Path) -> dict[str, str]:
    registry = _load_yaml(root / "assets/characters/registry.yaml")
    assets = registry.get("assets")
    if not isinstance(assets, list):
        raise ValueError("Character registry requires an assets list")
    return {
        item["id"]: item["path"]
        for item in assets
        if isinstance(item, dict) and item.get("id") and item.get("path")
    }


def _rig_assignment(root: Path, subject_id: str) -> tuple[dict, dict]:
    catalog = _load_yaml(root / "Shared/assets/rigs/hero_body_types.yaml")
    assignments = catalog.get("subjects") or {}
    body_types = catalog.get("body_types") or {}
    assignment = assignments.get(subject_id)
    if not isinstance(assignment, dict):
        raise ValueError(f"{subject_id}: no Hero rig assignment")
    body_type_id = assignment.get("body_type")
    body = body_types.get(body_type_id)
    if not isinstance(body, dict):
        raise ValueError(f"{subject_id}: unknown body type {body_type_id}")
    return assignment, body


def load_config(root: str | Path) -> dict:
    root = Path(root).resolve()
    path = root / CONFIG_PATH
    data = _load_yaml(path)
    if data.get("schema_version") != 1:
        raise ValueError("Hero generation contracts require schema_version 1")
    if not isinstance(data.get("subjects"), dict):
        raise ValueError("Hero generation contracts require a subjects mapping")
    return data


def validate_config(root: str | Path) -> list[str]:
    root = Path(root).resolve()
    errors: list[str] = []
    try:
        config = load_config(root)
        registered = _registered_subjects(root)
        extras = set(config["subjects"]) - set(registered)
        if extras:
            errors.append("Contracts reference unregistered subjects: " + ", ".join(sorted(extras)))
        for subject_id, item in config["subjects"].items():
            if not SAFE_ID.fullmatch(subject_id):
                errors.append(f"{subject_id}: unsafe subject id")
                continue
            if not isinstance(item, dict):
                errors.append(f"{subject_id}: contract must be a mapping")
                continue
            for field in ("prompt_constraints", "review_regions"):
                value = item.get(field)
                if not isinstance(value, list) or not all(
                    isinstance(entry, str) and entry.strip() for entry in value
                ):
                    errors.append(f"{subject_id}: {field} must be a non-empty string list")
            for drift in item.get("known_feedback") or []:
                if not isinstance(drift, dict):
                    errors.append(f"{subject_id}: known_feedback entries must be mappings")
                    continue
                for field in ("issue_id", "status", "observation", "guard", "evidence"):
                    if not isinstance(drift.get(field), str) or not drift[field].strip():
                        errors.append(f"{subject_id}: known_feedback missing {field}")
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        errors.append(str(exc))
    return errors


def _counts(profile: dict, assignment: dict) -> tuple[int | None, int | None, int | None]:
    anatomy = profile.get("anatomy") or {}
    topology = anatomy.get("body_plan", anatomy.get("type"))
    disabled = set(assignment.get("disabled_limbs") or [])
    if topology == "humanoid":
        arms = 2 - (1 if "right_arm" in disabled else 0)
        return arms, anatomy.get("locomotor_legs", 2), anatomy.get("tail_count", 0)
    return None, anatomy.get("locomotor_legs"), anatomy.get("tail_count")


def _anatomy_prompt(profile: dict, assignment: dict, body: dict) -> list[str]:
    anatomy = profile.get("anatomy") or {}
    topology = anatomy.get("body_plan", anatomy.get("type"))
    arms, legs, tails = _counts(profile, assignment)
    disabled = set(assignment.get("disabled_limbs") or [])
    if topology == "humanoid":
        complete_hands = arms
        arm_rule = "只有一条完整手臂；另一侧必须是空袖，不得补出上臂、前臂或手" if arms == 1 else "恰好两条手臂"
        return [
            (
                f"解剖硬锁：{arm_rule}，恰好两条腿；"
                f"{complete_hands}只完整手，每只完整手恰好五根手指且只有一个拇指；"
                "不得出现第三只手、第六指、分叉手指或把衣摆画成手臂。"
            ),
            (
                "关节硬锁：肩—肘—腕、髋—膝—踝连续且方向一致；"
                "前伸腿的膝关节不能反折，大臂与前臂不得交换长度或连接关系。"
            ),
        ]
    wings = anatomy.get("wings")
    leg_count = legs if isinstance(legs, int) else anatomy.get("locomotor_legs")
    tail_count = tails if isinstance(tails, int) else anatomy.get("tail_count")
    if topology == "hexapodal_dragon":
        lines = [
            (
                f"解剖硬锁：恰好{leg_count}条步行腿、{wings}片独立翼、{tail_count}条尾；"
                "翼根、肩、髋、尾根分别连接，翼不能替代前腿，尾巴不能当作后肢。"
            ),
            "四肢计数必须遮挡后仍可由关键关节和落点逐条追溯；不得出现第五腿、额外尾或分叉后肢。",
        ]
        core = set(body.get("core_features") or [])
        if "short_low_forelimbs" in core:
            lines.append(
                "黑龙比例硬锁：前肢短而低，明显短于后肢和翼指；前腕不得抬起成接近后肢长度的支柱，"
                "也不得把翼骨解释为前肢。"
            )
        return lines
    if topology == "quadrupedal_leviathan":
        return [
            (
                f"解剖硬锁：恰好{leg_count}条短腿、没有翅膀、恰好{tail_count}条尾；"
                "鳍片和水滴不是翼或额外附肢。"
            ),
            (
                "泡狐龙比例硬锁：前肢与后肢之间躯干紧凑，腿保持短腿海龙结构，"
                "头部中等大小且可辨，颈部长度适中；不得画成长后腿或过长颈部。"
            ),
        ]
    return ["解剖硬锁：严格服从已注册的肢体、翼和尾数量。"]


def resolve_contract(root: str | Path, subject_id: str) -> dict:
    root = Path(root).resolve()
    config = load_config(root)
    registered = _registered_subjects(root)
    if subject_id not in registered:
        raise ValueError(f"Unregistered subject: {subject_id}")
    profile_path = root / registered[subject_id]
    profile = _load_yaml(profile_path)
    assignment, body = _rig_assignment(root, subject_id)
    override = config["subjects"].get(subject_id, {})
    topology = (profile.get("anatomy") or {}).get("body_plan") or body.get("topology")
    prompt_lines = [
        *_anatomy_prompt(profile, assignment, body),
        *override.get("prompt_constraints", []),
    ]
    if topology == "humanoid":
        topology_regions = [
            "整体肢体计数",
            "双手五指与腕肘关系",
            "双腿髋膝踝方向",
            "服装轮廓与身体边界",
        ]
    elif topology == "hexapodal_dragon":
        topology_regions = [
            "四条步行腿与逐侧髋膝踝",
            "两翼、翼指与躯干连接",
            "单尾和背部结构",
            "物种头颈与前后肢比例",
        ]
    elif topology == "quadrupedal_leviathan":
        topology_regions = [
            "四条短腿与关节方向",
            "无翼、单尾和鳍片分离",
            "紧凑躯干与头颈比例",
        ]
    else:
        topology_regions = ["整体肢体计数", "物种比例与附肢连接"]
    review_regions = list(dict.fromkeys([
        *topology_regions,
        *override.get("review_regions", []),
    ]))
    known_feedback = override.get("known_feedback", [])
    return {
        "schema_version": 1,
        "contract_version": config.get("version"),
        "subject_id": subject_id,
        "subject_name": profile.get("name", subject_id),
        "topology": topology,
        "body_type_id": assignment.get("body_type"),
        "disabled_limbs": assignment.get("disabled_limbs", []),
        "prompt_constraints": prompt_lines,
        "review_regions": review_regions,
        "known_feedback": known_feedback,
        "config_path": CONFIG_PATH,
        "config_sha256": _digest(root / CONFIG_PATH),
        "profile_path": registered[subject_id],
        "profile_sha256": _digest(profile_path),
        "rig_catalog_path": "Shared/assets/rigs/hero_body_types.yaml",
        "rig_catalog_sha256": _digest(root / "Shared/assets/rigs/hero_body_types.yaml"),
    }


def render_prompt_block(
    contract: dict,
    *,
    pose_specific: bool,
    back_reference_supplied: bool,
) -> str:
    lines = ["生成前质量硬锁（优先于美术发挥）：", *[f"- {line}" for line in contract["prompt_constraints"]]]
    drift_lines = [
        f"- 防复发[{item['issue_id']}]：{item['guard']}"
        for item in contract.get("known_feedback", [])
    ]
    if drift_lines:
        lines.extend(["本次涉及的用户历史反馈：", *drift_lines])
    if pose_specific:
        lines.append("- 姿势控制：使用本次动作专用结构参考；动作方向、关节投影和构图按该参考保持。")
    else:
        lines.append(
            "- 姿势控制：结构图中的骨架是中性检查姿态，不是本次动作姿态锁定。"
            "网页只继承骨长、附肢数量和骨链拓扑；本次动作按文字独立完成，不复制中性站姿。"
        )
    if back_reference_supplied:
        lines.append("- 背面服装：使用独立背面裁片核对衣摆、披风、开衩和背部结构，风只改变已有衣物方向。")
    lines.append(
        "- 服装边界：不得新增参考中不存在的飘带、衣摆层、翅膀状外套、背部挂件或重复布片；"
        "强风不能增加衣料面积、层数或独立片数。"
    )
    lines.append(
        "- 生成后检查：" + "、".join(contract["review_regions"]) + "；任一硬锁失败即保持候选，不晋升。"
    )
    return "\n".join(lines)
