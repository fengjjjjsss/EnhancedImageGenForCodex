"""Compatibility entry; canonical implementation: Shared/tests/test_library_metadata.py."""
from pathlib import Path
import sys
_target = Path(__file__).resolve().parents[1] / 'Shared/tests/test_library_metadata.py'

_compat_file = __file__
__file__ = str(_target)
exec(compile(_target.read_bytes(), str(_target), 'exec'), globals())

__file__ = _compat_file
