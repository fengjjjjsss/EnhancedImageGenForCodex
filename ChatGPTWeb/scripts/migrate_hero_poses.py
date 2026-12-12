"""Rebuild legacy showcase FK shots on registered rigs in a fresh draft directory."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import yaml

from audit_pose_references import ROOT, digest, inside, relative

sys.path.insert(0, str(ROOT / "Shared/scripts"))
import hero_rig_library


def motion_intent(source):
    """Only explicit FK can be converted losslessly without interpreting IK controls."""
    if source.get("schema_version") == 2:
        return source
    if source.get("schema_version") != 1 or not source.get("bones"):
        raise ValueError("Expected a nonempty legacy FK pose")
    unknown = set(source) - {"schema_version", "bones", "locations", "use_limb_ik", "chain_validation", "note"}
    locations = source.get("locations", {})
    if unknown or source.get("use_limb_ik") is not False or set(locations) - {"root"}:
        raise ValueError("Cannot safely migrate IK, non-root translation or unknown pose fields")
    result = {"schema_version": 2, "rotations": source["bones"]}
    if "root" in locations:
        result["root_translation"] = locations["root"]
    if "chain_validation" in source:
        result["chain_validation"] = source["chain_validation"]
    if "note" in source:
        result["semantic"] = source["note"]
    return result


def write_json(path, document):
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def invoke(script, *args):
    run = subprocess.run([sys.executable, str(ROOT / script), *map(str, args)], cwd=ROOT,
                         env={**os.environ, "PYTHONUTF8": "1"}, encoding="utf-8", capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.strip() or run.stdout.strip() or f"{script} failed")
    return json.loads(run.stdout)


def resample_chain(rotations, names, end):
    """Redistribute a contiguous angular increment profile across the complete chain."""
    old = [n for n in names if n in rotations]
    if not old or len(old) == len(names):
        return None
    if len(old) < 2 or old != names[:len(old)] or end not in rotations:
        raise ValueError('Need a contiguous source chain and explicit ' + end)
    source = [rotations[n] for n in old]
    # Integrate the piecewise-constant XYZ angular density over each target interval.
    for j, name in enumerate(names):
        lo, hi = j * len(old) / len(names), (j + 1) * len(old) / len(names)
        rotations[name] = [sum(v[k] * max(0, min(hi, i+1) - max(lo, i))
                               for i, v in enumerate(source)) for k in range(3)]
    return {'source': dict(zip(old, source)), 'target': {n: rotations[n] for n in names}}


def rebuild(shot, directory, blender, resample=False):
    old = {key: inside(ROOT, shot[key]) for key in ("pose_source", "pose_reference", "pose_receipt")}
    receipt = json.loads(old["pose_receipt"].read_text(encoding="utf-8"))
    if (inside(ROOT, receipt["output"]) != old["pose_reference"]
            or receipt["output_sha256"] != digest(old["pose_reference"])):
        raise ValueError("Legacy render receipt mismatch")
    intent = motion_intent(json.loads(old["pose_source"].read_text(encoding="utf-8")))
    remap = {}
    if resample and 'rotations' in intent:
        subject = hero_rig_library.resolve_subject(ROOT, shot['subject_id'])
        spec = inside(ROOT, subject['built']['spec_path'])
        if digest(spec) != subject['built']['spec_sha256']:
            raise ValueError('Stale Hero rig spec')
        data = json.loads(spec.read_text(encoding='utf-8'))
        if data.get('species_id'):
            for key, end in [('neck', 'head'), ('spine', 'chest')]:
                names = sorted(b['name'] for b in data['bones'] if b['name'].startswith(key + '.'))
                result = resample_chain(intent['rotations'], names, end)
                if result:
                    remap[key] = result
    directory.mkdir()
    source = directory / "motion.json"
    write_json(source, intent)
    instance = hero_rig_library.instantiate_subject(
        ROOT, shot["subject_id"], directory / "action.blend", pose=intent, blender=blender)
    camera, target = receipt["camera_position"], receipt["target"]
    render = invoke("Shared/scripts/render_pose_structure.py",
                    "--blend", instance["output"], "--output", relative(ROOT, directory / "action.png"),
                    "--id", shot["run"], "--camera-position", *camera, "--target", *target,
                    "--resolution", receipt["resolution"], "--resolution-y", receipt.get("resolution_y") or receipt["resolution"],
                    "--continuous-envelope", "--envelope-framing", receipt.get("envelope_framing", "full"),
                    *(["--blender", blender] if blender else []))
    record = {"ordinal": shot["ordinal"], "subject_id": shot["subject_id"],
              "legacy": {key: {"path": relative(ROOT, path), "sha256": digest(path)} for key, path in old.items()},
              "camera_changed": (camera, target) != (shot["camera"], shot["target"]),
              "instance": instance, "render": render, "motion_sha256": digest(source)}
    shot.update(pose_source=relative(ROOT, source), pose_reference=render["output"], pose_receipt=render["receipt"],
                camera=camera, target=target, pose_specific_required=True,
                body_envelope_required=True, continuous_envelope_required=True)
    record["chain_resampling"] = remap
    return record


def migrate(plan_path, output, blender=None, resample=False):
    plan_path, output = inside(ROOT, plan_path), inside(ROOT, output)
    if output.parent != (ROOT / "ChatGPTWeb/outputs/drafts").resolve():
        raise ValueError("Use a new direct child of ChatGPTWeb/outputs/drafts")
    plan = yaml.safe_load(plan_path.read_text(encoding="utf-8"))
    if plan.get("schema_version") != 1 or not plan.get("shots"):
        raise ValueError("Expected a showcase plan")
    ordinals = [shot["ordinal"] for shot in plan["shots"]]
    if any(type(i) is not int or i < 1 for i in ordinals) or len(set(ordinals)) != len(ordinals):
        raise ValueError("Expected unique positive shot ordinals")
    output.mkdir(parents=True, exist_ok=False)
    plan.update(batch_id=output.name + "_batch", run_prefix=output.name)
    report = {"schema_version": 1, "source_plan": relative(ROOT, plan_path), "source_sha256": digest(plan_path),
              "review_status": "candidate / Needs Review", "records": [], "errors": [], "validated": 0}
    for shot in plan["shots"]:
        if not any(shot.get(key) for key in ("pose_reference", "pose_source", "pose_receipt", "pose_specific_required")):
            continue
        try:
            report["records"].append(rebuild(shot, output / f"shot_{shot['ordinal']:02d}", blender, resample))
        except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError) as error:
            report["errors"].append({"ordinal": shot["ordinal"], "error": str(error)})
        write_json(output / "manifest.json", report)
    if not report["errors"]:
        candidate = output / "showcase.yaml"
        candidate.write_text(yaml.safe_dump(plan, allow_unicode=True, sort_keys=False), encoding="utf-8")
        try:
            validation = invoke("ChatGPTWeb/scripts/prepare_hero_showcase.py", "--plan", relative(ROOT, candidate),
                                "--validate-only")
            write_json(output / "validation.json", validation)
            if validation["validated"] != len(ordinals):
                raise ValueError("Incomplete showcase validation")
            report.update(plan=relative(ROOT, candidate), plan_sha256=digest(candidate), validated=len(ordinals))
        except (ValueError, KeyError, OSError) as error:
            report["errors"].append({"error": str(error)})
    write_json(output / "manifest.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--output", required=True, help="Fresh directory under ChatGPTWeb/outputs/drafts")
    parser.add_argument("--blender")
    parser.add_argument("--resample-chains", action="store_true",
                        help="Rebuild incomplete contiguous creature chains as new candidate motion")
    args = parser.parse_args()
    report = migrate(args.plan, args.output, args.blender, args.resample_chains)
    print(json.dumps({"migrated": len(report["records"]), "validated": report["validated"],
                      "errors": report["errors"], "plan": report.get("plan")}, ensure_ascii=False))
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
