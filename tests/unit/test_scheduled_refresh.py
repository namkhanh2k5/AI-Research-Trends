"""Offline scheduling, coverage and quarterly leakage gates."""

import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from ai_research_trends.ml.quarterly_refresh import (_source_rows, covered_from, evaluate_candidate,
                                                     prior_quarter, run)
from ai_research_trends.web.scheduled_sync import due, main as sync_if_due


def test_fourteen_day_success_cadence(monkeypatch, capsys):
    now = datetime.now(timezone.utc)
    recent = {"last_success_at_utc": (now - timedelta(days=13)).isoformat()}
    old = {"last_success_at_utc": (now - timedelta(days=15)).isoformat()}
    assert not due(recent, now)
    assert due(old, now)
    assert due(None, now)
    with pytest.raises(ValueError):
        due({"last_success_at_utc": (now + timedelta(days=1)).isoformat()}, now)
    monkeypatch.setattr("ai_research_trends.web.scheduled_sync.read_sync_status", lambda _: recent)
    monkeypatch.setattr("ai_research_trends.web.scheduled_sync.sync_main",
                        lambda _: pytest.fail("Sync must not run when not due"))
    assert sync_if_due(["--execute"]) == 0
    assert '"due": false' in capsys.readouterr().out


def test_scheduler_forwards_due_run(monkeypatch):
    called = []
    monkeypatch.setattr("ai_research_trends.web.scheduled_sync.read_sync_status", lambda _: None)
    monkeypatch.setattr("ai_research_trends.web.scheduled_sync.sync_main",
                        lambda args: called.append(args) or 0)
    assert sync_if_due(["--execute"]) == 0
    assert "--execute" in called[0] and "--max-days" in called[0]
    called.clear()
    assert sync_if_due([]) == 0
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
    assert stats == {"new_fit_rows": 1, "holdout_rows": 1}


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
    assert not (tmp_path / "out").exists()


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
