"""Inspect observable local prerequisites, without calling a model or reading secrets."""
import argparse
import importlib.metadata
import json
import platform
from pathlib import Path
import sys


REQUIRED_DIRECTORIES = ("assets/characters", "assets/styles", "assets/poses", "workflows", "templates", "scripts", "docs", "tests/cases", "tests/results", "outputs/drafts", "outputs/approved", "outputs/records")


def inspect_environment(root):
    dependencies = {}
    for distribution in ("Pillow", "PyYAML"):
        try:
            dependencies[distribution] = {"available": True, "version": importlib.metadata.version(distribution)}
        except importlib.metadata.PackageNotFoundError:
            dependencies[distribution] = {"available": False, "version": None}
    directories = {name: (root / name).is_dir() for name in REQUIRED_DIRECTORIES}
    skill_path = root / ".agents/skills/enhanced-imagegen/SKILL.md"
    skill = {"path": str(skill_path), "file_exists": skill_path.is_file(), "session_discovery": "not_verified_by_script", "note": "文件存在不证明当前会话已发现或加载 Skill；需由 Codex 会话验证。"}
    return {"python": {"version": platform.python_version(), "executable": sys.executable}, "platform": platform.platform(), "project_root": str(root), "dependencies": dependencies, "directories": directories, "skill": skill, "imagegen": {"status": "requires_session_verification", "note": "脚本无法检测内置 ImageGen 工具、调用权限或生成成功；仅 Codex 会话可核实，不读取 API 密钥。"}, "ok": all(item["available"] for item in dependencies.values()) and all(directories.values()) and skill["file_exists"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, help="另存 JSON；已存在则拒绝覆盖")
    args = parser.parse_args(argv)
    result = inspect_environment(args.root.resolve())
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    try:
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(payload + "\n")
        print(payload)
        return 0 if result["ok"] else 1
    except OSError as error:
        print(f"错误: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
