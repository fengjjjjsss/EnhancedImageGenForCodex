"""Register empty, model-independent assets without importing unapproved images."""
import argparse
import os
import shutil
import tempfile
from pathlib import Path
import yaml
from asset_lib import ROOT, KINDS, identifier, registry, load_yaml, write_yaml, profile_errors

def register(root, kind, asset_id, name):
    root = root.resolve()
    if kind not in KINDS:
        raise ValueError("Unsupported asset kind")
    parent = (root / "assets" / KINDS[kind]).resolve()
    if not parent.is_relative_to(root):
        raise ValueError("Asset directory escapes project")
    lock = parent / ".registry.lock"
    try:
        stream = lock.open("x", encoding="utf-8")
    except FileExistsError as exc:
        raise ValueError("Registry is locked by another registration; retry after it completes. Inspect stale locks after an interrupted process.") from exc
    try:
        with stream:
            stream.write(str(os.getpid()))
        return _register(root, kind, asset_id, name)
    finally:
        lock.unlink(missing_ok=True)

def _register(root, kind, asset_id, name):
    identifier(asset_id)
    if not name.strip():
        raise ValueError("name must not be empty")
    path, data = registry(root, kind)
    parent = path.parent
    destination = parent / asset_id
    if destination.exists() or any(isinstance(e, dict) and e.get("id") == asset_id for e in data["assets"]):
        raise ValueError(f"Asset ID already exists: {kind}:{asset_id}")
    profile = load_yaml(parent / "_template" / "profile.yaml")
    profile.update(id=asset_id, name=name, kind=kind)
    if profile.get("references"):
        raise ValueError("Template must not contain real references")
    errors = profile_errors(root, kind, profile)
    if errors:
        raise ValueError("Invalid template: " + "; ".join(errors))
    # Exclusive mkdir also prevents concurrent registrations from sharing a folder.
    destination.mkdir()
    temporary = None
    try:
        write_yaml(destination / "profile.yaml", profile)
        folders = ["references", "approved"]
        if kind == "character":
            folders += ["references/" + p for p in ["identity", "face", "full_body", "clothing", "expressions"]]
        for folder in folders:
            (destination / folder).mkdir(parents=True, exist_ok=True)
        (destination / "README.md").write_text("# " + name + "\n\nOnly add references explicitly approved by the user. Paths in profile.yaml are relative to project root.\n", encoding="utf-8")
        data["assets"].append({"id": asset_id, "path": (destination / "profile.yaml").relative_to(root).as_posix()})
        handle, temporary = tempfile.mkstemp(prefix="registry-", suffix=".tmp", dir=parent)
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            yaml.safe_dump(data, stream, allow_unicode=True, sort_keys=False)
        os.replace(temporary, path)
        temporary = None
    except Exception:
        shutil.rmtree(destination)
        raise
    finally:
        if temporary and Path(temporary).exists():
            Path(temporary).unlink()
    return destination

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=KINDS)
    parser.add_argument("id", help="Unique lowercase ID")
    parser.add_argument("--name", required=True)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        print(register(args.root.resolve(), args.kind, args.id, args.name))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")

if __name__ == "__main__":
    main()
