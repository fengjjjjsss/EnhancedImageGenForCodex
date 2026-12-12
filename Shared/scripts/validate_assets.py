"""Validate registries, profiles, approved references and image files."""
import argparse
from pathlib import Path
from asset_lib import ROOT, KINDS, identifier, registry, inside, load_yaml, profile_errors

def validate(root):
    errors = []
    for kind, folder in KINDS.items():
        try:
            registry_path, data = registry(root, kind)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        seen = set()
        for entry in data["assets"]:
            try:
                if not isinstance(entry, dict):
                    raise ValueError("registry entry must be a mapping")
                asset_id = identifier(entry.get("id"))
                if asset_id in seen:
                    raise ValueError(f"Duplicate ID: {kind}:{asset_id}")
                seen.add(asset_id)
                path = inside(root, entry.get("path"))
                expected = (registry_path.parent / asset_id / "profile.yaml").resolve()
                if path != expected:
                    raise ValueError(f"Noncanonical profile path for {kind}:{asset_id}")
                profile = load_yaml(path)
                if profile.get("id") != asset_id:
                    raise ValueError(f"Profile ID differs from registry: {path}")
                for error in profile_errors(root, kind, profile):
                    errors.append(f"{kind}:{asset_id}: {error}")
                if kind == "character" and isinstance(profile.get("default_style"), str):
                    _, styles = registry(root, "style")
                    if not any(isinstance(e, dict) and e.get("id") == profile["default_style"] for e in styles["assets"]):
                        errors.append(f"{kind}:{asset_id}: default_style is not registered: {profile['default_style']}")
            except (ValueError, OSError) as exc:
                errors.append(str(exc))
        for path in registry_path.parent.iterdir():
            if path.is_dir() and path.name != "_template" and path.name not in seen:
                errors.append(f"Unregistered asset directory: {path}")
    if (root / 'Shared/assets/structures').exists():
        from structure_assets import validate as validate_structures
        errors.extend(validate_structures(root))
    return errors

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    errors = validate(args.root.resolve())
    if errors:
        parser.exit(1, "\n".join("Error: " + error for error in errors) + "\n")
    print("Asset validation passed.")

if __name__ == "__main__":
    main()
