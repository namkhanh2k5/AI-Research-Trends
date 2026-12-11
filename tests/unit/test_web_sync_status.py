"""Current disclosure and sync freshness are honest and configurable."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from ai_research_trends.web import service
from ai_research_trends.web.sync_state import SyncSnapshot


def test_web_freshness_and_current_test_disclosure():
    now = datetime(2026, 11, 5, 12, tzinfo=timezone.utc)
    recent = {"last_success_at_utc": (now - timedelta(hours=12)).isoformat(), "window_end": "2026-11-04"}
    old = {"last_success_at_utc": (now - timedelta(hours=72)).isoformat(), "window_end": "2026-11-02"}
    assert service.with_freshness(recent, now=now)["stale"] is False
    assert service.with_freshness(old, now=now)["stale"] is True
    assert service.with_freshness(old, now=now, stale_after_hours=96)["stale"] is False
    # A recent success that left coverage behind (re-scanned old days, then
    # failed) is still stale.
    stuck = {"last_success_at_utc": (now - timedelta(hours=1)).isoformat(), "window_end": "2026-10-20"}
    stuck_status = service.with_freshness(stuck, now=now, stale_after_hours=360)
    assert stuck_status["stale"] is True and stuck_status["hours_since_coverage"] == 15 * 24 + 12
    assert service.with_freshness(stuck, now=now, stale_after_hours=400)["stale"] is False
    notice = service.current_2025_test_notice().lower()
    assert "evaluated once" in notice and "frozen before" in notice
    sources = [*Path("dashboard").rglob("*.py"), Path("src/ai_research_trends/web/ui.py")]
    active_app = "\n".join(path.read_text(encoding="utf-8").lower() for path in sources)
    assert "views/classify.py" in {path.relative_to("dashboard").as_posix() for path in sources[:-1]}
    for stale in ("remains sealed", "validation is pending", "has not been completed"):
        assert stale not in active_app


def test_sync_status_reads_configurable_freshness(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(service.sync_state, "read_snapshot", lambda *_: SyncSnapshot("valid", status={
        "last_success_at_utc": (now - timedelta(hours=3)).isoformat(), "window_end": str(now.date())}))
    monkeypatch.setenv("AI_TRENDS_APPLICATION_SYNC_ROOT", "no-such-folder")
    monkeypatch.setenv("AI_TRENDS_SYNC_STALE_HOURS", "2")
    assert service.sync_status()["stale"] is True
    monkeypatch.setenv("AI_TRENDS_SYNC_STALE_HOURS", "not-a-number")
    assert service.sync_status()["stale"] is False
    with pytest.raises(ValueError, match="timezone-aware"):
        service.with_freshness({"last_success_at_utc": "2026-11-05T12:00:00", "window_end": "2026-11-05"})


def test_synced_search_filters_sorts_and_pages(tmp_path):
    import pandas as pd

    rows = [{"work_id": f"https://openalex.org/W{i}", "title": title, "publication_date": day,
             "publication_year": 2026, "work_type": kind, "doi": None,
             "primary_topic_id": f"https://openalex.org/{topic}", "cited_by_count": cited,
             "abstract": "not loaded", "first_seen_at_utc": "x", "last_seen_at_utc": "x"}
            for i, (title, day, kind, topic, cited) in enumerate([
                ("Image segmentation at scale", "2026-03-02", "article", "T10052", 5),
                ("Segmentation of satellite images", "2026-11-20", "preprint", "T10052", 0),
                ("Language models for translation", "2026-11-21", "article", "T10028", 9),
                ("Vision transformers revisited", "2026-01-01", "article", "T10052", 1),
                ("Graph learning in January", "2026-01-15", "article", "T10028", 2)])]
    path = tmp_path / "application_works.parquet"
    pd.DataFrame(rows).to_parquet(path)
    frame = service.load_synced_works(path)
    assert "abstract" not in frame
    result = service.search_synced(frame, keyword="SEGMENTATION")
    assert result["total"] == 2 and result["items"][0]["publication_date"] == "2026-11-20"
    assert service.search_synced(frame, topic_id="T10028")["total"] == 2
    assert service.search_synced(frame, month="2026-03")["items"][0]["title"] == "Image segmentation at scale"
    assert service.search_synced(frame, work_type="preprint")["total"] == 1
    assert service.search_synced(frame, sort="citations_desc")["items"][0]["cited_by_count"] == 9
    # Works dated 1 January (mostly year-only in OpenAlex) are kept out of January.
    assert sorted(frame.month.unique()) == ["2026-01", "2026-01-01", "2026-03", "2026-11"]
    assert [x["title"] for x in service.search_synced(frame, month="2026-01")["items"]] == ["Graph learning in January"]
    assert service.search_synced(frame, month="2026-01-01")["items"][0]["publication_date"] == "2026-01-01"
    paged = service.search_synced(frame, page=2, page_size=2)
    assert paged["total"] == 5 and len(paged["items"]) == 2
    with pytest.raises(ValueError):
        service.search_synced(frame, sort="random")


def test_sync_verification_is_cached_until_a_checked_file_changes(tmp_path, monkeypatch):
    run = tmp_path / "runs" / "sync_1"
    (run / "index").mkdir(parents=True)
    for name in ("manifest.json", "index/manifest.json", "index/papers.parquet", "index/matrix.npz",
                 "index/vectorizer.json", "application_works.parquet"):
        (run / name).write_text("x")
    (tmp_path / "state.json").write_text(json.dumps({
        "run_id": "sync_1", "index": str(run / "index"), "application_works": str(run / "application_works.parquet")}))
    calls = []
    monkeypatch.setattr(service.sync_state, "read_snapshot",
                        lambda root: calls.append(root) or SyncSnapshot("invalid", reason=str(len(calls))))
    service._VERIFIED_SNAPSHOT.clear()
    assert service._verified_snapshot(tmp_path).reason == "1"
    assert service._verified_snapshot(tmp_path).reason == "1" and len(calls) == 1
    (run / "application_works.parquet").write_text("changed")
    assert service._verified_snapshot(tmp_path).reason == "2"
    # A missing file is part of the key, so a damaged snapshot is not hashed on every page view either.
    (run / "index/matrix.npz").unlink()
    assert service._verified_snapshot(tmp_path).reason == "3"
    assert service._verified_snapshot(tmp_path).reason == "3" and len(calls) == 3
