"""Run the bounded application sync when 14 days have elapsed since success.

Designed for a daily systemd calendar timer: missed laptop wake-ups do not
turn a 14-day cadence into a silent gap. The existing sync CLI owns all API,
checkpoint and index transactions.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ai_research_trends.web.sync import DEFAULT_ROOT, main as sync_main, read_sync_status


def due(status: dict | None, now: datetime, interval_days: int = 14) -> bool:
    if interval_days < 1 or now.tzinfo is None:
        raise ValueError("Positive interval and timezone-aware clock required")
    if status is None:
        return True
    last = datetime.fromisoformat(status["last_success_at_utc"].replace("Z", "+00:00"))
    if last.tzinfo is None or last > now:
        raise ValueError("Invalid last successful sync time")
    return now - last >= timedelta(days=interval_days)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--interval-days", type=int, default=14)
    parser.add_argument("--lookback-days", type=int, default=3)
    parser.add_argument("--max-records", type=int, default=3000)
    parser.add_argument("--max-days", type=int, default=31)
    parser.add_argument("--execute", action="store_true", help="Run the API sync if due; otherwise preview")
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    status = read_sync_status(args.root)
    is_due = due(status, now, args.interval_days)
    if not is_due or not args.execute:
        print(json.dumps({"due": is_due, "execute": args.execute,
                          "last_success_at_utc": status["last_success_at_utc"] if status else None}))
        return 0
    return sync_main(["--root", str(args.root), "--lookback-days", str(args.lookback_days),
                      "--max-records", str(args.max_records), "--max-days", str(args.max_days),
                      "--execute"])


if __name__ == "__main__":
    raise SystemExit(main())
