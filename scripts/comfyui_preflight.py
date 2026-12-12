"""Compatibility entry; canonical implementation: ComfyUI/scripts/comfyui_preflight.py."""
from pathlib import Path
import sys
_target = Path(__file__).resolve().parents[1] / 'ComfyUI/scripts/comfyui_preflight.py'
sys.path.insert(0, str(_target.parent))
__file__ = str(_target)
exec(compile(_target.read_bytes(), str(_target), 'exec'), globals())
