"""Export cached structure PNGs in one background Blender process."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
DRAFTS = ROOT / "ChatGPTWeb/outputs/drafts"
BLENDER = "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def project_path(value, base):
    if not isinstance(value, str) or Path(value).anchor or ":" in value:
        raise ValueError(f"Expected project-relative path: {value}")
    path = (ROOT / value).resolve()
    if not path.is_relative_to(base.resolve()) or path == base.resolve():
        raise ValueError(f"Path outside {base}: {value}")
    return path


def plan(config, blender):
    if set(config) != {"output", "shots"} or not isinstance(config["shots"], list) or not config["shots"]:
        raise ValueError("Expected output and nonempty shots array")
    if DRAFTS.resolve() != DRAFTS:
        raise ValueError(f"Redirected drafts directory: {DRAFTS}")
    output = project_path(config["output"], DRAFTS)
    stat = blender.stat()
    runtime = [str(blender), stat.st_size, stat.st_mtime_ns, digest(Path(__file__))]
    jobs, sources, ids = [], {}, set()
    for shot in config["shots"]:
        if set(shot) - {"id", "blend", "scene", "camera", "frame", "resolution", "xray", "dependencies"}:
            raise ValueError(f"Unknown shot fields: {shot}")
        name = shot["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name) or name.lower() in ids:
            raise ValueError(f"Invalid or duplicate shot id: {name}")
        ids.add(name.lower())
        size = shot["resolution"]
        if not isinstance(size, list) or len(size) != 2 or not all(type(v) is int and 4 <= v <= 65536 for v in size):
            raise ValueError(f"{name}: invalid resolution")
        if type(shot["frame"]) is not int or type(shot.get("xray", False)) is not bool:
            raise ValueError(f"{name}: invalid frame or xray")
        for key in ("camera", "scene"):
            if key in shot and (not isinstance(shot[key], str) or not shot[key]):
                raise ValueError(f"{name}: invalid {key}")
        blend = project_path(shot["blend"], ROOT)
        if blend.suffix.lower() != ".blend" or not isinstance(shot.get("dependencies", []), list):
            raise ValueError(f"{name}: invalid blend or dependencies")
        hashes = {}
        for value in [shot["blend"], *shot.get("dependencies", [])]:
            path = project_path(value, ROOT)
            if path not in sources:
                sources[path] = digest(path)
            hashes[value] = sources[path]
        spec = dict(shot=shot, hashes=hashes, runtime=runtime)
        key = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
        folder = output / f"{name}-{key[:24]}"
        png = folder / "render.png"
        if folder.is_symlink() or folder.resolve() != folder:
            raise ValueError(f"Unexpected output link: {folder}")
        cached = folder.exists()
        if cached:
            manifest = folder / "manifest.json"
            if not manifest.is_file() or not png.is_file() or manifest.is_symlink() or png.is_symlink():
                raise FileExistsError(f"Unmanaged directory: {folder}")
            if json.loads(manifest.read_text("utf-8")) != dict(spec, sha256=digest(png)):
                raise FileExistsError(f"Modified output, preserving: {folder}")
        jobs.append(dict(spec=spec, source=str(blend), folder=str(folder), cached=cached))
    return output, jobs


def render(job, scene, default_camera):
    import bpy
    shot = job["spec"]["shot"]
    scene.frame_set(shot["frame"])
    camera = scene.objects.get(shot["camera"]) if "camera" in shot else default_camera
    if not camera or camera.type != "CAMERA":
        raise ValueError(f"{shot['id']}: missing camera")
    scene.camera = camera
    scene.display.shading.show_xray = shot.get("xray", False)
    settings = scene.render
    settings.resolution_x, settings.resolution_y = shot["resolution"]
    settings.resolution_percentage = 100
    settings.use_border = settings.use_multiview = False
    settings.use_compositing = settings.use_sequencer = False
    settings.image_settings.file_format = "PNG"
    settings.filepath = job["target"]
    if "FINISHED" not in bpy.ops.render.render(scene=scene.name, write_still=True):
        raise RuntimeError(f"{shot['id']}: render cancelled")


def worker():
    import bpy
    jobs = json.loads(Path(sys.argv[-1]).read_text("utf-8"))
    current = None
    for job in sorted(jobs, key=lambda item: item["source"]):
        if current != job["source"]:
            current = job["source"]
            if "FINISHED" not in bpy.ops.wm.open_mainfile(filepath=current, load_ui=False, use_scripts=False):
                raise RuntimeError(f"Cannot open {current}")
            active = bpy.context.scene.name
            cameras = {s.name: s.camera for s in bpy.data.scenes}
        scene = bpy.data.scenes[job["spec"]["shot"].get("scene", active)]
        render(job, scene, cameras[scene.name])


def run(config, blender):
    from PIL import Image
    start = time.perf_counter()
    output, jobs = plan(config, blender)
    pending = [job for job in jobs if not job["cached"]]
    if pending:
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            for i, job in enumerate(pending):
                folder = Path(tmp) / str(i)
                folder.mkdir()
                job["target"] = str(folder / "render.png")
            request = Path(tmp) / "request.json"
            request.write_text(json.dumps(pending), encoding="utf-8")
            subprocess.run([str(blender), "-b", "--factory-startup", "--disable-autoexec",
                            "--python-exit-code", "1", "--python", str(Path(__file__).resolve()),
                            "--", str(request)], check=True, stdout=sys.stderr)
            verified = {}
            for job in jobs:
                for value, expected in job["spec"]["hashes"].items():
                    path = project_path(value, ROOT)
                    if path not in verified:
                        verified[path] = digest(path)
                    if verified[path] != expected:
                        raise RuntimeError(f"Source changed during export: {value}")
            for job in pending:
                png = Path(job["target"])
                with Image.open(png) as image:
                    if image.format != "PNG" or list(image.size) != job["spec"]["shot"]["resolution"]:
                        raise ValueError(f"Wrong output format or size: {png}")
                    image.load()
                record = dict(job["spec"], sha256=digest(png))
                (png.parent / "manifest.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
                png.parent.rename(job["folder"])
    return dict(seconds=round(time.perf_counter() - start, 4), rendered=len(pending),
                cached=len(jobs)-len(pending), shots=[
                    dict(id=j["spec"]["shot"]["id"], cached=j["cached"],
                         png=(Path(j["folder"]) / "render.png").relative_to(ROOT).as_posix())
                    for j in jobs])


if __name__ == "__main__":
    if "bpy" in sys.modules:
        worker()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("config", type=Path)
        parser.add_argument("--blender", type=Path, default=Path(BLENDER))
        args = parser.parse_args()
        print(json.dumps(run(json.loads(args.config.read_text("utf-8-sig")), args.blender.resolve()), indent=2))
