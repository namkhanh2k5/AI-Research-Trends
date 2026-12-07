"""Exploratory year-to-date population counts from live OpenAlex aggregates.

The scope is the 2020–2025 population definition (primary subfield 1702/1707,
article/review/preprint, non-retracted), counted from 1 January to an as-of
date and over the same calendar span of the previous year, in total and for
the fourteen catalogue topics. Snapshots live apart from the checksummed
2020–2025 research package: the current year is still being indexed, so these
counts are exploratory and change between snapshots.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from ai_research_trends.config import FIXED_CORPUS
from ai_research_trends.crawling.openalex_client import OpenAlexClient

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ROOT = ROOT / "data/application/ytd_counts"
CATALOGUE = ROOT / "config/phase6b_catalogue.yaml"


def period_filter(start: date, end: date) -> str:
    return (f"from_publication_date:{start},to_publication_date:{end},"
            f"primary_topic.subfield.id:{'|'.join(FIXED_CORPUS['primary_subfield_ids'])},"
            f"type:{'|'.join(FIXED_CORPUS['work_types'])},is_retracted:false")


def periods(as_of: date) -> dict[str, tuple[date, date]]:
    """1 January to ``as_of``, and the same calendar span one year earlier."""
    try:
        previous_end = as_of.replace(year=as_of.year - 1)
    except ValueError:  # 29 February
        previous_end = as_of.replace(year=as_of.year - 1, day=28)
    return {"current": (date(as_of.year, 1, 1), as_of),
            "previous": (date(as_of.year - 1, 1, 1), previous_end)}


def _short(topic_id: str) -> str:
    return str(topic_id).rsplit("/", 1)[-1]


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, prefix=f".{path.name}.") as handle:
        handle.write(content)
        temp = Path(handle.name)
    os.replace(temp, path)


def _dump(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def collect(root: Path, *, as_of: date, client: OpenAlexClient, topic_ids: list[str]) -> dict[str, Any]:
    """Five aggregate requests; the ``latest.json`` pointer is written last."""
    if len(topic_ids) != 14 or len(set(topic_ids)) != 14:
        raise ValueError("Expected the 14 catalogue topics")
    if as_of > datetime.now(timezone.utc).date() or as_of.year < 2026:
        raise ValueError("as_of must be a past or current date from 2026")
    stamp = datetime.now(timezone.utc)
    run_dir = root / f"ytd_{as_of:%Y%m%d}_{stamp:%Y%m%dT%H%M%SZ}"
    run_dir.mkdir(parents=True, exist_ok=False)
    summary: dict[str, Any] = {"status": "complete", "as_of": as_of.isoformat(),
                               "retrieved_at_utc": stamp.isoformat(timespec="seconds"),
                               "evidence": "exploratory live OpenAlex aggregate; not part of the 2020–2025 study",
                               "scope": "primary subfield 1702/1707, article/review/preprint, non-retracted"}
    files = {}
    for name, (start, end) in periods(as_of).items():
        base = period_filter(start, end)
        requests = {"total": {"filter": base, "per_page": 1},
                    "topics": {"filter": f"{base},primary_topic.id:{'|'.join(topic_ids)}",
                               "group_by": "primary_topic.id", "per_page": 200}}
        payloads = {}
        for kind, params in requests.items():
            raw = client.request("works", params).content
            path = run_dir / "raw" / f"{name}_{kind}.json"
            _atomic_write(path, raw)
            files[str(path.relative_to(run_dir))] = hashlib.sha256(raw).hexdigest()
            payloads[kind] = json.loads(raw)
        total = payloads["total"]["meta"]["count"]
        groups = {_short(group["key"]): int(group["count"]) for group in payloads["topics"]["group_by"]}
        if not isinstance(total, int) or total < 0 or not set(groups) <= set(topic_ids):
            raise ValueError("Unexpected OpenAlex aggregate response")
        summary[name] = {"year": start.year, "from": start.isoformat(), "to": end.isoformat(), "works": total,
                         "topic_works": {topic: groups.get(topic, 0) for topic in topic_ids}}
    # Live counts for earlier years drift as OpenAlex re-indexes; record the
    # previous full year from this snapshot so the drift stays visible.
    previous_year = as_of.year - 1
    raw = client.request("works", {"filter": period_filter(date(previous_year, 1, 1), date(previous_year, 12, 31)),
                                   "per_page": 1}).content
    _atomic_write(run_dir / "raw" / "previous_full_year_total.json", raw)
    files["raw/previous_full_year_total.json"] = hashlib.sha256(raw).hexdigest()
    summary["previous_full_year"] = {"year": previous_year, "works": json.loads(raw)["meta"]["count"]}
    summary_bytes = _dump(summary)
    _atomic_write(run_dir / "summary.json", summary_bytes)
    files["summary.json"] = hashlib.sha256(summary_bytes).hexdigest()
    _atomic_write(run_dir / "manifest.json", _dump({"status": "complete", "files": files}))
    _atomic_write(root / "latest.json", _dump({"run": run_dir.name}))
    return summary


def load_latest(root: Path = DEFAULT_ROOT) -> dict[str, Any] | None:
    """The newest verified snapshot, or None when absent or not verifiable."""
    try:
        run = json.loads((root / "latest.json").read_text())["run"]
        if not isinstance(run, str) or "/" in run or not run.startswith("ytd_"):
            return None
        run_dir = root / run
        manifest = json.loads((run_dir / "manifest.json").read_text())
        if manifest.get("status") != "complete":
            return None
        for name, digest in manifest["files"].items():
            path = run_dir / name
            if not path.resolve().is_relative_to(run_dir.resolve()) or \
                    hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                return None
        summary = json.loads((run_dir / "summary.json").read_text())
        return summary if summary.get("status") == "complete" else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def change_percent(summary: dict[str, Any], topic_id: str | None = None) -> float | None:
    """Change of the current span against the same span one year earlier."""
    if topic_id is None:
        now, before = summary["current"]["works"], summary["previous"]["works"]
    else:
        now = summary["current"]["topic_works"].get(topic_id)
        before = summary["previous"]["topic_works"].get(topic_id)
    if now is None or not before:
        return None
    return (now - before) / before * 100


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--as-of", type=date.fromisoformat, help="Default: today (UTC)")
    parser.add_argument("--max-age-days", type=int, default=0,
                        help="Skip when the latest snapshot's as-of date is newer than this many days")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--execute", action="store_true", help="Query OpenAlex; default previews the filters")
    args = parser.parse_args(argv)
    as_of = args.as_of or datetime.now(timezone.utc).date()
    latest = load_latest(args.root)
    if latest and args.max_age_days and as_of - date.fromisoformat(latest["as_of"]) < timedelta(days=args.max_age_days):
        print(json.dumps({"skipped": True, "latest_as_of": latest["as_of"]}))
        return 0
    if not args.execute:
        print(json.dumps({name: period_filter(*span) for name, span in periods(as_of).items()}, indent=2))
        return 0
    from ai_research_trends.env import load_project_env
    load_project_env(args.env_file)
    topic_ids = yaml.safe_load(CATALOGUE.read_text())["catalogue_b"]
    summary = collect(args.root, as_of=as_of, client=OpenAlexClient(), topic_ids=topic_ids)
    print(json.dumps({key: summary[key] for key in ("as_of", "retrieved_at_utc")} |
                     {name: summary[name]["works"] for name in ("current", "previous")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
