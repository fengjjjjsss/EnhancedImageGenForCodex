"""Compatibility entry; canonical implementation: Shared/scripts/validate_assets.py."""
from pathlib import Path
import sys
_target = Path(__file__).resolve().parents[1] / 'Shared/scripts/validate_assets.py'
sys.path.insert(0, str(_target.parent))
__file__ = str(_target)
exec(compile(_target.read_bytes(), str(_target), 'exec'), globals())
