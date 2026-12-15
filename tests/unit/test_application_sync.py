"""Offline cursor-sync contract; no live OpenAlex access or research-file edits."""

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from ai_research_trends.crawling.openalex_client import OpenAlexError
from ai_research_trends.file_io import file_sha256
from ai_research_trends.web.paper_discovery import PaperDiscovery, build_index, verify_index
from ai_research_trends.web import sync as sync_module
from ai_research_trends.web.scheduled_sync import main as sync_if_due
from ai_research_trends.web.sync import (
    MAX_RECORDS_LIMIT, backfill_windows, daily_windows, day_cap, normalize_application_work, planned_windows,
    publication_filter, recover_unpublished, republish, sync, sync_daily, window_cap, year_start_rescan,
)
from ai_research_trends.web.sync_state import (
    SyncSnapshot, pending_rescans, published_runs, read_snapshot,
)


def status_of(root):
    """The published status; fails the test when the snapshot is not valid."""
    snapshot = read_snapshot(root)
    assert snapshot.state == "valid", snapshot
    return snapshot.status


def work(number, title, *, day="2026-01-02", abstract=True):
    return {"id": f"https://openalex.org/W{number}", "title": title,
            "abstract_inverted_index": ({"We": [0], "study": [1], "neural": [2],
                                          "translation": [3], "with": [4], "attention": [5],
                                          "models": [6], "today": [7]} if abstract else None),
            "publication_date": day, "publication_year": 2026, "type": "article",
            "is_retracted": False, "doi": None, "cited_by_count": 0,
            "primary_topic": {"id": "https://openalex.org/T10028",
                              "subfield": {"id": "https://openalex.org/subfields/1702"}}}


def page(rows, count, cursor):
    return {"meta": {"count": count, "next_cursor": cursor}, "results": rows}


class Response:
    def __init__(self, payload):
        self.content = json.dumps(payload).encode()


class Client:
    def __init__(self, pages, fail_after=None):
        self.pages = pages
        self.fail_after = fail_after
        self.calls = 0

    def request(self, path, params):
        assert path == "works"
        assert params["filter"] == publication_filter(date(2026, 1, 2), date(2026, 1, 2))
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise RuntimeError("temporary API failure")
        return Response(self.pages[params["cursor"]])


@pytest.fixture
def source(tmp_path, monkeypatch):
    original = tmp_path / "research" / "works.parquet"
    original.parent.mkdir()
    pd.DataFrame([{"work_id": "https://openalex.org/W1",
                   "title": "Original neural translation with attention models",
                   "abstract": "A study of neural translation and attention with multilingual examples and test cases.",
                   "publication_date": date(2020, 1, 2), "publication_year": 2020,
                   "work_type": "article", "doi": None,
                   "primary_topic_id": "https://openalex.org/T10028", "cited_by_count": 2}]).to_parquet(original)
    original_hash = file_sha256(original)
    (original.parent / "manifest.json").write_text(json.dumps({
        "status": "complete", "tables": {"works": {"rows": 1, "sha256": original_hash}}}))
    web = tmp_path / "web"
    web.mkdir()
    (web / "manifest.json").write_text("{}")
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.verify_web_data", lambda _: None)
    old_index = tmp_path / "old_index"
    build_index(original, web, old_index, min_df=1)
    return original, web, old_index, original_hash


def run(tmp_path, source, client, **kwargs):
    original, web, old_index, _ = source
    rebuilder = kwargs.pop("rebuild_index", lambda a, b, c, **kw:
                           build_index(a, b, c, min_df=1, **kw))
    return sync(root=tmp_path / "app", original_works=original, web_dir=web,
                original_index=old_index, client=client,
                start=date(2026, 1, 2), end=date(2026, 1, 2), per_page=1,
                max_records=10, rebuild_index=rebuilder, **kwargs)


def test_success_idempotence_and_index_contains_new_paper(tmp_path, source):
    new = work(2, "New neural translation with attention research")
    pages = {"*": page([new], 1, None)}
    first = run(tmp_path, source, Client(pages))
    assert first["status"] == "complete"
    assert first["changes"]["newly_observed_ids"] == 1
    state = status_of(tmp_path / "app")
    assert state is not None
    assert state["application_rows"] == 1
    assert state["indexed_application_works"] == 1
    assert state["index_scope"] == "historical_sample_plus_application_sync"
    assert first["storage_bytes"] > 0
    index = PaperDiscovery(Path(state["index"]))
    assert index.manifest["scope"] == "historical_sample_plus_application_sync"
    assert "https://openalex.org/W2" in index.papers.work_id.tolist()
    found = index.search("New neural translation with attention research",
                         "We study neural translation with attention models today",
                         year_min=2026, top_k=5)
    assert [item["work_id"] for item in found["items"]] == ["https://openalex.org/W2"]
    second = run(tmp_path, source, Client(pages))
    assert second["changes"]["newly_observed_ids"] == 0
    assert second["application_rows"] == 1
    assert file_sha256(source[0]) == source[3]
    assert len(list((tmp_path / "app" / "runs").iterdir())) == 2


class LookupClient:
    """Serves the 2026-01-02 window on one page and answers by-ID lookups from ``by_id``."""

    def __init__(self, window, by_id=None, *, fail_lookup=False):
        self.window, self.by_id, self.fail_lookup = window, by_id or {}, fail_lookup
        self.lookups = []

    def request(self, path, params):
        assert path == "works"
        if params["filter"].startswith("openalex:"):
            requested = params["filter"].removeprefix("openalex:").split("|")
            self.lookups.append(requested)
            if self.fail_lookup:
                raise OpenAlexError("OpenAlex request failed after retries: timeout")
            results = [self.by_id[wid] for wid in requested if wid in self.by_id]
            return Response(page(results, len(results), None))
        assert params["filter"] == publication_filter(date(2026, 1, 2), date(2026, 1, 2))
        offset = 0 if params["cursor"] == "*" else int(params["cursor"])
        end = offset + params["per_page"]
        return Response(page(self.window[offset:end], len(self.window),
                             str(end) if end < len(self.window) else None))


def _window_sync(tmp_path, source, client):
    original, web, old_index, _ = source
    return sync(root=tmp_path / "app", original_works=original, web_dir=web, original_index=old_index,
                client=client, start=date(2026, 1, 2), end=date(2026, 1, 2), per_page=100,
                max_records=10, rebuild_index=lambda a, b, c, **kw: build_index(a, b, c, min_df=1, **kw))


def _stored_ids(tmp_path):
    return sorted(pd.read_parquet(status_of(tmp_path / "app")["application_works"]).work_id)


def test_works_that_leave_a_rescanned_window_are_looked_up_before_removal(tmp_path, source):
    first = [work(n, f"Neural translation with attention study {n}") for n in (2, 3, 4, 5, 6, 7)]
    _window_sync(tmp_path, source, LookupClient(first))
    retracted = {**work(3, "Neural translation with attention study 3"), "is_retracted": True}
    moved = work(5, "Neural translation with attention study 5", day="2026-01-10")
    dataset = {**work(6, "Neural translation with attention study 6"), "type": "dataset"}
    merged_into = work(9, "Neural translation with attention study 9", day="2026-01-03")
    # W2 is still in the window; W4 was merged into W9; W7 is gone.
    client = LookupClient(first[:1], {"W3": retracted, "W5": moved, "W6": dataset, "W4": merged_into})
    result = _window_sync(tmp_path, source, client)
    assert client.lookups == [["W3", "W4", "W5", "W6", "W7"]]
    assert _stored_ids(tmp_path) == [f"https://openalex.org/W{n}" for n in (2, 5, 9)]
    recheck = result["rechecked"]
    assert recheck["missing_from_window"] == 5 and recheck["removed"] == 4
    assert recheck["removed_by_reason"] == {
        "not_found_or_merged": ["https://openalex.org/W4", "https://openalex.org/W7"],
        "out_of_scope": ["https://openalex.org/W6"], "retracted": ["https://openalex.org/W3"]}
    assert recheck["added_merge_targets"] == ["https://openalex.org/W9"]
    assert result["changes"]["removed_ids"] == 4
    store = pd.read_parquet(status_of(tmp_path / "app")["application_works"]).set_index("work_id")
    assert store.loc["https://openalex.org/W5", "publication_date"] == "2026-01-10"
    index = PaperDiscovery(Path(status_of(tmp_path / "app")["index"]))
    assert "https://openalex.org/W3" not in set(index.papers.work_id)
    assert "https://openalex.org/W9" in set(index.papers.work_id)


def test_a_failed_lookup_removes_nothing(tmp_path, source):
    first = [work(n, f"Neural translation with attention study {n}") for n in (2, 3)]
    _window_sync(tmp_path, source, LookupClient(first))
    client = LookupClient(first[:1], fail_lookup=True)
    result = _window_sync(tmp_path, source, client)
    assert result["status"] == "complete" and client.lookups == [["W3"]]
    assert "timeout" in result["rechecked"]["lookup_error"] and result["rechecked"]["removed"] == 0
    assert _stored_ids(tmp_path) == ["https://openalex.org/W2", "https://openalex.org/W3"]


def test_lookups_are_batched_by_one_hundred_ids(tmp_path, source):
    first = [work(n, f"Neural translation with attention study {n}") for n in range(1000, 1150)]
    original, web, old_index, _ = source
    sync(root=tmp_path / "app", original_works=original, web_dir=web, original_index=old_index,
         client=LookupClient(first), start=date(2026, 1, 2), end=date(2026, 1, 2), per_page=100,
         max_records=200, rebuild_index=lambda a, b, c, **kw: build_index(a, b, c, min_df=1, **kw))
    client = LookupClient([], {f"W{n}": work(n, f"Neural translation with attention study {n}")
                                for n in range(1000, 1150)})
    sync(root=tmp_path / "app", original_works=original, web_dir=web, original_index=old_index,
         client=client, start=date(2026, 1, 2), end=date(2026, 1, 2), per_page=100,
         max_records=200, rebuild_index=lambda a, b, c, **kw: build_index(a, b, c, min_df=1, **kw))
    assert [len(batch) for batch in client.lookups] == [100, 50]
    assert len(_stored_ids(tmp_path)) == 150


def test_the_store_is_written_in_small_row_groups(tmp_path, source, monkeypatch):
    import pyarrow.parquet as pq

    monkeypatch.setattr(sync_module, "ROW_GROUP_ROWS", 2)
    _window_sync(tmp_path, source, LookupClient([work(n, f"Neural translation with attention study {n}")
                                                 for n in range(2, 7)]))
    assert pq.ParquetFile(status_of(tmp_path / "app")["application_works"]).metadata.num_row_groups == 3


def test_interruption_resume_and_changed_membership_fails(tmp_path, source):
    a = work(2, "Neural translation research in visual systems")
    b = work(3, "Neural language research across data sources")
    pages = {"*": page([a], 2, "cursor2"), "cursor2": page([b], 2, None)}
    with pytest.raises(RuntimeError, match="temporary"):
        run(tmp_path, source, Client(pages, fail_after=1))
    root = tmp_path / "app"
    assert read_snapshot(root).state == "missing"
    run_dir = next((root / "runs").iterdir())
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["status"] == "incomplete" and len(manifest["pages"]) == 1
    changed = {"*": page([work(4, "Different neural translation research paper")], 2, "cursor2"),
               "cursor2": page([b], 2, None)}
    with pytest.raises(ValueError, match="membership"):
        run(tmp_path, source, Client(changed), resume=run_dir.name)
    assert read_snapshot(root).state == "missing"
    assert file_sha256(run_dir / "raw_pages/page_0001.json") == manifest["pages"][0]["sha256"]
    completed = run(tmp_path, source, Client(pages), resume=run_dir.name)
    assert completed["retrieved"] == 2
    assert completed["application_rows"] == 2


def test_failed_index_rebuild_keeps_last_good_state(tmp_path, source):
    one = {"*": page([work(2, "Neural translation and attention in research")], 1, None)}
    run(tmp_path, source, Client(one))
    previous = status_of(tmp_path / "app")
    assert previous is not None
    def fail(*args, **kwargs):
        raise RuntimeError("index build failed")
    with pytest.raises(RuntimeError, match="index build failed"):
        run(tmp_path, source, Client(one), rebuild_index=fail)
    assert status_of(tmp_path / "app") == previous
    verify_index(Path(previous["index"]))


def test_invalid_work_and_malformed_abstract_are_rejected():
    row = work(2, "Neural translation paper")
    row["is_retracted"] = True
    with pytest.raises(ValueError, match="Out-of-scope"):
        normalize_application_work(row, date(2026, 1, 2), date(2026, 1, 2), "2026-01-03T00:00:00Z")
    row["is_retracted"] = False
    row["abstract_inverted_index"] = {"duplicate": [0, 0]}
    with pytest.raises(ValueError, match="Malformed abstract"):
        normalize_application_work(row, date(2026, 1, 2), date(2026, 1, 2), "2026-01-03T00:00:00Z")
    row["abstract_inverted_index"] = None
    assert normalize_application_work(row, date(2026, 1, 2), date(2026, 1, 2), "2026-01-03T00:00:00Z")["abstract"] is None


def test_window_rejects_out_of_scope_dates():
    with pytest.raises(ValueError):
        publication_filter(date(2025, 12, 31), date(2026, 1, 1))


def test_orphan_page_is_quarantined_before_resume(tmp_path, source):
    a = work(2, "Neural translation research in visual systems")
    b = work(3, "Neural language research across data sources")
    pages = {"*": page([a], 2, "cursor2"), "cursor2": page([b], 2, None)}
    with pytest.raises(RuntimeError):
        run(tmp_path, source, Client(pages, fail_after=1))
    root = tmp_path / "app"
    run_dir = next((root / "runs").iterdir())
    (run_dir / "raw_pages/page_0002.json").write_bytes(b"partial and malformed")
    with pytest.raises(ValueError, match="Quarantined"):
        run(tmp_path, source, Client(pages), resume=run_dir.name)
    assert not (run_dir / "raw_pages/page_0002.json").exists()
    assert len(list((run_dir / "quarantine").iterdir())) == 1
    assert read_snapshot(root).state == "missing"


def test_resume_rejects_changed_population_count(tmp_path, source):
    a = work(2, "Neural translation research in visual systems")
    b = work(3, "Neural language research across data sources")
    pages = {"*": page([a], 2, "cursor2"), "cursor2": page([b], 2, None)}
    with pytest.raises(RuntimeError):
        run(tmp_path, source, Client(pages, fail_after=1))
    root = tmp_path / "app"
    run_dir = next((root / "runs").iterdir())
    changed = {"*": page([a], 3, "cursor2"), "cursor2": page([b], 3, None)}
    with pytest.raises(ValueError, match="count changed"):
        run(tmp_path, source, Client(changed), resume=run_dir.name)
    assert read_snapshot(root).state == "missing"


@pytest.mark.parametrize("snapshot", [SyncSnapshot("missing"), SyncSnapshot("invalid", reason="damaged")])
def test_web_falls_back_without_a_valid_sync(monkeypatch, tmp_path, snapshot):
    from ai_research_trends.web import service
    assert read_snapshot(tmp_path / "never_synced") == SyncSnapshot("missing")
    monkeypatch.delenv("AI_TRENDS_DISCOVERY_INDEX", raising=False)
    monkeypatch.setattr(service.sync_state, "read_snapshot", lambda *_: snapshot)
    monkeypatch.setenv("AI_TRENDS_APPLICATION_SYNC_ROOT", str(tmp_path))
    assert service.discovery_path() == service.DEFAULT_DISCOVERY
    assert service.sync_status() is None
    assert service.sync_snapshot() == snapshot


def test_daily_window_plan_is_contiguous_and_bounded():
    days = daily_windows(date(2026, 1, 2), date(2026, 1, 5))
    assert days == [date(2026, 1, 2), date(2026, 1, 3), date(2026, 1, 4), date(2026, 1, 5)]
    with pytest.raises(ValueError, match="do not skip dates"):
        daily_windows(date(2026, 1, 2), date(2026, 1, 5), max_days=3)


class DailyClient:
    def __init__(self, *, fail_day=None, oversized_day=None):
        self.fail_day = fail_day
        self.oversized_day = oversized_day
        self.calls = []

    def request(self, path, params):
        day = params["filter"].split("from_publication_date:", 1)[1][:10]
        self.calls.append(day)
        if day == self.fail_day:
            raise RuntimeError("API unavailable")
        number = int(day[-2:]) + 100
        return Response(page([work(number, f"Neural translation research on day {day}", day=day)],
                             11 if day == self.oversized_day else 1, None))


def _daily(tmp_path, source, client, start, end, **kwargs):
    original, web, old_index, _ = source
    return sync_daily(start=start, end=end, root=tmp_path / "app", original_works=original,
                      web_dir=web, original_index=old_index, client=client,
                      per_page=1, max_records=10,
                      rebuild_index=lambda a, b, c, **kw: build_index(a, b, c, min_df=1, **kw),
                      **kwargs)


def test_missed_days_stop_at_failure_and_recover_without_skipping(tmp_path, source):
    second = date(2026, 1, 3)
    third = date(2026, 1, 4)
    first = date(2026, 1, 2)
    failed = DailyClient(fail_day=str(second))
    with pytest.raises(RuntimeError, match="no later date was processed"):
        _daily(tmp_path, source, failed, first, third)
    assert failed.calls == [str(first), str(second)]
    state = status_of(tmp_path / "app")
    assert state["window_end"] == str(first)
    manifests = [json.loads(path.read_text()) for path in (tmp_path / "app/runs").glob("*/manifest.json")]
    assert sorted(item["status"] for item in manifests) == ["complete", "incomplete"]
    completed = _daily(tmp_path, source, DailyClient(), second, third)
    assert [item["window_end"] for item in completed] == [str(second), str(third)]
    state = status_of(tmp_path / "app")
    assert state["window_end"] == str(third)
    assert state["application_rows"] == 3
    assert file_sha256(source[0]) == source[3]


def test_oversized_day_does_not_advance_past_gap(tmp_path, source):
    first, second = date(2026, 1, 2), date(2026, 1, 3)
    with pytest.raises(RuntimeError, match="no later date was processed") as error:
        _daily(tmp_path, source, DailyClient(oversized_day=str(second)), first, second)
    assert f"--from-date {second} --to-date {second}" in str(error.value)
    state = status_of(tmp_path / "app")
    assert state["window_end"] == str(first)
    manifests = [json.loads(path.read_text()) for path in (tmp_path / "app/runs").glob("*/manifest.json")]
    assert any(item["status"] == "incomplete" and "exceeds max_records" in item["last_error"]
               for item in manifests)
    _daily(tmp_path, source, DailyClient(), second, second)
    assert status_of(tmp_path / "app")["window_end"] == str(second)


def test_explicit_range_cannot_skip_unpublished_days(tmp_path, source):
    first = date(2026, 1, 2)
    _daily(tmp_path, source, DailyClient(), first, first)
    with pytest.raises(RuntimeError, match="stopped at 2026-01-04") as error:
        _daily(tmp_path, source, DailyClient(), date(2026, 1, 4), date(2026, 1, 4))
    assert "skips unpublished dates" in str(error.value.__cause__)
    assert status_of(tmp_path / "app")["window_end"] == str(first)


def test_failed_lookback_does_not_regress_covered_date(tmp_path, source):
    first, covered, later = date(2026, 1, 2), date(2026, 1, 4), date(2026, 1, 5)
    _daily(tmp_path, source, DailyClient(), first, covered)
    initial = status_of(tmp_path / "app")
    assert initial["window_end"] == str(covered)
    with pytest.raises(RuntimeError, match="stopped at 2026-01-03"):
        _daily(tmp_path, source, DailyClient(fail_day="2026-01-03"), first, later)
    after_failure = status_of(tmp_path / "app")
    assert after_failure["window_end"] == str(covered)
    assert after_failure["application_rows"] == initial["application_rows"]
    _daily(tmp_path, source, DailyClient(), first, later)
    assert status_of(tmp_path / "app")["window_end"] == str(later)


def test_superseded_incomplete_run_cannot_resume_over_newer_state(tmp_path, source):
    first, second = date(2026, 1, 2), date(2026, 1, 3)
    with pytest.raises(RuntimeError, match="stopped at 2026-01-02"):
        _daily(tmp_path, source, DailyClient(fail_day=str(first)), first, first)
    root = tmp_path / "app"
    incomplete = next((root / "runs").iterdir())
    _daily(tmp_path, source, DailyClient(), first, second)
    before = status_of(root)
    with pytest.raises(ValueError, match="superseded"):
        sync(root=root, original_works=source[0], web_dir=source[1],
             original_index=source[2], client=DailyClient(),
             per_page=1, max_records=10, resume=incomplete.name)
    assert status_of(root) == before
    assert json.loads((incomplete / "manifest.json").read_text())["status"] == "incomplete"


def test_resume_after_completed_index_before_state_commit(tmp_path, source):
    pages = {"*": page([work(2, "Neural translation and attention in research")], 1, None)}
    def built_then_interrupted(a, b, c, **kwargs):
        build_index(a, b, c, min_df=1, **kwargs)
        raise RuntimeError("interrupted after index build")
    with pytest.raises(RuntimeError, match="interrupted"):
        run(tmp_path, source, Client(pages), rebuild_index=built_then_interrupted)
    root = tmp_path / "app"
    run_dir = next((root / "runs").iterdir())
    assert (run_dir / "index/manifest.json").is_file()
    assert read_snapshot(root).state == "missing"
    result = run(tmp_path, source, Client(pages), resume=run_dir.name)
    assert result["status"] == "complete"
    assert status_of(root)["run_id"] == run_dir.name


def test_empty_day_completes_without_inventing_application_papers(tmp_path, source):
    result = run(tmp_path, source, Client({"*": page([], 0, None)}))
    assert result["status"] == "complete"
    assert result["retrieved"] == 0
    assert result["application_rows"] == 0
    assert result["changes"]["newly_observed_ids"] == 0


def test_status_backfills_indexed_count_for_older_index_manifest(tmp_path, source):
    result = run(tmp_path, source, Client({"*": page([work(2, "Neural translation and attention in research")], 1, None)}))
    index_manifest = tmp_path / "app" / "runs" / result["run_id"] / "index" / "manifest.json"
    old = json.loads(index_manifest.read_text())
    old["stats"].pop("indexed_application_works")
    old["stats"].pop("indexed_historical_works")
    index_manifest.write_text(json.dumps(old))
    status = status_of(tmp_path / "app")
    assert status["application_rows"] == 1
    assert status["indexed_application_works"] == 1


def test_backfill_windows_cover_every_day_once_in_order():
    counts = {date(2026, 1, 1): 46000, date(2026, 1, 2): 700, date(2026, 1, 3): 800,
              date(2026, 1, 4): 900, date(2026, 1, 5): 100}
    windows = backfill_windows(counts, target=1600, max_records=MAX_RECORDS_LIMIT)
    assert windows == [(date(2026, 1, 1), date(2026, 1, 1)), (date(2026, 1, 2), date(2026, 1, 3)),
                       (date(2026, 1, 4), date(2026, 1, 5))]
    covered = [day for start, end in windows for day in counts if start <= day <= end]
    assert covered == sorted(counts)


def test_backfill_windows_reject_gaps_and_days_above_the_cap():
    with pytest.raises(ValueError, match="consecutive"):
        backfill_windows({date(2026, 1, 1): 1, date(2026, 1, 3): 1}, target=10, max_records=10)
    with pytest.raises(ValueError, match="above max_records"):
        backfill_windows({date(2026, 1, 1): 11}, target=10, max_records=10)
    with pytest.raises(ValueError, match="Window target"):
        backfill_windows({date(2026, 1, 1): 1}, target=11, max_records=10)
    with pytest.raises(ValueError, match="Invalid sync limits"):
        sync(root=Path("unused"), original_works=Path("unused"), web_dir=Path("unused"),
             original_index=Path("unused"), client=None, max_records=MAX_RECORDS_LIMIT + 1)


def test_planned_windows_isolate_days_above_the_daily_cap():
    days = [date(2026, 1, day) for day in range(1, 6)]
    counts = dict(zip(days, [5, 5, 50, 5, 5]))
    assert planned_windows(counts, target=10, day_cap=20) == [
        (days[0], days[1]), (days[2], days[2]), (days[3], days[4])]
    assert planned_windows(dict(zip(days, [0] * 5)), target=10, day_cap=20) == [(days[0], days[4])]


class RangeClient:
    """Serves every work in a filter's publication-date range on a single page."""

    def __init__(self, per_day, *, oversized_day=None):
        self.per_day = per_day
        self.oversized_day = oversized_day
        self.paged = []

    def _days(self, params):
        text = params["filter"]
        first = text.split("from_publication_date:", 1)[1][:10]
        last = text.split("to_publication_date:", 1)[1][:10]
        return first, last, [day for day in sorted(self.per_day) if first <= day <= last]

    def get_json(self, path, params):
        first, _, days = self._days(params)
        return {"meta": {"count": 11 if first == self.oversized_day
                         else sum(self.per_day[day] for day in days)}}

    def request(self, path, params):
        first, last, days = self._days(params)
        self.paged.append((first, last))
        rows = [work(int(day[5:7] + day[8:]) * 10 + item, f"Neural translation research on {day} item {item}", day=day)
                for day in days for item in range(self.per_day[day])]
        return Response(page(rows, 11 if self.oversized_day in days else len(rows), None))


def _grouped(tmp_path, source, client, start, end, rebuilds):
    original, web, old_index, _ = source

    def rebuild(a, b, c, **kw):
        rebuilds.append(c)
        return build_index(a, b, c, min_df=1, **kw)
    return sync_daily(start=start, end=end, root=tmp_path / "app", original_works=original,
                      web_dir=web, original_index=old_index, client=client, per_page=100,
                      max_records=10, window_records=4, rebuild_index=rebuild)


def test_regular_sync_groups_days_and_rebuilds_the_index_once_per_window(tmp_path, source):
    client = RangeClient({"2026-01-02": 2, "2026-01-03": 2, "2026-01-04": 2, "2026-01-05": 1})
    rebuilds = []
    results = _grouped(tmp_path, source, client, date(2026, 1, 2), date(2026, 1, 5), rebuilds)
    assert client.paged == [("2026-01-02", "2026-01-03"), ("2026-01-04", "2026-01-05")]
    assert len(rebuilds) == len(results) == 2
    state = status_of(tmp_path / "app")
    assert state["window_end"] == "2026-01-05"
    assert state["application_rows"] == 7


def test_grouped_sync_stops_alone_at_a_day_above_the_cap(tmp_path, source):
    client = RangeClient({f"2026-01-0{day}": 1 for day in range(2, 6)}, oversized_day="2026-01-04")
    with pytest.raises(RuntimeError, match="stopped at 2026-01-04;") as error:
        _grouped(tmp_path, source, client, date(2026, 1, 2), date(2026, 1, 5), [])
    assert "--from-date 2026-01-04 --to-date 2026-01-04" in str(error.value)
    assert "exceeds max_records" in str(error.value.__cause__)
    assert client.paged == [("2026-01-02", "2026-01-03"), ("2026-01-04", "2026-01-04")]
    assert status_of(tmp_path / "app")["window_end"] == "2026-01-03"


def test_year_start_has_its_own_cap_and_is_rescanned_outside_the_window():
    jan1 = date(2027, 1, 1)
    assert day_cap(jan1, 3000) == 3000
    assert day_cap(jan1, 3000, MAX_RECORDS_LIMIT) == MAX_RECORDS_LIMIT
    assert day_cap(date(2027, 1, 2), 3000, MAX_RECORDS_LIMIT) == 3000
    assert window_cap(date(2026, 12, 30), date(2026, 12, 31), 3000, MAX_RECORDS_LIMIT) == 6000
    assert window_cap(date(2026, 12, 31), date(2027, 1, 2), 3000, 10000) == 16000
    assert window_cap(date(2026, 12, 31), date(2027, 1, 2), 3000, MAX_RECORDS_LIMIT) == MAX_RECORDS_LIMIT
    assert year_start_rescan(date(2026, 11, 12), date(2026, 12, 9)) == date(2026, 1, 1)
    assert year_start_rescan(date(2026, 1, 1), date(2026, 1, 20)) is None
    assert year_start_rescan(date(2026, 12, 22), date(2027, 1, 5)) is None
    assert year_start_rescan(date(2027, 1, 10), date(2027, 2, 1)) == jan1


def test_regular_sync_collects_a_large_1_january_within_its_own_cap(tmp_path, source):
    original, web, old_index, _ = source
    client = RangeClient({"2026-01-01": 6, "2026-01-02": 1})
    options = dict(root=tmp_path / "app", original_works=original, web_dir=web, original_index=old_index,
                   client=client, per_page=100, max_records=5, window_records=4,
                   rebuild_index=lambda a, b, c, **kw: build_index(a, b, c, min_df=1, **kw))
    with pytest.raises(RuntimeError, match="stopped at 2026-01-01;"):
        sync_daily(start=date(2026, 1, 1), end=date(2026, 1, 2), **options)
    results = sync_daily(start=date(2026, 1, 1), end=date(2026, 1, 2), year_start_max_records=100, **options)
    assert client.paged[-2:] == [("2026-01-01", "2026-01-01"), ("2026-01-02", "2026-01-02")]
    assert [result["window_end"] for result in results] == ["2026-01-01", "2026-01-02"]
    assert status_of(tmp_path / "app")["application_rows"] == 7


class TwoDayPagedClient:
    def __init__(self, fail_after=None):
        self.calls, self.fail_after = 0, fail_after
        rows = [work(201, "Neural translation research on the second day", day="2026-01-02"),
                work(202, "Attention models for translation on the second day", day="2026-01-02"),
                work(203, "Neural translation research on the third day", day="2026-01-03")]
        self.pages = {"*": page(rows[:1], 3, "c1"), "c1": page(rows[1:2], 3, "c2"), "c2": page(rows[2:], 3, None)}

    def request(self, path, params):
        assert params["filter"] == publication_filter(date(2026, 1, 2), date(2026, 1, 3))
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise RuntimeError("temporary API failure")
        return Response(self.pages[params["cursor"]])


def test_resume_uses_the_window_cap_recorded_in_its_manifest(tmp_path, source):
    original, web, old_index, _ = source
    options = dict(root=tmp_path / "app", original_works=original, web_dir=web, original_index=old_index,
                   per_page=1, rebuild_index=lambda a, b, c, **kw: build_index(a, b, c, min_df=1, **kw))
    cap = window_cap(date(2026, 1, 2), date(2026, 1, 3), 2)
    assert cap == 4
    with pytest.raises(RuntimeError, match="temporary API failure"):
        sync(client=TwoDayPagedClient(fail_after=1), start=date(2026, 1, 2), end=date(2026, 1, 3),
             max_records=cap, **options)
    run_dir = next((tmp_path / "app/runs").iterdir())
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["status"] == "incomplete" and manifest["max_records"] == cap
    # The CLI passes the per-day --max-records unchanged on --resume.
    result = sync(client=TwoDayPagedClient(), resume=run_dir.name, max_records=2, **options)
    assert result["status"] == "complete" and result["retrieved"] == 3


def test_cli_rescans_1_january_after_the_regular_windows(tmp_path, monkeypatch, capsys):
    from datetime import datetime, timedelta, timezone

    today = datetime.now(timezone.utc).date()
    covered = max(date(2026, 1, 1), today - timedelta(days=14))
    state = {"window_end": str(covered), "last_success_at_utc": "2026-01-01T00:00:00Z"}
    result = {"status": "complete", "run_id": "sync_x", "window_end": str(today), "retrieved": 0,
              "unique_ids": 0, "application_rows": 0, "storage_bytes": 0, "changes": {}}
    regular, single = [], []
    monkeypatch.setattr(sync_module, "read_snapshot", lambda *_: SyncSnapshot("valid", status=state))
    monkeypatch.setattr("ai_research_trends.env.load_project_env", lambda *_: None)
    monkeypatch.setattr(sync_module, "OpenAlexClient", lambda: type("C", (), {"api_key": "test"})())
    monkeypatch.setattr(sync_module, "sync_daily", lambda **kw: regular.append(kw) or [dict(result)])
    monkeypatch.setattr(sync_module, "sync", lambda **kw: single.append(kw) or dict(result))
    assert sync_module.main(["--root", str(tmp_path), "--execute", "--rescan-year-start"]) == 0
    start = regular[0]["start"]
    assert start == max(date(2026, 1, 1), covered - timedelta(days=13))
    assert regular[0]["year_start_max_records"] == MAX_RECORDS_LIMIT
    expected = year_start_rescan(start, today)
    if expected is None:
        assert single == []
    else:
        assert (single[0]["start"], single[0]["end"]) == (expected, expected)
        assert single[0]["max_records"] == MAX_RECORDS_LIMIT
    capsys.readouterr()


# ---------------------------------------------------------------- snapshot states

def _complete(tmp_path, source, day=date(2026, 1, 2)):
    return _daily(tmp_path, source, DailyClient(), day, day)[0]


def _damage_store(root, state):
    with Path(state["application_works"]).open("ab") as handle:
        handle.write(b"x")


def _damage_index(root, state):
    (Path(state["index"]) / "matrix.npz").write_bytes(b"x")


def _remove_index(root, state):
    import shutil
    shutil.rmtree(state["index"])


def _cut_pointer(root, state):
    (root / "state.json").write_text((root / "state.json").read_text()[:40])


def _remove_pointer(root, state):
    (root / "state.json").unlink()


def _drop_field(root, state):
    (root / "state.json").write_text(json.dumps({k: v for k, v in state.items() if k != "index"}))


DAMAGE = [(_damage_store, "does not match its recorded SHA-256"), (_damage_index, "matrix.npz"),
          (_remove_index, "index is missing"), (_cut_pointer, "state.json is unreadable"),
          (_remove_pointer, "state.json is missing although 2 completed run"), (_drop_field, "no field 'index'")]


@pytest.mark.parametrize("damage,reason", DAMAGE, ids=[item[0].__name__.strip("_") for item in DAMAGE])
def test_damaged_snapshot_is_invalid_and_never_a_first_sync(tmp_path, source, monkeypatch, capsys, damage, reason):
    root = tmp_path / "app"
    assert read_snapshot(root) == SyncSnapshot("missing")
    first = _complete(tmp_path, source)
    _complete(tmp_path, source, date(2026, 1, 3))
    assert read_snapshot(root).state == "valid"
    damage(root, json.loads((root / "state.json").read_text()))
    snapshot = read_snapshot(root)
    assert snapshot.state == "invalid" and snapshot.status is None and reason in snapshot.reason

    runs = sorted(path.name for path in (root / "runs").iterdir())
    monkeypatch.setattr(sync_module, "OpenAlexClient", lambda: pytest.fail("no request on a damaged snapshot"))
    for command in (sync_module.main, sync_if_due):
        assert command(["--root", str(root), "--execute"]) == 1
        message = capsys.readouterr().err
        assert reason in message and first["run_id"] in message and "--republish" in message
    assert sorted(path.name for path in (root / "runs").iterdir()) == runs


def test_worker_refuses_to_start_over_when_the_pointer_is_gone(tmp_path, source):
    _complete(tmp_path, source)
    _complete(tmp_path, source, date(2026, 1, 3))
    (tmp_path / "app/state.json").unlink()
    with pytest.raises(RuntimeError, match="stopped at 2026-01-04") as error:
        _complete(tmp_path, source, date(2026, 1, 4))
    assert "although 2 completed run(s) exist" in str(error.value.__cause__)


def test_interrupted_first_sync_stays_a_first_sync(tmp_path, source):
    with pytest.raises(RuntimeError):
        _daily(tmp_path, source, DailyClient(fail_day="2026-01-02"), date(2026, 1, 2), date(2026, 1, 2))
    assert read_snapshot(tmp_path / "app") == SyncSnapshot("missing")


# ---------------------------------------------------------------- a run that finished but was not published

@pytest.fixture
def power_cut(monkeypatch):
    """Stop the process between the completed run manifest and the pointer."""
    class PowerCut(BaseException):
        pass

    def arm():
        def stop(*_args, **_kwargs):
            raise PowerCut
        original = sync_module._publish
        monkeypatch.setattr(sync_module, "_publish", stop)
        return PowerCut, lambda: monkeypatch.setattr(sync_module, "_publish", original)
    return arm


@pytest.mark.parametrize("published_before", [0, 1, 2])
def test_finished_run_is_published_after_a_stop_between_the_two_writes(tmp_path, source, power_cut,
                                                                       published_before):
    root = tmp_path / "app"
    days = [date(2026, 1, 2), date(2026, 1, 3), date(2026, 1, 4)][:published_before + 1]
    for day in days[:-1]:
        _complete(tmp_path, source, day)
    before = (root / "state.json").read_bytes() if published_before else None
    PowerCut, restore = power_cut()
    with pytest.raises(PowerCut):
        _complete(tmp_path, source, days[-1])
    restore()
    assert ((root / "state.json").read_bytes() if before else None) == before
    finished = [path.parent.name for path in (root / "runs").glob("*/manifest.json")
                if json.loads(path.read_text())["status"] == "complete"]
    assert len(finished) == len(days)

    recovered = recover_unpublished(root)
    assert recovered["window_end"] == str(days[-1]) and recovered["application_rows"] == len(days)
    assert status_of(root)["run_id"] == recovered["run_id"]
    assert recover_unpublished(root) is None  # nothing left to do
    assert len(published_runs(root, recovered["run_id"])) == len(days)


def test_failure_to_write_the_pointer_keeps_the_run_complete(tmp_path, source, monkeypatch):
    root = tmp_path / "app"
    _complete(tmp_path, source)
    original = sync_module._write_json

    def full_disk(path, value):
        if path.name == "state.json":
            raise OSError("No space left on device")
        original(path, value)
    monkeypatch.setattr(sync_module, "_write_json", full_disk)
    with pytest.raises(RuntimeError, match="stopped at 2026-01-03"):
        _complete(tmp_path, source, date(2026, 1, 3))
    assert status_of(root)["window_end"] == "2026-01-02"
    monkeypatch.setattr(sync_module, "_write_json", original)
    assert recover_unpublished(root)["window_end"] == "2026-01-03"


def test_recovery_never_replaces_a_newer_snapshot(tmp_path, source, power_cut):
    root = tmp_path / "app"
    _complete(tmp_path, source)
    PowerCut, restore = power_cut()
    with pytest.raises(PowerCut):
        _complete(tmp_path, source, date(2026, 1, 3))
    restore()
    stopped = [name for name in (path.name for path in (root / "runs").iterdir())
               if name != status_of(root)["run_id"]][0]
    newer = _daily(tmp_path, source, DailyClient(), date(2026, 1, 3), date(2026, 1, 4))[-1]
    pointer = (root / "state.json").read_bytes()
    assert recover_unpublished(root) is None
    with pytest.raises(ValueError, match="refusing to replace a newer snapshot"):
        republish(root, stopped, execute=True)
    assert (root / "state.json").read_bytes() == pointer
    # Its window is not counted as published coverage either.
    assert stopped not in published_runs(root, newer["run_id"]) and len(published_runs(root, newer["run_id"])) == 3


def test_recovery_verifies_the_run_before_publishing_it(tmp_path, source, power_cut, capsys):
    root = tmp_path / "app"
    _complete(tmp_path, source)
    PowerCut, restore = power_cut()
    with pytest.raises(PowerCut):
        _complete(tmp_path, source, date(2026, 1, 3))
    restore()
    current = status_of(root)
    stopped = next(path for path in (root / "runs").iterdir() if path.name != current["run_id"])
    (stopped / "index/vectorizer.json").write_text("{}")
    assert recover_unpublished(root) is None
    assert "cannot be recovered" in capsys.readouterr().err
    assert status_of(root) == current
    with pytest.raises(ValueError, match="vectorizer.json"):
        republish(root, stopped.name, execute=True)


def test_republish_returns_to_an_earlier_run_only_when_the_snapshot_is_damaged(tmp_path, source, capsys):
    root = tmp_path / "app"
    first = _complete(tmp_path, source)
    second = _complete(tmp_path, source, date(2026, 1, 3))
    command = ["--root", str(root), "--republish", first["run_id"]]
    assert sync_module.main([*command, "--execute"]) == 1
    assert "refusing to replace a newer snapshot" in capsys.readouterr().err
    _damage_store(root, json.loads((root / "state.json").read_text()))
    damaged = (root / "state.json").read_bytes()
    assert sync_module.main(command) == 0  # verifies only
    preview = json.loads(capsys.readouterr().out)
    assert preview["published"] is False and preview["window_end"] == "2026-01-02"
    assert (root / "state.json").read_bytes() == damaged
    assert sync_module.main([*command, "--execute"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert (root / result["kept_pointer"]).read_bytes() == damaged
    assert status_of(root)["run_id"] == first["run_id"] and status_of(root)["window_end"] == "2026-01-02"
    # The damaged run is neither recovered nor counted as published coverage.
    assert recover_unpublished(root) is None
    assert second["run_id"] not in published_runs(root, first["run_id"])
    # The next sync continues from the earlier date, so nothing is skipped.
    assert _complete(tmp_path, source, date(2026, 1, 3))["application_rows"] == 2


def test_republish_derives_coverage_for_runs_from_before_it_was_recorded(tmp_path, source):
    root = tmp_path / "app"
    runs = _daily(tmp_path, source, DailyClient(), date(2026, 1, 2), date(2026, 1, 4))
    last = _complete(tmp_path, source, date(2026, 1, 2))  # a later re-observation of an early day
    for minute, run_manifest in enumerate([*runs, last]):  # the tests finish several runs within one second
        path = root / "runs" / run_manifest["run_id"] / "manifest.json"
        manifest = {k: v for k, v in json.loads(path.read_text()).items() if k not in {"base_run", "covered_through"}}
        path.write_text(json.dumps({**manifest, "completed_at_utc": f"2026-01-05T00:0{minute}:00Z"}))
    (root / "state.json").unlink()
    assert recover_unpublished(root) is None  # without a recorded base only a person can decide
    assert republish(root, last["run_id"], execute=True)["window_end"] == "2026-01-04"
    assert len(published_runs(root, last["run_id"])) == 4


# ---------------------------------------------------------------- pending 1 January re-observation

class CalendarClient(RangeClient):
    """One work per day; requests for days in ``failing`` raise."""

    api_key = "test"

    def __init__(self, failing=()):
        super().__init__({})
        self.failing = set(failing)

    def _days(self, params):
        from datetime import timedelta
        text = params["filter"]
        first, last = (date.fromisoformat(text.split(f"{key}_publication_date:", 1)[1][:10]) for key in ("from", "to"))
        days = [str(first + timedelta(days=offset)) for offset in range((last - first).days + 1)]
        self.per_day = {**self.per_day, **{day: 1 for day in days}}
        return str(first), str(last), days

    def request(self, path, params):
        first, last, days = self._days(params)
        if self.failing & set(days):
            self.paged.append((first, last))
            raise RuntimeError("API unavailable")
        return super().request(path, params)


def _cover_until_1_march(tmp_path, source):
    original, web, old_index, _ = source
    sync_daily(start=date(2026, 1, 2), end=date(2026, 3, 1), max_days=90, root=tmp_path / "app",
               original_works=original, web_dir=web, original_index=old_index, client=CalendarClient(),
               max_records=10, window_records=40,
               rebuild_index=lambda a, b, c, **kw: build_index(a, b, c, min_df=1, **kw))


@pytest.fixture
def frozen_today(monkeypatch):
    """Run the real CLI on a chosen date, against the small test corpus."""
    import datetime as real
    from functools import partial

    from ai_research_trends.web import scheduled_sync

    def set_today(day):
        class Clock(real.datetime):
            @classmethod
            def now(cls, tz=None):
                return real.datetime(day.year, day.month, day.day, 3, 15, tzinfo=real.timezone.utc)
        monkeypatch.setattr(sync_module, "datetime", Clock)
        monkeypatch.setattr(scheduled_sync, "datetime", Clock)
    monkeypatch.setattr(sync_module, "sync", partial(
        sync, rebuild_index=lambda a, b, c, **kw: build_index(a, b, c, min_df=1, **kw)))
    monkeypatch.setattr("ai_research_trends.env.load_project_env", lambda *_: None)
    return set_today


def test_failed_1_january_rescan_is_retried_alone_at_the_next_check(tmp_path, source, monkeypatch, capsys,
                                                                   frozen_today):
    original, web, old_index, _ = source
    root = tmp_path / "app"
    monkeypatch.setattr(sync_module, "DEFAULT_WORKS", original)
    monkeypatch.setattr(sync_module, "application_artifacts",
                        lambda: {"web_data": web, "paper_discovery": old_index})
    _cover_until_1_march(tmp_path, source)

    def check(day, client):
        frozen_today(day)
        monkeypatch.setattr(sync_module, "OpenAlexClient", lambda: client)
        return sync_if_due(["--root", str(root), "--execute"])

    # Coverage ends on 1 March; the 14-day run works, then 1 January fails.
    broken = CalendarClient(failing={"2026-01-01"})
    with pytest.raises(RuntimeError, match="Re-observing 2026-01-01 failed"):
        check(date(2026, 3, 15), broken)
    assert broken.paged == [("2026-02-16", "2026-03-15"), ("2026-01-01", "2026-01-01")]
    published = status_of(root)
    assert published["window_end"] == "2026-03-15"
    record = pending_rescans(root)[date(2026, 1, 1)]
    assert record["failed_attempts"] == 1 and "API unavailable" in record["last_error"]
    assert "pending" not in json.loads((root / "state.json").read_text())

    # The next daily check is not due, but retries only the missing part.
    healthy = CalendarClient()
    assert check(date(2026, 3, 16), healthy) == 0
    assert healthy.paged == [("2026-01-01", "2026-01-01")]
    assert pending_rescans(root) == {}
    assert status_of(root)["window_end"] == "2026-03-15"
    assert status_of(root)["application_rows"] == published["application_rows"] + 1

    # With nothing pending, the following check makes no request at all.
    capsys.readouterr()
    assert check(date(2026, 3, 17), CalendarClient(failing={"2026-01-01"})) == 0
    assert json.loads(capsys.readouterr().out)["pending_rescans"] == []


def test_1_january_rescan_stays_pending_when_the_regular_windows_stop_first(tmp_path, source, monkeypatch,
                                                                           frozen_today):
    original, web, old_index, _ = source
    root = tmp_path / "app"
    monkeypatch.setattr(sync_module, "DEFAULT_WORKS", original)
    monkeypatch.setattr(sync_module, "application_artifacts",
                        lambda: {"web_data": web, "paper_discovery": old_index})
    _cover_until_1_march(tmp_path, source)
    frozen_today(date(2026, 3, 15))
    monkeypatch.setattr(sync_module, "OpenAlexClient", lambda: CalendarClient(failing={"2026-03-15"}))
    with pytest.raises(RuntimeError, match="Daily synchronization stopped"):
        sync_if_due(["--root", str(root), "--execute"])
    assert list(pending_rescans(root)) == [date(2026, 1, 1)]


def test_any_published_run_covering_the_day_clears_a_pending_rescan(tmp_path, source):
    root = tmp_path / "app"
    _complete(tmp_path, source)
    sync_module.request_rescan(root, date(2026, 1, 1))
    sync_module.request_rescan(root, date(2026, 1, 1))
    assert pending_rescans(root)[date(2026, 1, 1)]["failed_attempts"] == 0
    _complete(tmp_path, source, date(2026, 1, 3))
    assert list(pending_rescans(root)) == [date(2026, 1, 1)]
    _complete(tmp_path, source, date(2026, 1, 1))
    assert pending_rescans(root) == {}


def test_new_manifests_record_commit_environment_and_source_run(tmp_path, source):
    first = _complete(tmp_path, source)
    second = _complete(tmp_path, source, date(2026, 1, 3))
    assert first["base_run"] is None and second["base_run"]["run_id"] == first["run_id"]
    origin = second["provenance"]
    assert origin["source_runs"]["published_before"] == first["run_id"]
    assert origin["source_runs"]["original_works_sha256"] == source[3]
    assert origin["packages"]["scikit-learn"] and origin["python"].count(".") == 2
    index = json.loads((Path(second["index"]) / "manifest.json").read_text())
    assert index["provenance"]["source_runs"]["application_sync_run"] == second["run_id"]


@pytest.mark.parametrize("arguments", [["--resume", "x", "--backfill"], ["--pending-rescans", "--rescan-year-start"],
                                       ["--republish", "x", "--from-date", "2026-01-01"]])
def test_cli_rejects_modes_that_cannot_be_combined(arguments, tmp_path, capsys):
    with pytest.raises(SystemExit):
        sync_module.main(["--root", str(tmp_path), *arguments])
    capsys.readouterr()
