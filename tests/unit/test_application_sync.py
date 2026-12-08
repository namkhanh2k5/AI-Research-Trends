"""Offline cursor-sync contract; no live OpenAlex access or research-file edits."""

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from ai_research_trends.preprocessing.validate_tables import file_sha256
from ai_research_trends.web.paper_discovery import PaperDiscovery, build_index, verify_index
from ai_research_trends.web import sync as sync_module
from ai_research_trends.web.sync import (
    MAX_RECORDS_LIMIT, backfill_windows, daily_windows, day_cap, normalize_application_work, planned_windows,
    publication_filter, read_sync_status, sync, sync_daily, window_cap, year_start_rescan,
)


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
    state = read_sync_status(tmp_path / "app")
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


def test_interruption_resume_and_changed_membership_fails(tmp_path, source):
    a = work(2, "Neural translation research in visual systems")
    b = work(3, "Neural language research across data sources")
    pages = {"*": page([a], 2, "cursor2"), "cursor2": page([b], 2, None)}
    with pytest.raises(RuntimeError, match="temporary"):
        run(tmp_path, source, Client(pages, fail_after=1))
    root = tmp_path / "app"
    assert read_sync_status(root) is None
    run_dir = next((root / "runs").iterdir())
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["status"] == "incomplete" and len(manifest["pages"]) == 1
    changed = {"*": page([work(4, "Different neural translation research paper")], 2, "cursor2"),
               "cursor2": page([b], 2, None)}
    with pytest.raises(ValueError, match="membership"):
        run(tmp_path, source, Client(changed), resume=run_dir.name)
    assert read_sync_status(root) is None
    assert file_sha256(run_dir / "raw_pages/page_0001.json") == manifest["pages"][0]["sha256"]
    completed = run(tmp_path, source, Client(pages), resume=run_dir.name)
    assert completed["retrieved"] == 2
    assert completed["application_rows"] == 2


def test_failed_index_rebuild_keeps_last_good_state(tmp_path, source):
    one = {"*": page([work(2, "Neural translation and attention in research")], 1, None)}
    run(tmp_path, source, Client(one))
    previous = read_sync_status(tmp_path / "app")
    assert previous is not None
    def fail(*args, **kwargs):
        raise RuntimeError("index build failed")
    with pytest.raises(RuntimeError, match="index build failed"):
        run(tmp_path, source, Client(one), rebuild_index=fail)
    assert read_sync_status(tmp_path / "app") == previous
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
    assert read_sync_status(root) is None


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
    assert read_sync_status(root) is None


def test_web_falls_back_without_a_valid_sync(monkeypatch, tmp_path):
    from ai_research_trends.web import service
    assert read_sync_status(tmp_path / "never_synced") is None
    monkeypatch.delenv("AI_TRENDS_DISCOVERY_INDEX", raising=False)
    monkeypatch.setattr("ai_research_trends.web.sync.read_sync_status", lambda *_: None)
    assert service.discovery_path() == service.DEFAULT_DISCOVERY
    assert service.sync_status() is None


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
    state = read_sync_status(tmp_path / "app")
    assert state["window_end"] == str(first)
    manifests = [json.loads(path.read_text()) for path in (tmp_path / "app/runs").glob("*/manifest.json")]
    assert sorted(item["status"] for item in manifests) == ["complete", "incomplete"]
    completed = _daily(tmp_path, source, DailyClient(), second, third)
    assert [item["window_end"] for item in completed] == [str(second), str(third)]
    state = read_sync_status(tmp_path / "app")
    assert state["window_end"] == str(third)
    assert state["application_rows"] == 3
    assert file_sha256(source[0]) == source[3]


def test_oversized_day_does_not_advance_past_gap(tmp_path, source):
    first, second = date(2026, 1, 2), date(2026, 1, 3)
    with pytest.raises(RuntimeError, match="no later date was processed") as error:
        _daily(tmp_path, source, DailyClient(oversized_day=str(second)), first, second)
    assert f"--from-date {second} --to-date {second}" in str(error.value)
    state = read_sync_status(tmp_path / "app")
    assert state["window_end"] == str(first)
    manifests = [json.loads(path.read_text()) for path in (tmp_path / "app/runs").glob("*/manifest.json")]
    assert any(item["status"] == "incomplete" and "exceeds max_records" in item["last_error"]
               for item in manifests)
    _daily(tmp_path, source, DailyClient(), second, second)
    assert read_sync_status(tmp_path / "app")["window_end"] == str(second)


def test_explicit_range_cannot_skip_unpublished_days(tmp_path, source):
    first = date(2026, 1, 2)
    _daily(tmp_path, source, DailyClient(), first, first)
    with pytest.raises(RuntimeError, match="stopped at 2026-01-04") as error:
        _daily(tmp_path, source, DailyClient(), date(2026, 1, 4), date(2026, 1, 4))
    assert "skips unpublished dates" in str(error.value.__cause__)
    assert read_sync_status(tmp_path / "app")["window_end"] == str(first)


def test_failed_lookback_does_not_regress_covered_date(tmp_path, source):
    first, covered, later = date(2026, 1, 2), date(2026, 1, 4), date(2026, 1, 5)
    _daily(tmp_path, source, DailyClient(), first, covered)
    initial = read_sync_status(tmp_path / "app")
    assert initial["window_end"] == str(covered)
    with pytest.raises(RuntimeError, match="stopped at 2026-01-03"):
        _daily(tmp_path, source, DailyClient(fail_day="2026-01-03"), first, later)
    after_failure = read_sync_status(tmp_path / "app")
    assert after_failure["window_end"] == str(covered)
    assert after_failure["application_rows"] == initial["application_rows"]
    _daily(tmp_path, source, DailyClient(), first, later)
    assert read_sync_status(tmp_path / "app")["window_end"] == str(later)


def test_superseded_incomplete_run_cannot_resume_over_newer_state(tmp_path, source):
    first, second = date(2026, 1, 2), date(2026, 1, 3)
    with pytest.raises(RuntimeError, match="stopped at 2026-01-02"):
        _daily(tmp_path, source, DailyClient(fail_day=str(first)), first, first)
    root = tmp_path / "app"
    incomplete = next((root / "runs").iterdir())
    _daily(tmp_path, source, DailyClient(), first, second)
    before = read_sync_status(root)
    with pytest.raises(ValueError, match="superseded"):
        sync(root=root, original_works=source[0], web_dir=source[1],
             original_index=source[2], client=DailyClient(),
             per_page=1, max_records=10, resume=incomplete.name)
    assert read_sync_status(root) == before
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
    assert read_sync_status(root) is None
    result = run(tmp_path, source, Client(pages), resume=run_dir.name)
    assert result["status"] == "complete"
    assert read_sync_status(root) is not None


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
    status = read_sync_status(tmp_path / "app")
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
        rows = [work(int(day[-2:]) * 10 + item, f"Neural translation research on {day} item {item}", day=day)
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
    state = read_sync_status(tmp_path / "app")
    assert state["window_end"] == "2026-01-05"
    assert state["application_rows"] == 7


def test_grouped_sync_stops_alone_at_a_day_above_the_cap(tmp_path, source):
    client = RangeClient({f"2026-01-0{day}": 1 for day in range(2, 6)}, oversized_day="2026-01-04")
    with pytest.raises(RuntimeError, match="stopped at 2026-01-04;") as error:
        _grouped(tmp_path, source, client, date(2026, 1, 2), date(2026, 1, 5), [])
    assert "--from-date 2026-01-04 --to-date 2026-01-04" in str(error.value)
    assert "exceeds max_records" in str(error.value.__cause__)
    assert client.paged == [("2026-01-02", "2026-01-03"), ("2026-01-04", "2026-01-04")]
    assert read_sync_status(tmp_path / "app")["window_end"] == "2026-01-03"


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
    assert read_sync_status(tmp_path / "app")["application_rows"] == 7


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
    monkeypatch.setattr(sync_module, "read_sync_status", lambda *_: state)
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
