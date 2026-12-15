"""Bounded publication-date synchronization for the *mutable application* corpus.

This is not change-data capture: OpenAlex created/updated-date filters require
paid access. Historical research data and the frozen classifier are untouched.

This module is the only writer of the sync store. Readers (dashboard, scheduler,
model refresh) use ``ai_research_trends.web.sync_state``, which also holds the
default store location. A run is written in two steps: its manifest becomes
``complete`` once every file is verified, then ``state.json`` is pointed at it.
A process that stops in between leaves a finished run that nothing uses;
``recover_unpublished`` publishes it later if the store has not moved on.
"""

from __future__ import annotations

import argparse
import ctypes
import gc
import hashlib
import json
import os
import re
import sys
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd
import pyarrow as pa

from ai_research_trends.artifact_paths import application_artifacts
from ai_research_trends.crawling.openalex_client import (
    OpenAlexClient, OpenAlexError, canonical_work_id, parse_list_response, utc_now,
)
from ai_research_trends.file_io import atomic_write_bytes, exclusive_lock, file_sha256
from ai_research_trends.preprocessing.common import clean_text, normalize_doi, nonnegative_int
from ai_research_trends.preprocessing.text import reconstruct_abstract
from ai_research_trends.provenance import run_provenance
from ai_research_trends.web.paper_discovery import DEFAULT_WORKS, build_index, verify_index
from ai_research_trends.web.sync_state import (
    DEFAULT_ROOT, PENDING_FILE, STATE_FILE, SnapshotError, completed_runs, load_state, pending_rescans,
    read_json_object, read_snapshot, run_directory, verify_state,
)

MIN_DATE = date(2026, 1, 1)
# OpenAlex dates year-only works to 1 January, so that one day can hold tens of
# thousands of works; cursor paging has no 10,000-result ceiling.
MAX_RECORDS_LIMIT = 60000
# A regular sync re-observes every date at least once more 14 days later.
DEFAULT_LOOKBACK_DAYS = 14
# OpenAlex accepts up to 100 OR-ed values in one filter.
LOOKUP_BATCH = 100
# The store is sorted by Work ID; small row groups let Paper Discovery read the
# abstracts of a few results without decoding the whole file.
ROW_GROUP_ROWS = 5000
APP_COLUMNS = ("work_id", "title", "abstract", "publication_date", "publication_year",
               "work_type", "doi", "primary_topic_id", "cited_by_count",
               "first_seen_at_utc", "last_seen_at_utc")


def _write_json(path: Path, value: dict[str, Any]) -> None:
    atomic_write_bytes(path, (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode())


@contextmanager
def _store_lock(root: Path) -> Iterator[None]:
    """Only one process at a time may write to the store."""
    with exclusive_lock(root / ".sync.lock", "Another sync is active"):
        yield


def _return_freed_memory() -> None:
    """Hand freed heap back to the OS before the next large allocation.

    Merging the store frees about as much memory as the index rebuild then
    needs, but Arrow's allocator and glibc keep freed pages by default. Both
    releases are best-effort and do nothing where unavailable.
    """
    gc.collect()
    pa.default_memory_pool().release_unused()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


def publication_filter(start: date, end: date) -> str:
    """Reusable AI/CV type/subfield/retraction scope, with a separate 2026+ window."""
    if start < MIN_DATE or end < start or end > datetime.now(timezone.utc).date():
        raise ValueError("Sync window must be a past or current publication-date range from 2026")
    return (f"from_publication_date:{start},to_publication_date:{end},"
            "primary_topic.subfield.id:1702|1707,type:article|review|preprint,is_retracted:false")


def normalize_application_work(work: dict[str, Any], start: date, end: date,
                               retrieved_at: str) -> dict[str, Any]:
    """Reject out-of-scope metadata; preserve nullable text without inventions."""
    wid = canonical_work_id(work.get("id", ""))
    published = date.fromisoformat(work["publication_date"])
    year = work.get("publication_year")
    if (not start <= published <= end or not isinstance(year, int) or isinstance(year, bool)
            or year != published.year or work.get("type") not in {"article", "review", "preprint"}
            or work.get("is_retracted") is not False):
        raise ValueError(f"Out-of-scope application work: {wid}")
    topic = work.get("primary_topic")
    if not isinstance(topic, dict) or not isinstance(topic.get("subfield"), dict):
        raise ValueError(f"Missing primary-topic subfield: {wid}")
    subfield = str(topic["subfield"].get("id", "")).rstrip("/").split("/")[-1]
    if subfield not in {"1702", "1707"}:
        raise ValueError(f"Out-of-scope subfield: {wid}")
    topic_id = topic.get("id")
    if topic_id is not None:
        if not isinstance(topic_id, str) or not re.fullmatch(r"https://openalex\.org/T[1-9][0-9]*", topic_id):
            raise ValueError(f"Malformed primary topic: {wid}")
    try:
        abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
    except (ValueError, TypeError) as exc:
        # Unlike research preprocessing, online discovery cannot publish an
        # unverifiable text representation without a separate quarantine audit.
        raise ValueError(f"Malformed abstract for {wid}: {exc}") from exc
    return {"work_id": wid, "title": clean_text(work.get("title")), "abstract": abstract,
            "publication_date": published.isoformat(), "publication_year": year,
            "work_type": work["type"], "doi": normalize_doi(work.get("doi")),
            "primary_topic_id": topic_id,
            "cited_by_count": nonnegative_int(work.get("cited_by_count"), "cited_by_count"),
            "first_seen_at_utc": retrieved_at, "last_seen_at_utc": retrieved_at}


def _ids(payload: dict[str, Any]) -> list[str]:
    envelope = parse_list_response(payload)
    ids = [canonical_work_id(work.get("id", "")) for work in envelope.results]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate Work IDs within an API page")
    return ids


def _page_request(client: OpenAlexClient, params: dict[str, Any]) -> tuple[bytes, dict[str, Any]]:
    response = client.request("works", params)
    raw = response.content
    try:
        payload = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise OpenAlexError("OpenAlex returned malformed JSON") from exc
    parse_list_response(payload)
    return raw, payload


def _validate_page(payload: dict[str, Any], *, expected: int | None, per_page: int,
                   seen: set[str]) -> tuple[list[str], str | None, int]:
    page = parse_list_response(payload)
    count = page.meta.get("count")
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        raise ValueError("Invalid OpenAlex meta.count")
    if expected is not None and count != expected:
        raise ValueError("OpenAlex result count changed during synchronization")
    ids = _ids(payload)
    if seen.intersection(ids):
        raise ValueError("Duplicate Work ID across cursor pages")
    if len(ids) > per_page or (page.next_cursor and not ids):
        raise ValueError("Malformed cursor page")
    return ids, page.next_cursor, count


def _window(state: dict[str, Any] | None, start: date | None, end: date | None,
            lookback_days: int) -> tuple[date, date]:
    today = datetime.now(timezone.utc).date()
    end = end or today
    if start is None:
        if state is None:
            start = max(MIN_DATE, end - timedelta(days=lookback_days - 1))
        else:
            start = max(MIN_DATE, date.fromisoformat(state["window_end"]) - timedelta(days=lookback_days - 1))
    publication_filter(start, end)
    if state is not None and start > date.fromisoformat(state["window_end"]) + timedelta(days=1):
        raise ValueError("Requested window skips unpublished dates after the last successful checkpoint")
    return start, end


def daily_windows(start: date, end: date, *, max_days: int = 31) -> list[date]:
    """Plan every day explicitly so an oversized day cannot skip later dates."""
    publication_filter(start, end)
    if not 1 <= max_days <= 366:
        raise ValueError("max_days must be between 1 and 366")
    days = (end - start).days + 1
    if days > max_days:
        raise ValueError(
            f"Unprocessed range {start}..{end} contains {days} days, above max_days={max_days}. "
            "Run consecutive explicit --from-date/--to-date chunks; do not skip dates."
        )
    return [start + timedelta(days=offset) for offset in range(days)]


def day_cap(day: date, max_records: int, year_start_max_records: int | None = None) -> int:
    """Per-day record cap; 1 January, where year-only works land, may have its own."""
    if year_start_max_records is not None and (day.month, day.day) == (1, 1):
        return min(MAX_RECORDS_LIMIT, max(max_records, year_start_max_records))
    return max_records


def window_cap(first: date, last: date, max_records: int, year_start_max_records: int | None = None) -> int:
    """A multi-day window's cap: the sum of its days' caps, within the supported limit."""
    days = (last - first).days + 1
    return min(MAX_RECORDS_LIMIT, sum(day_cap(first + timedelta(days=offset), max_records, year_start_max_records)
                                      for offset in range(days)))


def sync_daily(*, start: date, end: date, max_days: int = 31, window_records: int | None = None,
               year_start_max_records: int | None = None, **kwargs: Any) -> list[dict[str, Any]]:
    """Commit one window at a time in date order; stop at the first incomplete one.

    Without ``window_records`` every day is its own window. With it, live per-day
    counts group consecutive days into windows of about that many works, so the
    full index is rebuilt once per window instead of once per day. Either way
    ``max_records`` caps each day (``year_start_max_records``, if given, caps
    1 January instead): a day above its cap runs as a window of its own, fails
    there, and no later date is processed.
    """
    days = daily_windows(start, end, max_days=max_days)
    if window_records is None:
        windows = [(day, day) for day in days]
    else:
        counts = day_counts(kwargs["client"], start, end)
        windows = planned_windows(counts, target=window_records, day_cap=kwargs["max_records"])
    completed: list[dict[str, Any]] = []
    for first, last in windows:
        span = str(first) if first == last else f"{first}..{last}"
        cap = window_cap(first, last, kwargs["max_records"], year_start_max_records)
        try:
            completed.append(sync(start=first, end=last, **{**kwargs, "max_records": cap}))
        except Exception as exc:
            raise RuntimeError(
                f"Daily synchronization stopped at {span}; no later date was processed. "
                f"The last published verified state remains available. "
                f"Inspect that window's incomplete run manifest, then retry with "
                f"--from-date {first} --to-date {last}; if a day's count exceeds max_records, "
                f"raise the cap only within the supported {MAX_RECORDS_LIMIT:,} limit or investigate the API."
            ) from exc
    return completed


def day_counts(client: OpenAlexClient, start: date, end: date) -> dict[date, int]:
    """Live per-day result counts (one request per day; ``group_by`` cannot use dates)."""
    publication_filter(start, end)
    counts = {}
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        count = client.get_json("works", {"filter": publication_filter(day, day), "per_page": 1})["meta"]["count"]
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ValueError(f"Invalid OpenAlex count for {day}")
        counts[day] = count
    return counts


def backfill_windows(counts: dict[date, int], *, target: int, max_records: int) -> list[tuple[date, date]]:
    """Group consecutive days into windows of at most ``target`` works.

    Every day lands in exactly one window, in date order; a single day above the
    target gets a window of its own, and one above ``max_records`` stops the plan.
    """
    days = sorted(counts)
    if not days or any(b - a != timedelta(days=1) for a, b in zip(days, days[1:])):
        raise ValueError("Backfill counts must cover consecutive days")
    if not 1 <= target <= max_records:
        raise ValueError("Window target must be between 1 and max_records")
    windows: list[tuple[date, date]] = []
    first, total = None, 0
    for day in days:
        if counts[day] > max_records:
            raise ValueError(f"{day} has {counts[day]} works, above max_records={max_records}")
        if first is not None and total + counts[day] > target:
            windows.append((first, day - timedelta(days=1)))
            first, total = None, 0
        first = first or day
        total += counts[day]
    windows.append((first, days[-1]))
    return windows


def planned_windows(counts: dict[date, int], *, target: int, day_cap: int) -> list[tuple[date, date]]:
    """Windows for a regular sync: grouped as in a backfill, except that a day
    above ``day_cap`` becomes a window of its own instead of stopping the plan,
    so the windows before it are still committed before it fails.
    """
    if target < 1:
        raise ValueError("Window target must be positive")
    windows: list[tuple[date, date]] = []
    segment: dict[date, int] = {}
    for day in sorted(counts):
        if counts[day] <= day_cap:
            segment[day] = counts[day]
            continue
        if segment:
            windows += backfill_windows(segment, target=target, max_records=max(target, day_cap))
            segment = {}
        windows.append((day, day))
    if segment:
        windows += backfill_windows(segment, target=target, max_records=max(target, day_cap))
    return windows


def recheck_missing(client: OpenAlexClient, previous: Path | None, start: date, end: date,
                    seen: set[str]) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    """Look up, by ID, the stored works of this window that the re-scan no longer returned.

    A work that is retracted, out of scope or gone (deleted, or merged into
    another ID) is removed. One still in scope under the same ID (its
    publication date moved) is kept and updated; a merged work's new ID is
    added when it is in scope. Returns ``(rows to merge, IDs to remove, record)``.
    A failed lookup removes nothing; the next re-scan of the window tries again.
    """
    if previous is None:
        return [], [], {"missing_from_window": 0}
    stored = pd.read_parquet(previous, columns=["work_id", "publication_date"])
    dates = stored.publication_date.astype(str)
    in_window = stored.work_id[(dates >= start.isoformat()) & (dates <= end.isoformat())]
    missing = sorted(set(in_window) - seen)
    record: dict[str, Any] = {"missing_from_window": len(missing)}
    if not missing:
        return [], [], record
    today = datetime.now(timezone.utc).date()
    rows: list[dict[str, Any]] = []
    removed: dict[str, str] = {}
    added: set[str] = set()
    try:
        for first in range(0, len(missing), LOOKUP_BATCH):
            batch = missing[first:first + LOOKUP_BATCH]
            _, payload = _page_request(client, {
                "filter": "openalex:" + "|".join(wid.rsplit("/", 1)[-1] for wid in batch),
                "per_page": LOOKUP_BATCH})
            results = parse_list_response(payload).results
            if len(results) > len(batch):
                raise ValueError("ID lookup returned more works than were requested")
            found = {canonical_work_id(work.get("id", "")): work for work in results}
            retrieved_at = utc_now()
            for wid in batch:
                work = found.pop(wid, None)
                if work is None:
                    removed[wid] = "not_found_or_merged"
                elif work.get("is_retracted") is not False:
                    removed[wid] = "retracted"
                else:
                    try:
                        rows.append(normalize_application_work(work, MIN_DATE, today, retrieved_at))
                    except ValueError:
                        removed[wid] = "out_of_scope"
            for wid, work in found.items():  # new IDs of merged works
                if wid in seen or wid in added:
                    continue
                try:
                    rows.append(normalize_application_work(work, MIN_DATE, today, retrieved_at))
                    added.add(wid)
                except ValueError:
                    pass
    except (OpenAlexError, ValueError) as exc:
        return [], [], {**record, "lookup_error": f"{type(exc).__name__}: {exc}", "removed": 0}
    reasons = sorted(set(removed.values()))
    return rows, sorted(removed), {
        **record, "removed": len(removed),
        "removed_by_reason": {reason: sorted(w for w, r in removed.items() if r == reason) for reason in reasons},
        "kept_with_new_metadata": len(rows) - len(added), "added_merge_targets": sorted(added)}


def _merge_application(previous: Path | None, new_rows: list[dict[str, Any]],
                       remove: Iterable[str] = ()) -> tuple[pd.DataFrame, dict[str, int]]:
    old = pd.read_parquet(previous) if previous is not None else pd.DataFrame(columns=APP_COLUMNS)
    if old.work_id.duplicated().any():
        raise ValueError("Existing application store has duplicate Work IDs")
    current = {str(row["work_id"]): row for row in old.to_dict("records")}
    removed = sum(current.pop(wid, None) is not None for wid in remove)
    added = updated = unchanged = 0
    for row in new_rows:
        prior = current.get(row["work_id"])
        if prior is None:
            added += 1
        else:
            row["first_seen_at_utc"] = prior["first_seen_at_utc"]
            compared = [k for k in APP_COLUMNS if k not in {"first_seen_at_utc", "last_seen_at_utc"}]
            changed = any((prior[k] if pd.notna(prior[k]) else None) != row[k] for k in compared)
            updated += int(changed)
            unchanged += int(not changed)
        current[row["work_id"]] = row
    result = pd.DataFrame([current[key] for key in sorted(current)], columns=APP_COLUMNS)
    return result, {"newly_observed_ids": added, "observed_metadata_updates": updated,
                    "unchanged_reobservations": unchanged, "removed_ids": removed}


def _quarantine_orphans(run_dir: Path, known: set[str]) -> None:
    """Retain uncommitted bytes without accepting them as checkpoints."""
    raw_dir = run_dir / "raw_pages"
    if not raw_dir.exists():
        return
    orphans = [path for path in raw_dir.iterdir() if path.name not in known]
    for path in orphans:
        if not path.is_file() and not path.is_symlink():
            raise ValueError(f"Unexpected raw-page directory: {path.name}")
        target = run_dir / "quarantine" / f"{path.name}.{uuid4().hex[:8]}"
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(path, target)
    if orphans:
        raise ValueError(f"Quarantined {len(orphans)} uncheckpointed raw-page file(s); retry resume")


def sync(*, root: Path, original_works: Path, web_dir: Path, original_index: Path,
         client: OpenAlexClient, start: date | None = None, end: date | None = None,
         lookback_days: int = DEFAULT_LOOKBACK_DAYS, per_page: int = 100, max_records: int = 3000,
         resume: str | None = None, rebuild_index=build_index) -> dict[str, Any]:
    """Collect, verify and publish one bounded window; commit state only last."""
    if not 1 <= per_page <= 100 or not 1 <= max_records <= MAX_RECORDS_LIMIT or not 1 <= lookback_days <= 365:
        raise ValueError("Invalid sync limits")
    root.mkdir(parents=True, exist_ok=True)
    _return_freed_memory()  # what an earlier window in this process left behind
    with _store_lock(root):
        state = load_state(root)  # raises rather than starting over on a damaged store
        if resume:
            run_dir = run_directory(root, resume)
            manifest_path = run_dir / "manifest.json"
            manifest = read_json_object(manifest_path)
            if manifest.get("status") == "complete":
                raise ValueError("Completed sync runs are immutable; a completed run that was never "
                                 f"published is published with --republish {resume}")
            start, end = date.fromisoformat(manifest["window_start"]), date.fromisoformat(manifest["window_end"])
            if state is not None and date.fromisoformat(state["window_end"]) >= end:
                raise ValueError("Incomplete run was superseded by a completed sync; preserve its raw evidence")
            if manifest["filter"] != publication_filter(start, end) or manifest["per_page"] != per_page:
                raise ValueError("Resume parameters disagree with checkpoint")
            # A regular sync gives a multi-day window the sum of its days' caps;
            # resume with that recorded cap unless a larger one is given.
            recorded = manifest.get("max_records")
            if recorded is not None:
                if not isinstance(recorded, int) or isinstance(recorded, bool) or not 1 <= recorded <= MAX_RECORDS_LIMIT:
                    raise ValueError("Checkpoint has an invalid record cap")
                max_records = max(max_records, recorded)
            for checkpoint in manifest.get("pages", []):
                if not re.fullmatch(r"page_[0-9]{4}\.json", checkpoint.get("file", "")):
                    raise ValueError("Unsafe checkpoint page filename")
        else:
            start, end = _window(state, start, end, lookback_days)
            run_id = f"sync_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_{uuid4().hex[:8]}"
            run_dir = run_directory(root, run_id)
            run_dir.mkdir(parents=True, exist_ok=False)
            manifest_path = run_dir / "manifest.json"
            manifest = {"status": "incomplete", "run_id": run_id, "created_at_utc": utc_now(),
                        "window_start": start.isoformat(), "window_end": end.isoformat(),
                        "filter": publication_filter(start, end), "per_page": per_page,
                        "max_records": max_records,
                        "mode": "publication_date_bounded_fallback_not_cdc", "pages": [],
                        "source": "OpenAlex works cursor API"}
            _write_json(manifest_path, manifest)
        try:
            # Replay *every* checkpointed page against the live cursor sequence.
            # IDs/count/cursor must match; raw evidence is never replaced.
            seen: set[str] = set()
            cursor = "*"
            total: int | None = None
            rows: list[dict[str, Any]] = []
            checkpoints = manifest["pages"]
            _quarantine_orphans(run_dir, {entry["file"] for entry in checkpoints})
            if checkpoints:
                total = manifest.get("expected_count")
                if not isinstance(total, int) or total < 0:
                    raise ValueError("Checkpoint has invalid expected count")
            index = 0
            while True:
                params = {"filter": manifest["filter"], "per_page": per_page, "cursor": cursor}
                if index < len(checkpoints):
                    checkpoint = checkpoints[index]
                    if checkpoint["cursor_in"] != cursor:
                        raise ValueError("Checkpoint cursor chain is invalid")
                    stored = run_dir / "raw_pages" / checkpoint["file"]
                    if not stored.is_file() or file_sha256(stored) != checkpoint["sha256"]:
                        raise ValueError("Checkpoint raw page is missing or corrupt")
                raw, payload = _page_request(client, params)
                ids, next_cursor, count = _validate_page(payload, expected=total, per_page=per_page, seen=seen)
                total = count
                if total > max_records:
                    raise ValueError(f"Window has {total} records; exceeds max_records={max_records}. "
                                     f"Increase the cap only if the complete count fits {MAX_RECORDS_LIMIT:,}")
                if index < len(checkpoints):
                    if checkpoint["ids"] != ids or checkpoint["cursor_out"] != next_cursor:
                        raise ValueError("Checkpoint membership/cursor changed; start a fresh run")
                    # Preserve originally captured metadata; never substitute probe responses.
                    payload = json.loads(stored.read_bytes())
                else:
                    file_name = f"page_{index + 1:04d}.json"
                    target = run_dir / "raw_pages" / file_name
                    if target.exists():
                        quarantine = run_dir / "quarantine" / file_name
                        quarantine.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(target, quarantine)
                        raise ValueError("Uncheckpointed orphan page quarantined; retry this run")
                    atomic_write_bytes(target, raw)
                    checkpoint = {"file": file_name, "sha256": hashlib.sha256(raw).hexdigest(),
                                  "bytes": len(raw), "cursor_in": cursor, "cursor_out": next_cursor,
                                  "ids": ids, "retrieved_at_utc": utc_now()}
                    checkpoints.append(checkpoint)
                    manifest["expected_count"] = total
                    _write_json(manifest_path, manifest)
                seen.update(ids)
                for work in parse_list_response(payload).results:
                    rows.append(normalize_application_work(work, start, end, checkpoint["retrieved_at_utc"]))
                cursor = next_cursor
                if not cursor:
                    break
                index += 1
            if total != len(rows) or len(seen) != len(rows):
                raise ValueError(f"Incomplete cursor traversal: expected {total}, got {len(rows)}")
            if state:
                previous = Path(state["application_works"])
                if not previous.resolve().is_relative_to(root.resolve()) or file_sha256(previous) != state["application_sha256"]:
                    raise ValueError("Published application source changed")
            else:
                previous = None
            # Works that left this window are looked up by ID before they are dropped.
            rechecked_rows, removed_ids, recheck = recheck_missing(client, previous, start, end, seen)
            retrieved = len(rows)
            frame, changes = _merge_application(previous, rows + rechecked_rows, removed_ids)
            app_path = run_dir / "application_works.parquet"
            stage = run_dir / ".application_works.partial"
            frame.to_parquet(stage, index=False, row_group_size=ROW_GROUP_ROWS)
            with stage.open("rb") as handle:
                os.fsync(handle.fileno())
            os.replace(stage, app_path)
            app_hash = file_sha256(app_path)
            # Release the in-memory store before the index rebuild re-reads it.
            app_rows = len(frame)
            del frame, rows
            _return_freed_memory()
            _write_json(run_dir / "application_manifest.json", {
                "status": "complete", "rows": app_rows, "sha256": app_hash,
                "source_run": manifest["run_id"], "source_pages": len(checkpoints)})
            # Rebuild a full TF-IDF corpus; publish only the verified new index.
            index = run_dir / "index"
            if app_rows:
                if not index.exists():
                    rebuild_index(original_works, web_dir, index, application_works_path=app_path)
                built = verify_index(index, works_path=original_works, web_dir=web_dir)
                if built["source"].get("application_works_sha256") != app_hash:
                    raise ValueError("Existing index does not match the resumed application data")
            else:
                index = Path(state["index"]) if state else original_index
                built = verify_index(index, works_path=original_works, web_dir=web_dir)
            manifest.pop("last_error", None)
            manifest.pop("failed_at_utc", None)
            # Re-observing a past day can refresh the index but must not move the
            # highest consecutively covered publication date backwards.
            covered_end = max(end, date.fromisoformat(state["window_end"])) if state else end
            manifest.update({"status": "complete", "completed_at_utc": utc_now(),
                             "covered_through": covered_end.isoformat(),
                             "base_run": ({key: state[key] for key in ("run_id", "application_sha256")}
                                          if state else None),
                             "provenance": run_provenance({
                                 "published_before": state["run_id"] if state else None,
                                 "original_works_sha256": built["source"]["source_works_sha256"],
                                 "web_manifest_sha256": built["source"]["web_manifest_sha256"]}),
                             "retrieved": retrieved, "unique_ids": len(seen), "application_rows": app_rows,
                             "changes": changes, "rechecked": recheck, "application_sha256": app_hash,
                             "index": str(index.resolve()),
                             "storage_bytes": sum(path.stat().st_size for path in run_dir.rglob("*") if path.is_file())})
            _write_json(manifest_path, manifest)
        except Exception as exc:
            manifest["status"] = "incomplete"
            manifest["last_error"] = f"{type(exc).__name__}: {exc}"
            manifest["failed_at_utc"] = utc_now()
            _write_json(manifest_path, manifest)
            raise
        # The run is finished and immutable from here on. This single small
        # pointer is the transaction commit; if writing it fails, the finished
        # run is kept and recover_unpublished() can still publish it.
        _publish(root, run_dir, manifest)
        return manifest


def _state_of(run_dir: Path, manifest: dict[str, Any], covered_through: str) -> dict[str, Any]:
    """The ``state.json`` content that publishes this completed run."""
    return {"status": "complete", "run_id": manifest["run_id"],
            "last_success_at_utc": manifest["completed_at_utc"], "window_end": covered_through,
            "application_works": str((run_dir / "application_works.parquet").resolve()),
            "application_sha256": manifest["application_sha256"], "index": manifest["index"],
            "application_rows": manifest["application_rows"]}


def _publish(root: Path, run_dir: Path, manifest: dict[str, Any], covered_through: str | None = None) -> dict[str, Any]:
    """Point ``state.json`` at a completed run; the store lock must be held."""
    state = _state_of(run_dir, manifest, covered_through or manifest["covered_through"])
    _write_json(root / STATE_FILE, state)
    start, end = (date.fromisoformat(manifest[key]) for key in ("window_start", "window_end"))
    _forget_rescans(root, [day for day in pending_rescans(root) if start <= day <= end])
    return state


def _unpublished(root: Path) -> list[tuple[Path, dict[str, Any]]]:
    """Completed runs built on exactly the published state, newest first.

    These are runs whose process stopped between finishing the run and moving
    the pointer. A run built on anything else is never a candidate: a newer
    snapshot was published after it and must not be replaced.
    """
    complete = completed_runs(root)
    if (root / STATE_FILE).exists():
        try:
            state = load_state(root)
        except SnapshotError:
            return []  # read_snapshot reports it; publishing over it is a manual decision
        base = {key: state.get(key) for key in ("run_id", "application_sha256")}
    elif len(complete) == 1:
        base = None  # the very first run finished but was never published
    else:
        return []
    return [(run_directory(root, name), manifest) for name, manifest in reversed(list(complete.items()))
            if "base_run" in manifest and manifest["base_run"] == base]


def recover_unpublished(root: Path) -> dict[str, Any] | None:
    """Publish a finished run whose process stopped before the pointer moved.

    Returns the new state, or ``None`` when there is nothing to recover. The run
    is verified again first; one that no longer verifies is left alone and
    reported, and the published snapshot stays in use.
    """
    if not (root / "runs").is_dir() or not _unpublished(root):
        return None  # the usual case: no lock needed, so a running sync is not disturbed
    with _store_lock(root):
        for run_dir, manifest in _unpublished(root):  # may have changed before the lock was taken
            try:
                verify_state(root, _state_of(run_dir, manifest, manifest["covered_through"]))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print(f"Finished run {run_dir.name} was not published and cannot be recovered: {exc}",
                      file=sys.stderr)
                continue
            return _publish(root, run_dir, manifest)
    return None


def republish(root: Path, run_id: str, *, execute: bool = False) -> dict[str, Any]:
    """Publish a completed run by hand, after verifying it.

    Allowed when the run was built on the snapshot that is published now, or
    when there is no usable snapshot: ``state.json`` is missing, or what it
    points to is damaged. A valid snapshot that the run was not built on is
    newer and is never replaced. Going back to an older run moves the covered
    date back too, so the next sync collects the difference again.
    """
    run_dir = run_directory(root, run_id)
    manifest = read_json_object(run_dir / "manifest.json")
    if manifest.get("status") != "complete":
        raise ValueError(f"{run_id} is not a completed run; continue it with --resume")
    with _store_lock(root):
        snapshot = read_snapshot(root)
        if snapshot.status and snapshot.status["run_id"] == run_id:
            return {"run_id": run_id, "published": False, "note": "already the published run"}
        if snapshot.status and manifest.get("base_run") != {
                key: snapshot.status[key] for key in ("run_id", "application_sha256")}:
            raise ValueError(f"{snapshot.status['run_id']} is published and valid, and {run_id} was not built on it; "
                             "refusing to replace a newer snapshot")
        covered = manifest.get("covered_through")
        if covered is None:  # recorded since 2026-12; before that every run was published in turn
            earlier = list(completed_runs(root).items())
            position = [name for name, _ in earlier].index(run_id)
            covered = max(item["window_end"] for _, item in earlier[:position + 1])
        verify_state(root, _state_of(run_dir, manifest, covered))
        result = {"run_id": run_id, "window_end": covered, "application_rows": manifest["application_rows"],
                  "replaces": snapshot.status["run_id"] if snapshot.status else None,
                  "replaced_snapshot": snapshot.state, "replaced_snapshot_problem": snapshot.reason,
                  "published": execute}
        if execute:
            pointer = root / STATE_FILE
            if snapshot.state == "invalid" and pointer.exists():
                kept = root / f"state.invalid_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
                atomic_write_bytes(kept, pointer.read_bytes())
                result["kept_pointer"] = kept.name
            _publish(root, run_dir, manifest, covered)
        return result


def _write_rescans(root: Path, days: dict[date, dict[str, Any]]) -> None:
    _write_json(root / PENDING_FILE, {"days": {day.isoformat(): record for day, record in days.items()}})


def _forget_rescans(root: Path, days: list[date]) -> None:
    if days:
        _write_rescans(root, {day: record for day, record in pending_rescans(root).items() if day not in days})


def request_rescan(root: Path, day: date) -> None:
    """Record that ``day`` must be re-observed, before the regular windows move coverage past it.

    The request is kept apart from ``state.json``: the covered date alone cannot
    show that a 1 January re-observation is still missing. It is removed when a
    published run covers the day.
    """
    with _store_lock(root):
        pending = pending_rescans(root)
        if day not in pending:
            _write_rescans(root, {**pending, day: {"requested_at_utc": utc_now(), "failed_attempts": 0}})


def _record_rescan_failure(root: Path, day: date, error: Exception) -> None:
    with _store_lock(root):
        pending = pending_rescans(root)
        record = pending.get(day, {"requested_at_utc": utc_now(), "failed_attempts": 0})
        pending[day] = {**record, "failed_attempts": int(record.get("failed_attempts", 0)) + 1,
                        "last_failed_at_utc": utc_now(), "last_error": f"{type(error).__name__}: {error}"}
        _write_rescans(root, pending)


def run_pending_rescans(root: Path, *, max_records: int, year_start_max_records: int,
                        **options: Any) -> list[dict[str, Any]]:
    """Re-observe every pending 1 January; a failure is recorded and stays pending."""
    results = []
    for day in pending_rescans(root):
        try:
            results.append(sync(root=root, start=day, end=day,
                                max_records=day_cap(day, max_records, year_start_max_records), **options))
        except Exception as exc:
            _record_rescan_failure(root, day, exc)
            raise RuntimeError(f"Re-observing {day} failed; the published coverage is unchanged and the day stays "
                               f"pending. openalex-sync-if-due retries it at its next check, or run "
                               f"openalex-sync-application --pending-rescans --execute") from exc
    return results


def year_start_rescan(start: date, end: date) -> date | None:
    """1 January of ``end``'s year when a regular window starting at ``start`` misses it.

    OpenAlex keeps dating newly indexed year-only works to 1 January all year,
    so a lookback alone would observe that day only in early January.
    """
    first = date(end.year, 1, 1)
    return first if MIN_DATE <= first < start else None


def invalid_snapshot_help(root: Path, reason: str | None) -> str:
    """What is wrong with the published snapshot and which runs could replace it."""
    try:
        usable = [name for name, manifest in reversed(list(completed_runs(root).items()))
                  if (root / "runs" / name / "application_works.parquet").is_file()
                  and Path(manifest["index"]).is_dir()]
    except (OSError, ValueError, KeyError, TypeError):
        usable = []  # a damaged manifest is the reason already reported
    choices = (f"Completed runs that still have their store and index, newest first: {', '.join(usable[:5])}."
               if usable else "No completed run still has its store and index; restore the sync folder from a backup.")
    return (f"The published sync snapshot cannot be used: {reason}. Nothing was synchronized, because starting over "
            f"would publish a store with only the most recent days. {choices} "
            "Check one with: openalex-sync-application --republish RUN_ID (add --execute to publish it).")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--original-works", type=Path, default=DEFAULT_WORKS)
    parser.add_argument("--web-dir", type=Path, default=application_artifacts()["web_data"])
    parser.add_argument("--original-index", type=Path, default=application_artifacts()["paper_discovery"])
    parser.add_argument("--env-file", type=Path, default=Path(".env"),
                        help="Local ignored credential file; never copied into sync outputs")
    parser.add_argument("--from-date", type=date.fromisoformat)
    parser.add_argument("--to-date", type=date.fromisoformat)
    parser.add_argument("--lookback-days", type=int, default=DEFAULT_LOOKBACK_DAYS,
                        help="Days before the last covered date that a regular sync re-observes")
    parser.add_argument("--per-page", type=int, default=100)
    parser.add_argument("--max-records", type=int, default=3000,
                        help="Record cap per publication day (a multi-day window gets the sum)")
    parser.add_argument("--year-start-max-records", type=int, default=MAX_RECORDS_LIMIT,
                        help="Record cap for 1 January in a regular sync, where OpenAlex dates "
                             "year-only works")
    parser.add_argument("--rescan-year-start", action="store_true",
                        help="After a regular sync, re-observe 1 January of the current year "
                             "if the window does not include it")
    parser.add_argument("--max-days", type=int, default=45,
                        help="Maximum number of consecutive daily windows per invocation")
    parser.add_argument("--backfill", action="store_true",
                        help="Collect an explicit earlier --from-date/--to-date range in multi-day windows "
                             "sized from live per-day counts, instead of one run per day")
    parser.add_argument("--window-records", type=int, default=20000,
                        help="Target works per window, grouped from live per-day counts; the index is "
                             "rebuilt once per window (regular syncs and backfills)")
    parser.add_argument("--resume", metavar="RUN_ID", help="Continue an incomplete run")
    parser.add_argument("--pending-rescans", action="store_true",
                        help="Only re-observe the 1 January dates that an earlier run left pending")
    parser.add_argument("--republish", metavar="RUN_ID",
                        help="Verify a completed run and publish it without contacting OpenAlex: one that stopped "
                             "before publication, or an earlier one when the published snapshot is damaged")
    parser.add_argument("--execute", action="store_true", help="Perform bounded API collection; default is dry run")
    args = parser.parse_args(argv)
    if args.window_records < 1:
        parser.error("--window-records must be positive")
    if not 1 <= args.year_start_max_records <= MAX_RECORDS_LIMIT:
        parser.error(f"--year-start-max-records must be between 1 and {MAX_RECORDS_LIMIT}")
    explicit = [flag for flag, given in (("--resume", args.resume), ("--backfill", args.backfill),
                                         ("--pending-rescans", args.pending_rescans),
                                         ("--republish", args.republish)) if given]
    if len(explicit) > 1 or (explicit and args.rescan_year_start):
        parser.error(f"{' and '.join(explicit + ['--rescan-year-start'] * args.rescan_year_start)} "
                     "cannot be combined")
    if (args.pending_rescans or args.republish) and (args.from_date or args.to_date):
        parser.error(f"{explicit[0]} does not take dates")
    if args.republish:
        try:
            result = republish(args.root.resolve(), args.republish, execute=args.execute)
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            print(f"Cannot publish {args.republish}: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2))
        return 0
    if args.execute:
        recovered = recover_unpublished(args.root.resolve())
        if recovered:
            print(json.dumps({"recovered_run": recovered["run_id"], "window_end": recovered["window_end"]}), flush=True)
    snapshot = read_snapshot(args.root)
    if snapshot.state == "invalid":
        print(invalid_snapshot_help(args.root, snapshot.reason), file=sys.stderr)
        return 1
    state = snapshot.status
    pending = pending_rescans(args.root)
    if args.pending_rescans:
        if not pending or not args.execute:
            print(json.dumps({"pending_rescans": [str(day) for day in pending], "execute": args.execute}, indent=2))
            return 0
        start, end = min(pending), max(pending)
    elif args.resume:
        manifest = read_json_object(run_directory(args.root, args.resume) / "manifest.json")
        start, end = date.fromisoformat(manifest["window_start"]), date.fromisoformat(manifest["window_end"])
    else:
        start, end = _window(state, args.from_date, args.to_date, args.lookback_days)
    rescan = year_start_rescan(start, end) if args.rescan_year_start else None
    preview = {"mode": "publication_date_bounded_fallback_not_cdc", "from_date": str(start),
               "to_date": str(end), "filter": publication_filter(start, end),
               "root": str(args.root), "snapshot": snapshot.state, "max_records_per_day": args.max_records,
               "max_records_year_start": args.year_start_max_records,
               "year_start_rescan": str(rescan) if rescan else None,
               "pending_rescans": [str(day) for day in pending],
               "execute": args.execute}
    client = None
    if args.backfill or args.execute:
        from ai_research_trends.env import load_project_env
        load_project_env(args.env_file)
        client = OpenAlexClient()
    if args.backfill:
        if args.resume or args.from_date is None or args.to_date is None:
            parser.error("--backfill needs explicit --from-date and --to-date and cannot resume")
        counts = day_counts(client, start, end)
        windows = backfill_windows(counts, target=args.window_records, max_records=args.max_records)
        preview["expected_works"] = sum(counts.values())
        preview["backfill_windows"] = [
            {"from": str(a), "to": str(b), "works": sum(n for d, n in counts.items() if a <= d <= b)}
            for a, b in windows]
    elif not args.resume and not args.pending_rescans:
        preview["daily_windows"] = [str(day) for day in daily_windows(start, end, max_days=args.max_days)]
        preview["window_records"] = args.window_records  # days are grouped from live counts on --execute
    if not args.execute:
        print(json.dumps(preview, indent=2))
        return 0
    if not client.api_key:
        parser.error("OPENALEX_API_KEY is required for cursor paging; key value is never logged")
    options = {"root": args.root.resolve(), "original_works": args.original_works,
               "web_dir": args.web_dir, "original_index": args.original_index,
               "client": client, "lookback_days": args.lookback_days,
               "per_page": args.per_page, "max_records": args.max_records}
    if args.resume:
        results = [sync(start=start, end=end, resume=args.resume, **options)]
    elif args.pending_rescans:
        results = run_pending_rescans(year_start_max_records=args.year_start_max_records, **options)
    elif args.backfill:
        results = []
        for first, last in windows:
            try:
                results.append(sync(start=first, end=last, **options))
            except Exception as exc:
                raise RuntimeError(f"Backfill stopped at window {first}..{last}; earlier windows are committed. "
                                   f"Retry with --backfill --from-date {first} --to-date {end}") from exc
            print(json.dumps({"window": f"{first}..{last}", "retrieved": results[-1]["retrieved"],
                              "application_rows": results[-1]["application_rows"]}), flush=True)
    else:
        if rescan:
            request_rescan(options["root"], rescan)  # survives a stop anywhere below
        results = sync_daily(start=start, end=end, max_days=args.max_days,
                             window_records=args.window_records,
                             year_start_max_records=args.year_start_max_records, **options)
        if args.rescan_year_start:
            results += run_pending_rescans(year_start_max_records=args.year_start_max_records, **options)
    print(json.dumps([{"status": result["status"], "run_id": result["run_id"],
                       "window_end": result["window_end"], "retrieved": result["retrieved"],
                       "unique_ids": result["unique_ids"], "application_rows": result["application_rows"],
                       "storage_bytes": result["storage_bytes"], "changes": result["changes"]}
                      for result in results], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
