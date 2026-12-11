"""Offline scheduling, coverage and quarterly leakage gates."""

import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from ai_research_trends.ml.quarterly_refresh import (_source_rows, covered_from, evaluate_candidate,
                                                     prior_quarter, run)
from ai_research_trends.web.scheduled_sync import due, main as sync_if_due
from ai_research_trends.web.sync_state import SyncSnapshot


def test_fourteen_day_coverage_cadence(tmp_path, monkeypatch, capsys):
    now = datetime.now(timezone.utc)
    today = now.date()
    recent = {"window_end": str(today - timedelta(days=13)), "last_success_at_utc": now.isoformat()}
    old = {"window_end": str(today - timedelta(days=14)), "last_success_at_utc": now.isoformat()}
    assert not due(recent, now)
    assert due(old, now)
    assert due(None, now)
    with pytest.raises(ValueError):
        due({"window_end": str(today + timedelta(days=1))}, now)
    monkeypatch.setattr("ai_research_trends.web.scheduled_sync.read_snapshot",
                        lambda _: SyncSnapshot("valid", status=recent))
    monkeypatch.setattr("ai_research_trends.web.scheduled_sync.sync_main",
                        lambda _: pytest.fail("Sync must not run when not due"))
    assert sync_if_due(["--root", str(tmp_path), "--execute"]) == 0
    assert '"due": false' in capsys.readouterr().out


def test_cadence_ignores_finish_time_and_partial_runs():
    # A run that finished at 20:24 UTC is due again when the timer fires at
    # 20:15 UTC fourteen days later; comparing timestamps would wait a day.
    finished = datetime(2026, 12, 21, 20, 24, tzinfo=timezone.utc)
    status = {"window_end": "2026-12-21", "last_success_at_utc": finished.isoformat()}
    assert not due(status, datetime(2027, 1, 3, 20, 15, tzinfo=timezone.utc))
    assert due(status, datetime(2027, 1, 4, 20, 15, tzinfo=timezone.utc))
    # A run that re-scanned old days and then failed refreshes the success time
    # but not the covered date, so the next daily firing retries it.
    stuck = {"window_end": "2026-12-31", "last_success_at_utc": "2027-01-18T20:20:00+00:00"}
    assert due(stuck, datetime(2027, 1, 19, 20, 15, tzinfo=timezone.utc))


def test_scheduler_forwards_due_run(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr("ai_research_trends.web.scheduled_sync.sync_main",
                        lambda args: called.append(args) or 0)
    root = ["--root", str(tmp_path)]  # nothing was ever published here
    assert sync_if_due([*root, "--execute"]) == 0
    assert "--execute" in called[0] and "--max-days" in called[0]
    assert "--rescan-year-start" in called[0]
    assert called[0][called[0].index("--lookback-days") + 1] == "14"
    assert called[0][called[0].index("--year-start-max-records") + 1] == "60000"
    called.clear()
    assert sync_if_due([*root, "--execute", "--no-rescan-year-start"]) == 0
    assert "--rescan-year-start" not in called[0]
    called.clear()
    assert sync_if_due(root) == 0
    assert not called


def test_quarter_dates_and_dry_run_does_not_touch_data(tmp_path):
    assert prior_quarter(date(2027, 1, 15)) == (date(2026, 10, 1), date(2026, 12, 31))
    assert prior_quarter(date(2026, 11, 27)) == (date(2026, 7, 1), date(2026, 9, 30))
    result = run(tmp_path / "sync", tmp_path / "integrated", tmp_path / "model",
                 tmp_path / "out", date(2027, 1, 15))
    assert result["status"] == "dry_run"
    assert not (tmp_path / "out").exists()


def test_quarterly_train_holdout_is_temporal_and_deduplicated():
    abstract = " ".join(["Neural"] * 30)
    original = pd.DataFrame([
        {"work_id": "https://openalex.org/W1", "title": "Old title one", "abstract": abstract,
         "doi": "10.1/x", "primary_topic_id": "T1", "publication_date": "2023-01-01"},
    ])
    app = pd.DataFrame([
        {"work_id": "https://openalex.org/W2", "title": "New pre-quarter title", "abstract": abstract,
         "doi": None, "primary_topic_id": "T1", "publication_date": "2026-08-01"},
        {"work_id": "https://openalex.org/W3", "title": "Validation title", "abstract": abstract,
         "doi": None, "primary_topic_id": "T1", "publication_date": "2026-10-05"},
        {"work_id": "https://openalex.org/W4", "title": "Old title one", "abstract": abstract,
         "doi": "10.1/x", "primary_topic_id": "T1", "publication_date": "2026-10-06"},
        {"work_id": "https://openalex.org/W5", "title": "Future title", "abstract": abstract,
         "doi": None, "primary_topic_id": "T1", "publication_date": "2027-01-01"},
    ])
    fit, holdout, stats = _source_rows(original, app, date(2026, 10, 1), date(2026, 12, 31), {"T1"})
    assert set(fit.work_id) == {"https://openalex.org/W1", "https://openalex.org/W2"}
    assert set(holdout.work_id) == {"https://openalex.org/W3"}
    assert stats == {"new_fit_rows": 1, "holdout_rows": 1, "year_start_fit_rows_excluded": 0,
                     "near_duplicate_fit_rows_excluded": 0}


def test_quarterly_training_excludes_near_versions_and_undated_year_start_works():
    abstract = " ".join(["Neural"] * 30)
    def row(number, title, day, doi=None):
        return {"work_id": f"https://openalex.org/W{number}", "title": title, "abstract": abstract,
                "doi": doi, "primary_topic_id": "T1", "publication_date": day}
    original = pd.DataFrame([row(1, "Older unrelated study of graph partitioning heuristics", "2023-01-01")])
    app = pd.DataFrame([
        # A 2026 preprint and its journal version in the quarter: new DOI, one letter changed.
        row(2, "Vision transformer for low-light image enhancement in surveillance footage",
            "2026-05-04", doi="10.48550/arxiv.1"),
        row(3, "Vision transformers for low-light image enhancement in surveillance footage",
            "2026-11-02", doi="10.1000/journal.1"),
        # Year-only works are dated 1 January; their real date may be in the quarter.
        row(4, "Year only record about speech recognition benchmarks", "2026-01-01"),
        row(5, "Ordinary pre-quarter study of reinforcement learning agents", "2026-03-10"),
        row(6, "Validation study of retrieval augmented generation pipelines", "2026-10-20"),
    ])
    fit, holdout, stats = _source_rows(original, app, date(2026, 10, 1), date(2026, 12, 31), {"T1"})
    assert set(fit.work_id) == {"https://openalex.org/W1", "https://openalex.org/W5"}
    assert set(holdout.work_id) == {"https://openalex.org/W3", "https://openalex.org/W6"}
    assert stats["near_duplicate_fit_rows_excluded"] == 1
    assert stats["year_start_fit_rows_excluded"] == 1
    # In the first quarter, 1 January is inside the evaluation period, not training.
    fit_q1, holdout_q1, stats_q1 = _source_rows(original, app, date(2026, 1, 1), date(2026, 3, 31), {"T1"})
    assert stats_q1["year_start_fit_rows_excluded"] == 0
    assert "https://openalex.org/W4" in set(holdout_q1.work_id)


def test_quarterly_gate_refuses_tiny_or_uncovered_recent_data():
    fit = pd.DataFrame({"source": ["original_2020_2023"], "work_id": ["W1"],
                        "text": ["one"], "primary_topic_id": ["T1"]})
    holdout = pd.DataFrame({"work_id": ["W2"], "text": ["two"],
                            "primary_topic_id": ["T1"]})
    with pytest.raises(ValueError, match="Insufficient new"):
        evaluate_candidate(fit, holdout, ["T1"], object(), min_new=1)
    fit.loc[0, "source"] = "application_2026_plus"
    with pytest.raises(ValueError, match="does not cover"):
        evaluate_candidate(fit, holdout, ["T1", "T2"], object(), min_new=1)


def test_quarterly_execute_requires_completed_sync_coverage(tmp_path):
    with pytest.raises(ValueError, match="entire prior quarter"):
        run(tmp_path / "sync", tmp_path / "integrated", tmp_path / "model",
            tmp_path / "out", date(2027, 1, 15), execute=True)
    assert [path.name for path in (tmp_path / "out").iterdir()] == [".refresh.lock"]


def test_quarterly_execute_reports_a_damaged_snapshot(tmp_path):
    sync = tmp_path / "sync"
    sync.mkdir()
    (sync / "state.json").write_text("{")
    with pytest.raises(ValueError, match="snapshot cannot be used: state.json is unreadable"):
        run(sync, tmp_path / "integrated", tmp_path / "model", tmp_path / "out", date(2027, 1, 15), execute=True)


def test_candidate_is_judged_on_the_recent_holdout():
    classes = sorted(f"T{i}" for i in range(14))
    fit_rows = []
    holdout_rows = []
    for index, topic in enumerate(classes):
        for replica in range(3):
            fit_rows.append({"work_id": f"fit-{index}-{replica}", "source": "application_2026_plus",
                             "text": f"{topic} methods analysis {topic} topic research {replica}",
                             "primary_topic_id": topic})
        for replica in range(7):
            holdout_rows.append({"work_id": f"hold-{index}-{replica}",
                                 "text": f"{topic} methods analysis {topic} topic research {replica}",
                                 "primary_topic_id": topic})
    holdout_rows.extend({"work_id": f"outside-{index}", "text": "outside field research",
                         "primary_topic_id": "OTHER"} for index in range(2))

    class Baseline:
        def predict(self, texts):
            return [classes[0]] * len(texts)

    candidate, metrics = evaluate_candidate(pd.DataFrame(fit_rows), pd.DataFrame(holdout_rows),
                                            classes, Baseline(), min_new=1)
    assert metrics["recent_all_n"] == 100
    assert metrics["recent_selected_n"] == 98
    assert metrics["candidate_macro_f1"] > metrics["incumbent_macro_f1"]
    assert set(candidate.named_steps["model"].classes_) == set(classes)


def test_coverage_is_the_contiguous_block_ending_at_the_latest_date(tmp_path):
    def run_window(name, start, end, status="complete"):
        path = tmp_path / "runs" / f"sync_{name}" / "manifest.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"status": status, "window_start": start, "window_end": end}))
    assert covered_from(tmp_path) is None
    run_window("late", "2026-11-03", "2026-11-25")
    run_window("backfill_a", "2026-01-01", "2026-01-31")
    # A gap (February to 2 November not yet backfilled) cuts coverage.
    assert covered_from(tmp_path) == date(2026, 11, 3)
    run_window("backfill_b", "2026-02-01", "2026-11-02")
    run_window("failed", "2025-12-01", "2025-12-31", status="incomplete")
    assert covered_from(tmp_path) == date(2026, 1, 1)
