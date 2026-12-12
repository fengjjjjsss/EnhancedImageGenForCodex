"""Read-only local ComfyUI readiness probe; never installs or submits a prompt."""
import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import urlopen


def local_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in {"", "/"}):
        raise ValueError("Use a local HTTP base URL, e.g. http://127.0.0.1:8188")
    return value.rstrip("/")


def read_json(url, timeout):
    try:
        with urlopen(url, timeout=timeout) as response:
            return {"ok": True, "data": json.load(response)}
    except (HTTPError, URLError, OSError, ValueError) as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def inspect_service(base_url, timeout=3):
    base_url = local_url(base_url)
    stats = read_json(base_url + "/system_stats", timeout)
    nodes = read_json(base_url + "/object_info", timeout)
    stats_data, nodes_data = stats.get("data"), nodes.get("data")
    ready = (stats["ok"] and nodes["ok"] and isinstance(stats_data, dict)
             and isinstance(stats_data.get("system"), dict)
             and isinstance(stats_data.get("devices"), list)
             and isinstance(nodes_data, dict) and "CheckpointLoaderSimple" in nodes_data)
    if nodes["ok"] and isinstance(nodes_data, dict):
        nodes = {"ok": True, "node_count": len(nodes_data),
                 "core_nodes": {name: name in nodes_data for name in (
                     "CheckpointLoaderSimple", "KSampler", "LoadImage", "SaveImage",
                     "ControlNetLoader", "ControlNetApplyAdvanced", "SetUnionControlNetType",
                     "LoraLoader", "VAEEncodeForInpaint")},
                 "note": "Node presence does not prove weights or inference compatibility."}
    return {"base_url": base_url, "ready": bool(ready), "system_stats": stats, "object_info": nodes}


def inspect_host():
    try:
        result = subprocess.run([
            "nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.free,compute_cap",
            "--format=csv"], capture_output=True, text=True, timeout=15, check=False)
        gpu = {"returncode": result.returncode, "stdout": result.stdout.strip(),
               "stderr": result.stderr.strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        gpu = {"error": f"{type(exc).__name__}: {exc}"}
    disks = {}
    for drive in ("C:/", "D:/", "E:/"):
        if Path(drive).exists():
            usage = shutil.disk_usage(drive)
            disks[drive] = {"free_bytes": usage.free, "total_bytes": usage.total}
    try:
        torch_version = importlib.metadata.version("torch")
    except importlib.metadata.PackageNotFoundError:
        torch_version = None
    return {"platform": platform.platform(), "python": sys.version, "executable": sys.executable,
            "torch_distribution_in_this_interpreter": torch_version,
            "cuda_tensor_test": "not_run", "nvidia_smi": gpu, "disks": disks,
            "nvcc_on_path": shutil.which("nvcc"),
            "note": "nvidia-smi CUDA version is a driver capability, not an installed Toolkit or Torch runtime."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8188")
    parser.add_argument("--timeout", type=float, default=3)
    parser.add_argument("--output", type=Path, help="New JSON file; refuses overwrite")
    args = parser.parse_args(argv)
    try:
        if not 0 < args.timeout <= 30:
            raise ValueError("timeout must be > 0 and <= 30 seconds")
        service = inspect_service(args.url, args.timeout)
        report = {"checked_at": datetime.now(timezone.utc).isoformat(),
                  "host": inspect_host(), "service": service,
                  "inference": "not_run_by_probe", "downloads_performed_by_probe": False}
        payload = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(payload + "\n")
        print(payload)
        return 0 if service["ready"] else 1
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
