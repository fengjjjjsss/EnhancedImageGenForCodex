"""Summarize only quota snapshots from one explicit Codex rollout."""
import argparse
import json
from datetime import datetime
from pathlib import Path


def sample(path, start, until=None):
    if start.tzinfo is None or (until is not None and (until.tzinfo is None or until <= start)):
        raise ValueError("Use timezone-aware timestamps in increasing order")
    first = last = None
    events = 0
    with path.open(encoding="utf8") as stream:
        for line in stream:
            if 'token_count' not in line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            p = row.get("payload", {})
            if p.get("type") != "token_count" or not p.get("info"):
                continue
            limit = (p.get("rate_limits") or {}).get("primary") or {}
            if limit.get("window_minutes") != 300 or limit.get("resets_at") is None:
                continue
            if until and datetime.fromisoformat(row["timestamp"]) > until:
                continue
            if limit.get("used_percent") is None or not p["info"].get("total_token_usage"):
                continue
            point = (row["timestamp"], limit["used_percent"], limit["resets_at"], p["info"]["total_token_usage"])
            if datetime.fromisoformat(point[0])<=start:
                first = point
                continue
            last = point
            events += 1
    if not first or not last or first[2] != last[2]:
        raise ValueError("Missing snapshots or quota window changed")
    d = {k:last[3][k] - first[3][k] for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
    return dict(start=first[0], end=last[0], before=first[1], after=last[1],
                account_points=last[1] - first[1], events=events, **d)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("rollout", type=Path)
    a.add_argument("since", type=datetime.fromisoformat)
    a.add_argument("--until", type=datetime.fromisoformat)
    args = a.parse_args()
    print(json.dumps(sample(args.rollout, args.since, args.until)))
