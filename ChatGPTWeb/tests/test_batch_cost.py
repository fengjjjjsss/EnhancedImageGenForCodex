import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from batch_cost import sample


class CostTests(unittest.TestCase):
    def test_cutoff_and_reset(self):
        rows = []
        for hour in (1, 2, 3):
            limit = dict(window_minutes=300, resets_at=10 if hour < 3 else 20, used_percent=hour * 3)
            usage = dict(input_tokens=100 * hour, cached_input_tokens=80 * hour, output_tokens=hour)
            rows.append(json.dumps(dict(timestamp=f'2026-01-01T0{hour}:00:00Z', payload=dict(
                type='token_count', rate_limits=dict(primary=limit), info=dict(total_token_usage=usage)))))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.jsonl'
            path.write_text(chr(10).join(rows))
            start = datetime.fromisoformat('2026-01-01T09:00:00+08:00')
            end = datetime.fromisoformat('2026-01-01T10:00:00+08:00')
            result = sample(path, start, end)
            self.assertEqual((result['account_points'], result['input_tokens']), (3, 100))
            for bounds in [(start,), (end, start), (start.replace(tzinfo=None), end)]:
                with self.assertRaises(ValueError):
                    sample(path, *bounds)
