"""Run the bounded application sync when coverage is 14 days behind.

Designed for a daily systemd calendar timer: missed laptop wake-ups do not
turn a 14-day cadence into a silent gap. The schedule follows the latest
covered publication date, not the time of the last successful window, so a
run that commits some windows and then fails is retried at the next daily
firing. Two things are checked besides that date: a finished run whose process
stopped before publication is published first, and a 1 January re-observation
that failed is retried on its own, without repeating the regular windows.

A damaged snapshot stops the job with a non-zero exit code. It is never treated
as a first sync. The sync CLI owns all API, checkpoint and index transactions.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from ai_research_trends.web.sync import (
    DEFAULT_LOOKBACK_DAYS, MAX_RECORDS_LIMIT, invalid_snapshot_help, main as sync_main, recover_unpublished,
)
from ai_research_trends.web.sync_state import DEFAULT_ROOT, pending_rescans, read_snapshot


def due(status: dict | None, now: datetime, interval_days: int = 14) -> bool:
    """Due once the covered publication date is ``interval_days`` or more behind today (UTC).

    ``status`` is ``None`` only when nothing was ever published. Comparing
    dates rather than timestamps keeps the cadence at exactly ``interval_days``
    even though each run finishes a little after the timer fires.
    """
    if interval_days < 1 or now.tzinfo is None:
        raise ValueError("Positive interval and timezone-aware clock required")
    if status is None:
        return True
    covered = date.fromisoformat(status["window_end"])
    today = now.astimezone(timezone.utc).date()
    if covered > today:
        raise ValueError("Covered publication date is in the future")
    return (today - covered).days >= interval_days


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--interval-days", type=int, default=14)
    parser.add_argument("--lookback-days", type=int, default=DEFAULT_LOOKBACK_DAYS)
    parser.add_argument("--max-records", type=int, default=3000)
    parser.add_argument("--year-start-max-records", type=int, default=MAX_RECORDS_LIMIT)
    parser.add_argument("--rescan-year-start", action=argparse.BooleanOptionalAction, default=True,
                        help="Also re-observe 1 January of the current year, and retry one that failed (default: on)")
    parser.add_argument("--max-days", type=int, default=45)
    parser.add_argument("--execute", action="store_true", help="Run the API sync if due; otherwise preview")
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    recovered = recover_unpublished(args.root.resolve()) if args.execute else None
    snapshot = read_snapshot(args.root)
    if snapshot.state == "invalid":
        print(json.dumps({"due": None, "execute": args.execute, "snapshot": "invalid", "reason": snapshot.reason}))
        print(invalid_snapshot_help(args.root, snapshot.reason), file=sys.stderr)
        return 1
    status = snapshot.status
    is_due = due(status, now, args.interval_days)
    pending = list(pending_rescans(args.root)) if args.rescan_year_start else []
    if not args.execute or not (is_due or pending):
        print(json.dumps({"due": is_due, "execute": args.execute, "snapshot": snapshot.state,
                          "window_end": status["window_end"] if status else None,
                          "last_success_at_utc": status["last_success_at_utc"] if status else None,
                          "pending_rescans": [str(day) for day in pending],
                          "recovered_run": recovered["run_id"] if recovered else None}))
        return 0
    forwarded = ["--root", str(args.root), "--max-records", str(args.max_records),
                 "--year-start-max-records", str(args.year_start_max_records), "--execute"]
    if not is_due:
        return sync_main([*forwarded, "--pending-rescans"])
    forwarded += ["--lookback-days", str(args.lookback_days), "--max-days", str(args.max_days)]
    if args.rescan_year_start:
        forwarded.append("--rescan-year-start")
    return sync_main(forwarded)


if __name__ == "__main__":
    raise SystemExit(main())
