"""ImageGen record entry; shared storage and validation, no local backend."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'Shared/scripts'))
import task_record
if __name__ == '__main__':
    args = sys.argv[1:]
    if 'create' in args:
        args += ['--route', 'imagegen']
    raise SystemExit(task_record.main(args))
