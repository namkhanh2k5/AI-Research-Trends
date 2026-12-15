"""No OpenAlex calls, sealed-test access, or model retraining in these tests."""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import joblib

from ai_research_trends.file_io import file_sha256
from ai_research_trends.ml.model_activation import (
    StaleCandidate, active_model, model_lock, promote, rollback, verify_candidate,
)
from ai_research_trends.ml.quarterly_refresh import evaluate_promotion, split_recent_holdout
from ai_research_trends.ml.quarterly_refresh import DEFAULT_OUTPUT, _source_rows, main as refresh_main, run
from ai_research_trends.ml.topic_final_validation import make_pipeline
from ai_research_trends.web.service import artifact_paths, model_activation_status
from ai_research_trends.web.sync_state import SyncSnapshot


def bundle(root: Path, web: Path, *, name: str = "candidate_20261001_20261231",
           after: Path | None = None) -> Path:
    """A passed candidate judged against ``after`` (``None``: the frozen model)."""
    path = root / name
    path.mkdir(parents=True)
    web.mkdir(parents=True, exist_ok=True)
    (web / "manifest.json").write_text("{}")
    config = {"model_version": name, "model_family": "linear_svm", "score_method": "svm_margin",
              "classes": [f"https://openalex.org/T{i}" for i in range(14)],
              "threshold": 0.2, "confirmation_floor": 0.1,
              "catalogue_version": "test-fourteen-topics", "score_interpretation": "SVM margin"}
    (path / "frozen_config.json").write_text(json.dumps(config))
    (path / "topic_catalogue.json").write_text(json.dumps(
        {f"T{i}": {"topic_name": f"Topic {i}"} for i in range(14)}))
    (path / "model.joblib").write_bytes(b"fixture; never deserialized")
    files = {p.name: {"sha256": file_sha256(p), "bytes": p.stat().st_size}
             for p in path.iterdir()}
    (path / "manifest.json").write_text(json.dumps({"bundle_kind": "quarterly_refresh",
        "status": "complete", "promotion_gate_passed": True,
        "web_manifest_sha256": file_sha256(web / "manifest.json"),
        "scored_against": {"directory": after.name if after else None,
                           "manifest_sha256": file_sha256(after / "manifest.json") if after else None},
        "files": files}))
    return path


def test_promotion_changes_only_pointer_and_verifies_before_switch(tmp_path, monkeypatch):
    root, web = tmp_path / "models", tmp_path / "web"
    first = bundle(root, web)
    assert active_model(root, web) is None
    promote(root, first, web)
    assert active_model(root, web) == first
    original_pointer = (root / "active.json").read_bytes()
    second = bundle(root, web, name="candidate_20270101_20270331", after=first)
    (second / "model.joblib").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="checksum"):
        promote(root, second, web)
    assert (root / "active.json").read_bytes() == original_pointer
    assert active_model(root, web) == first
    monkeypatch.setenv("AI_TRENDS_MODEL_REFRESH_ROOT", str(root))
    monkeypatch.setenv("AI_TRENDS_WEB_DATA", str(web))
    assert artifact_paths()[1] == first


def test_atomic_pointer_failure_keeps_previous_model(tmp_path, monkeypatch):
    root, web = tmp_path / "models", tmp_path / "web"
    first = bundle(root, web)
    promote(root, first, web)
    second = bundle(root, web, name="candidate_20270101_20270331", after=first)
    prior = (root / "active.json").read_bytes()
    def interrupted(*_args):
        raise OSError("simulated atomic replacement failure")
    monkeypatch.setattr("ai_research_trends.ml.model_activation.os.replace", interrupted)
    with pytest.raises(OSError, match="simulated"):
        promote(root, second, web)
    assert (root / "active.json").read_bytes() == prior
    assert not list(root.glob(".active*"))


def test_corrupt_pointer_falls_back_with_visible_warning(tmp_path, monkeypatch):
    root, web = tmp_path / "models", tmp_path / "web"
    first = bundle(root, web)
    promote(root, first, web)
    (first / "model.joblib").write_bytes(b"damaged after promotion")
    monkeypatch.setenv("AI_TRENDS_MODEL_REFRESH_ROOT", str(root))
    monkeypatch.setenv("AI_TRENDS_WEB_DATA", str(web))
    status = model_activation_status()
    assert status["active"] is False and "checksum" in status["warning"]
    with pytest.warns(RuntimeWarning, match="frozen model"):
        assert artifact_paths()[1] != first


def test_pointer_rejects_path_traversal_and_failed_gate(tmp_path):
    root, web = tmp_path / "models", tmp_path / "web"
    candidate = bundle(root, web)
    data = json.loads((candidate / "manifest.json").read_text())
    data["promotion_gate_passed"] = False
    (candidate / "manifest.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="gate"):
        verify_candidate(candidate, web)
    with pytest.raises(ValueError, match="gate"):
        promote(root, candidate, web)
    assert not (root / "active.json").exists()
    (root / "active.json").write_text('{"directory":"../outside"}')
    with pytest.raises(ValueError, match="Unsafe"):
        active_model(root, web)


def test_web_loader_uses_verified_promoted_bundle(tmp_path, monkeypatch):
    from ai_research_trends.web.service import load_model

    root, web = tmp_path / "models", tmp_path / "web"
    candidate = bundle(root, web)
    class FakeModel:
        named_steps = {"model": type("Classes", (), {"classes_": [f"https://openalex.org/T{i}"
                                                            for i in range(14)]})()}
        def decision_function(self, texts):
            return np.array([[0.5] + [0.0] * 13 for _ in texts])
    monkeypatch.setattr("ai_research_trends.ml.model_activation.joblib.load", lambda _: FakeModel())
    monkeypatch.setattr("ai_research_trends.ml.model_activation.ResearchData", lambda _: object())
    service = load_model(candidate, web)
    result = service.place_research_draft("Test research", "This is a sufficiently long abstract about a research method and its evaluation in a scientific paper.")
    assert result["model_version"] == candidate.name
    assert result["automatic_placement"] is False
    assert result["requires_user_confirmation"] is True


def test_deterministic_disjoint_recent_splits_and_support():
    rows = []
    classes = [f"https://openalex.org/T{i}" for i in range(14)]
    outside = "https://openalex.org/T99999"
    for topic in classes + [outside]:
        for i in range(44 if topic == outside else 12):
            rows.append({"work_id": f"{topic}-{i}", "primary_topic_id": topic,
                         "text": f"paper {topic} {i}"})
    frame = pd.DataFrame(rows)
    first = split_recent_holdout(frame, classes)
    second = split_recent_holdout(frame.sample(frac=1, random_state=3), classes)
    assert [set(part.work_id) for part in first] == [set(part.work_id) for part in second]
    assert not set(first[0].work_id) & set(first[1].work_id)
    unknown = pd.DataFrame([{"work_id": "unknown", "primary_topic_id": None, "text": "unknown"}])
    assert sum(len(part) for part in split_recent_holdout(pd.concat([frame, unknown]), classes)) == len(frame)
    with pytest.raises(ValueError, match="Duplicate"):
        split_recent_holdout(pd.concat([frame, frame.iloc[:1]]), classes)


def test_open_set_calibration_does_not_use_evaluation_labels_to_set_threshold():
    classes = ["A", "B"]
    cal = pd.DataFrame({"text": [f"cal-{i}" for i in range(40)],
                        "primary_topic_id": ["A"] * 10 + ["B"] * 10 + ["OTHER"] * 20})
    eva = pd.DataFrame({"text": [f"eval-{i}" for i in range(40)],
                        "primary_topic_id": ["A"] * 10 + ["B"] * 10 + ["OTHER"] * 20})
    class MockModel:
        def decision_function(self, text):
            return np.array([[0.8, 0.1] if int(t.rsplit("-", 1)[1]) < 20 else [0.1, 0.0]
                             for t in text])
        def predict(self, text):
            return np.array(["A" if int(t.rsplit("-", 1)[1]) < 10 else "B" for t in text])
    metrics, threshold, floor = evaluate_promotion(MockModel(), MockModel(), cal, eva, classes, 0.5)
    assert threshold > 0.1 and floor < threshold
    assert metrics["promotion_gate_passed"]
    changed = eva.copy()
    changed.loc[:9, "primary_topic_id"] = "OTHER"
    changed.loc[20:29, "primary_topic_id"] = "A"
    _, changed_threshold, _ = evaluate_promotion(MockModel(), MockModel(), cal, changed, classes, 0.5)
    assert changed_threshold == threshold
    cal["work_id"] = [f"work-{i}" for i in range(len(cal))]
    eva["work_id"] = [f"work-{i}" for i in range(len(eva))]
    with pytest.raises(ValueError, match="overlap"):
        evaluate_promotion(MockModel(), MockModel(), cal, eva, classes, 0.5)


def test_open_set_gate_blocks_excess_false_acceptance():
    classes = ["A", "B"]
    cal = pd.DataFrame({"text": [f"cal-{i}" for i in range(40)],
                        "primary_topic_id": ["A"] * 10 + ["B"] * 10 + ["OTHER"] * 20})
    eva = pd.DataFrame({"text": [f"eval-{i}" for i in range(40)],
                        "primary_topic_id": ["A"] * 10 + ["B"] * 10 + ["OTHER"] * 20})
    class Candidate:
        def decision_function(self, texts):
            return np.array([[0.8, 0.0] if t.startswith("eval-") else [0.1, 0.0] for t in texts])
        def predict(self, texts):
            return np.array(["A"] * len(texts))
    class Incumbent(Candidate):
        def decision_function(self, texts):
            return np.array([[0.1, 0.0] for _ in texts])
    metrics, _, _ = evaluate_promotion(Candidate(), Incumbent(), cal, eva, classes, 0.5)
    assert metrics["candidate_outside_false_acceptance"] == 1.0
    assert not metrics["gates"]["outside_false_acceptance"]
    assert not metrics["promotion_gate_passed"]


def test_nonfinite_margin_cannot_be_promoted():
    class BadModel:
        def decision_function(self, texts):
            return np.full((len(texts), 2), np.nan)
    calibration = pd.DataFrame({"text": ["a", "b"], "primary_topic_id": ["A", "OTHER"]})
    with pytest.raises(ValueError, match="Non-finite"):
        evaluate_promotion(BadModel(), BadModel(), calibration, calibration.copy(), ["A", "B"], 0.0)


def _quarterly_fixture(tmp_path, monkeypatch, *, coverage_start="2026-08-01",
                       window_end="2026-12-31"):
    """Original training split, frozen base bundle and a synced store, no private data.

    The store holds 112 in-catalogue works from 2026-08 (new training rows),
    a full 2026-Q4 quarter and a full 2027-Q1 quarter, each with 168
    in-catalogue and 44 outside-catalogue works.
    """
    classes = [f"https://openalex.org/T{i:05d}" for i in range(14)]
    def row(topic, index, publication_date, source):
        word = f"signal{classes.index(topic)}" if topic in classes else "outsidetopic"
        return {"work_id": f"https://openalex.org/W{source}{index:05d}",
                "title": f"{word} research example {source} {index}",
                "abstract": " ".join([word, "methods", "research", "analysis"] * 10),
                "doi": None, "primary_topic_id": topic,
                "publication_date": publication_date}
    def quarter(day, source):
        rows = [row(topic, i, day, source) for topic in classes
                for i in range(classes.index(topic) * 12, classes.index(topic) * 12 + 12)]
        return rows + [row("https://openalex.org/T99999", i, day, f"{source}out") for i in range(44)]
    original = [row(topic, i, "2023-01-01", "original")
                for topic in classes for i in range(classes.index(topic) * 2, classes.index(topic) * 2 + 2)]
    before = [row(topic, i, "2026-08-01", "before")
              for topic in classes for i in range(classes.index(topic) * 8, classes.index(topic) * 8 + 8)]
    synced = before + quarter("2026-10-05", "q4") + quarter("2027-02-05", "q1")
    integrated, sync, base, output, web = [tmp_path / name for name in
                                            ("integrated", "sync", "base", "output", "web")]
    for folder in (integrated, sync, base, web):
        folder.mkdir()
    train_path, application_path = integrated / "train.parquet", sync / "works.parquet"
    pd.DataFrame(original).to_parquet(train_path)
    # The 2024 development and 2025 test tables are labelled history too.
    for name, day in (("validation_2024.parquet", "2024-03-01"), ("test_2025_sealed.parquet", "2025-03-01")):
        pd.DataFrame([row(topic, i, day, name[:4]) for topic in classes
                      for i in range(classes.index(topic), classes.index(topic) + 1)]).to_parquet(integrated / name)
    pd.DataFrame(synced).to_parquet(application_path)
    run_manifest = sync / "runs" / "sync_20260801T000000Z_fixture" / "manifest.json"
    run_manifest.parent.mkdir(parents=True)
    run_manifest.write_text(json.dumps({"status": "complete", "window_start": coverage_start,
                                        "window_end": window_end}))
    split = {"status": "complete", "outputs": {
        name: {"sha256": file_sha256(integrated / name)}
        for name in ("train.parquet", "validation_2024.parquet", "test_2025_sealed.parquet")}}
    (integrated / "split_manifest.json").write_text(json.dumps(split))
    fit, _, _ = _source_rows(pd.DataFrame(original), pd.DataFrame(synced),
                             date(2026, 10, 1), date(2026, 12, 31), set(classes))
    baseline = make_pipeline("linear_svm", 1.0).fit(fit.text.tolist(), fit.primary_topic_id.tolist())
    joblib.dump(baseline, base / "model.joblib")
    config = {"model_family": "linear_svm", "selected_parameter": {"model__C": 1.0},
              "classes": classes, "threshold": -1.0, "confirmation_floor": -1.1,
              "model_version": "baseline", "catalogue_version": "test", "score_method": "svm_margin",
              "score_interpretation": "SVM margin"}
    (base / "frozen_config.json").write_text(json.dumps(config))
    (base / "topic_catalogue.json").write_text(json.dumps(
        {topic.rsplit("/", 1)[-1]: {"topic_name": topic} for topic in classes}))
    (web / "manifest.json").write_text("{}")
    (base / "manifest.json").write_text(json.dumps({"status": "complete",
        "integrated_manifest_sha256": file_sha256(integrated / "split_manifest.json"),
        "web_manifest_sha256": file_sha256(web / "manifest.json"),
        "files": {p.name: {"sha256": file_sha256(p)} for p in base.iterdir()}}))
    state = {"window_end": window_end, "application_works": str(application_path),
             "application_sha256": file_sha256(application_path)}
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.read_snapshot",
                        lambda _: SyncSnapshot("valid", status=state))
    return sync, integrated, base, output, web, state


def _fake_gate(calls, *, fail_threshold=None):
    """Stand-in for the open-set gate; the real gate has its own tests above.

    Records each incumbent threshold, and fails when it equals ``fail_threshold``.
    """
    def gate(_candidate, _incumbent, _cal, _eva, _classes, incumbent_threshold):
        calls.append(incumbent_threshold)
        passed = incumbent_threshold != fail_threshold
        return ({"promotion_gate_passed": passed, "gates": {"fixture_gate": passed},
                 "incumbent_macro_f1": 0.9, "incumbent_outside_false_acceptance": 0.2,
                 "incumbent_correct_accepted": 0.3}, 0.2, 0.1)
    return gate


def test_quarterly_run_packages_and_activates_a_passed_model(tmp_path, monkeypatch):
    """Exercise train -> gated bundle -> pointer, without historical private data."""
    sync, integrated, base, output, web, _ = _quarterly_fixture(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.evaluate_promotion", _fake_gate(calls))
    result = run(sync, integrated, base, output, date(2027, 1, 15),
                 execute=True, promote_on_pass=True, web_dir=web)
    assert result["promotion_gate_passed"] and result["deployed"], result
    assert result["incumbent_kind"] == "frozen_original" and calls == [-1.0]
    assert set(result["training_sources_sha256"]) == {
        "train.parquet", "validation_2024.parquet", "test_2025_sealed.parquet"}
    config = json.loads((Path(result["output_dir"]) / "frozen_config.json").read_text())
    assert "2020-2025" in config["training_source"] and "final_2025_test" not in config
    assert active_model(output, web) == Path(result["output_dir"])
    assert len(list(output.glob("candidate_*"))) == 1
    # The daily retry window must not retrain a quarter that already has a candidate.
    again = run(sync, integrated, base, output, date(2027, 1, 16),
                execute=True, promote_on_pass=True, web_dir=web)
    assert again["status"] == "already_attempted" and not again["deployed"]
    assert calls == [-1.0] and len(list(output.glob("candidate_*"))) == 1


def test_partial_quarter_is_recorded_once_as_a_skip(tmp_path, monkeypatch):
    """A store that starts mid-quarter cannot heal by retrying: skip, record, stop."""
    sync, integrated, base, output, web, _ = _quarterly_fixture(
        tmp_path, monkeypatch, coverage_start="2026-11-03")
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.evaluate_promotion",
                        lambda *_: pytest.fail("A partial quarter must not be evaluated"))
    result = run(sync, integrated, base, output, date(2027, 1, 15),
                 execute=True, promote_on_pass=True, web_dir=web)
    assert result["status"] == "skipped" and not result["deployed"]
    assert "2026-11-03" in result["reason"] and "quarter start 2026-10-01" in result["reason"]
    record = json.loads((output / "skipped_20261001_20261231.json").read_text())
    assert record["status"] == "skipped" and record["historical_training_years"] == "2020-2025"
    assert not list(output.glob("candidate_*")) and active_model(output, web) is None
    again = run(sync, integrated, base, output, date(2027, 1, 20),
                execute=True, promote_on_pass=True, web_dir=web)
    assert again["status"] == "already_attempted"


def test_sync_short_of_quarter_end_is_retried_not_skipped(tmp_path, monkeypatch):
    sync, integrated, base, output, web, _ = _quarterly_fixture(
        tmp_path, monkeypatch, window_end="2026-12-20")
    with pytest.raises(ValueError, match="not covered the entire prior quarter"):
        run(sync, integrated, base, output, date(2027, 1, 15),
            execute=True, promote_on_pass=True, web_dir=web)
    assert [path.name for path in output.iterdir()] == [".refresh.lock"]


def test_next_quarter_is_gated_against_active_model_and_frozen_anchor(tmp_path, monkeypatch):
    sync, integrated, base, output, web, state = _quarterly_fixture(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.evaluate_promotion", _fake_gate(calls))
    first = run(sync, integrated, base, output, date(2027, 1, 15),
                execute=True, promote_on_pass=True, web_dir=web)
    assert first["deployed"]
    state["window_end"] = "2027-03-31"
    calls.clear()
    # The candidate passes against the active model (threshold 0.2) but fails the
    # frozen anchor (threshold -1.0), so the active pointer must not move.
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.evaluate_promotion",
                        _fake_gate(calls, fail_threshold=-1.0))
    second = run(sync, integrated, base, output, date(2027, 4, 15),
                 execute=True, promote_on_pass=True, web_dir=web)
    assert calls == [0.2, -1.0]
    assert second["incumbent_kind"] == "active_quarterly"
    assert second["incumbent_model_version"] == "candidate_20261001_20261231"
    assert second["frozen_anchor"]["gates"] == {"fixture_gate": False}
    assert not second["promotion_gate_passed"] and not second["deployed"]
    assert active_model(output, web) == Path(first["output_dir"])
    assert (output / "candidate_20270101_20270331").is_dir()


def test_confirmation_band_uses_all_calibration_margins_like_the_frozen_bundle():
    """Most in-catalogue margins clear the threshold; the band must not collapse."""
    classes = ["A", "B"]
    cal = pd.DataFrame({"text": [f"cal-{i}" for i in range(40)],
                        "primary_topic_id": ["A"] * 10 + ["B"] * 10 + ["OTHER"] * 20})
    eva = cal.assign(text=[f"eval-{i}" for i in range(40)])
    class Model:
        def decision_function(self, texts):
            # In-catalogue margins 0.9..1.85 all clear the outside 80th percentile (0.55).
            return np.array([[0.9 + 0.05 * int(t.rsplit("-", 1)[1]), -5.0] if int(t.rsplit("-", 1)[1]) < 20
                             else [-1.0 + 0.08 * (int(t.rsplit("-", 1)[1]) - 20), -5.0] for t in texts])
        def predict(self, texts):
            return np.array(["A"] * len(texts))
    _, threshold, floor = evaluate_promotion(Model(), Model(), cal, eva, classes, 0.5)
    margins = Model().decision_function(cal.text.tolist()).max(axis=1)
    assert floor == pytest.approx(np.quantile(margins, 0.25))
    # The earlier rule (lower quartile of in-catalogue margins only) gave a band of width ~0.
    in_catalogue = margins[:20]
    assert np.quantile(in_catalogue, 0.25) > threshold
    assert threshold - floor > 0.3


def test_promotion_replaces_a_damaged_active_model_and_rollback_restores(tmp_path):
    root, web = tmp_path / "models", tmp_path / "web"
    first = bundle(root, web)
    second = bundle(root, web, name="candidate_20270101_20270331", after=first)
    promote(root, first, web)
    state = promote(root, second, web)
    assert state["previous_directory"] == first.name
    (second / "model.joblib").write_bytes(b"damaged after promotion")
    with pytest.raises(ValueError, match="checksum"):
        active_model(root, web)
    restored = rollback(root, web)
    assert restored["directory"] == first.name and restored["previous_directory"] == second.name
    assert "checksum" in restored["previous_invalid_reason"]
    assert active_model(root, web) == first
    # With no earlier candidate, rollback returns to the frozen model and keeps the pointer.
    (root / "active.json").write_text(json.dumps({**json.loads((root / "active.json").read_text()),
                                                  "previous_directory": None}))
    result = rollback(root, web)
    assert result["directory"] is None and active_model(root, web) is None
    assert (root / result["retired_pointer"]).exists()
    with pytest.raises(ValueError, match="already in use"):
        rollback(root, web)


def test_cli_promotes_an_existing_candidate_and_rolls_back(tmp_path, capsys):
    root, web = tmp_path / "models", tmp_path / "web"
    candidate = bundle(root, web)
    assert refresh_main(["--output-root", str(root), "--web-dir", str(web), "--promote", candidate.name]) == 0
    assert active_model(root, web) == candidate
    assert refresh_main(["--output-root", str(root), "--web-dir", str(web), "--rollback"]) == 0
    assert active_model(root, web) is None
    with pytest.raises(SystemExit):
        refresh_main(["--output-root", str(root), "--web-dir", str(web), "--promote", "../x"])
    with pytest.raises(SystemExit):
        refresh_main(["--output-root", str(root), "--promote", candidate.name, "--execute"])
    capsys.readouterr()


def test_active_model_location_does_not_depend_on_the_launch_folder():
    assert DEFAULT_OUTPUT.is_absolute()
    assert DEFAULT_OUTPUT == Path(__file__).resolve().parents[2] / "data/application/model_refresh"


def test_a_quarter_without_any_attempt_is_recorded_as_missed(tmp_path, monkeypatch):
    sync, integrated, base, output, web, state = _quarterly_fixture(tmp_path, monkeypatch)
    state["window_end"] = "2027-03-31"
    calls = []
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.evaluate_promotion", _fake_gate(calls))
    preview = run(sync, integrated, base, output, date(2027, 4, 15))
    assert preview["missed_quarters"] == ["2026-10-01..2026-12-31"] and not output.exists()
    result = run(sync, integrated, base, output, date(2027, 4, 15), execute=True)
    assert result["missed_quarters"] == ["2026-10-01..2026-12-31"]
    record = json.loads((output / "missed_20261001_20261231.json").read_text())
    assert record["status"] == "missed" and "--as-of 2027-01-15" in record["retry"]
    # The record does not block a manual attempt at the missed quarter.
    late = run(sync, integrated, base, output, date(2027, 1, 15), execute=True)
    assert late["status"] == "complete"


# ---------------------------------------------------------------- interrupted activation

def _interrupted_quarter(tmp_path, monkeypatch):
    """The timer's attempt stops after writing a passed candidate, before the pointer moves."""
    sync, integrated, base, output, web, _ = _quarterly_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.evaluate_promotion", _fake_gate([]))
    def power_cut(*_args, **_kwargs):
        raise OSError("simulated power cut before the pointer moved")
    with monkeypatch.context() as patch:
        patch.setattr("ai_research_trends.ml.quarterly_refresh.promote_locked", power_cut)
        with pytest.raises(OSError, match="power cut"):
            run(sync, integrated, base, output, date(2027, 1, 15),
                execute=True, promote_on_pass=True, web_dir=web)
    candidate = output / "candidate_20261001_20261231"
    assert candidate.is_dir() and active_model(output, web) is None
    # Any further run must reuse the candidate, never train or evaluate again.
    for name in ("evaluate_candidate", "evaluate_promotion"):
        monkeypatch.setattr(f"ai_research_trends.ml.quarterly_refresh.{name}",
                            lambda *_: pytest.fail("A quarter with a candidate must not be retrained"))
    def again(day=16):
        return run(sync, integrated, base, output, date(2027, 1, day),
                   execute=True, promote_on_pass=True, web_dir=web)
    return output, web, candidate, again


def test_an_interrupted_activation_is_finished_once_by_the_next_run(tmp_path, monkeypatch):
    output, web, candidate, again = _interrupted_quarter(tmp_path, monkeypatch)
    manifest = json.loads((candidate / "manifest.json").read_text())
    assert manifest["scored_against"] == {"directory": None, "manifest_sha256": None}
    resumed = again()
    assert resumed["status"] == "already_attempted" and resumed["activation"] == "resumed"
    assert resumed["deployed"] and active_model(output, web) == candidate
    quiet = again(17)
    assert "activation" not in quiet and not quiet["deployed"]
    log = [json.loads(line) for line in (output / "activation_log.jsonl").read_text().splitlines()]
    assert [(entry["action"], entry["directory"]) for entry in log] == [("resume", candidate.name)]


def test_a_candidate_judged_against_another_model_is_stale(tmp_path, monkeypatch):
    output, web, candidate, again = _interrupted_quarter(tmp_path, monkeypatch)
    # Meanwhile someone activates a different model by hand.
    other = bundle(output, web, name="candidate_20260701_20260930")
    promote(output, other, web)
    result = again()
    assert result["activation"] == "stale" and not result["deployed"]
    assert "judged against the frozen original model" in result["reason"]
    assert json.loads(Path(result["stale_record"]).read_text())["candidate"] == candidate.name
    assert active_model(output, web) == other
    assert again(17)["activation"] == "stale" and active_model(output, web) == other
    # A manual promotion applies the same rule.
    with pytest.raises(StaleCandidate, match=f"but {other.name} is served now"):
        promote(output, candidate, web)
    assert active_model(output, web) == other


def test_a_rolled_back_candidate_is_not_activated_again(tmp_path, monkeypatch):
    sync, integrated, base, output, web, _ = _quarterly_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.evaluate_promotion", _fake_gate([]))
    first = run(sync, integrated, base, output, date(2027, 1, 15),
                execute=True, promote_on_pass=True, web_dir=web)
    assert first["deployed"]
    rollback(output, web)
    assert active_model(output, web) is None
    later = run(sync, integrated, base, output, date(2027, 1, 16),
                execute=True, promote_on_pass=True, web_dir=web)
    assert later["activation"].startswith("not resumed") and not later["deployed"]
    assert active_model(output, web) is None


def test_a_candidate_without_a_judged_against_record_is_refused(tmp_path):
    root, web = tmp_path / "models", tmp_path / "web"
    candidate = bundle(root, web)
    data = json.loads((candidate / "manifest.json").read_text())
    del data["scored_against"]
    (candidate / "manifest.json").write_text(json.dumps(data))
    with pytest.raises(StaleCandidate, match="does not record"):
        promote(root, candidate, web)
    assert not (root / "active.json").exists()


# ---------------------------------------------------------------- overlapping commands

def test_overlapping_refreshes_of_one_quarter_train_and_activate_once(tmp_path, monkeypatch):
    """The timer fires while a manual refresh of the same quarter is still evaluating."""
    import threading

    sync, integrated, base, output, web, _ = _quarterly_fixture(tmp_path, monkeypatch)
    evaluating, finish = threading.Event(), threading.Event()
    calls = []
    gate = _fake_gate(calls)

    def slow_gate(*arguments):
        evaluating.set()
        assert finish.wait(30)
        return gate(*arguments)
    monkeypatch.setattr("ai_research_trends.ml.quarterly_refresh.evaluate_promotion", slow_gate)

    def refresh():
        return run(sync, integrated, base, output, date(2027, 1, 15),
                   execute=True, promote_on_pass=True, web_dir=web)
    results = []
    manual = threading.Thread(target=lambda: results.append(refresh()))
    manual.start()
    assert evaluating.wait(60)
    with pytest.raises(RuntimeError, match="refresh, promotion or rollback is active"):
        refresh()
    finish.set()
    manual.join(60)
    assert results[0]["deployed"] and calls == [-1.0]
    assert [path.name for path in output.glob("candidate_*")] == ["candidate_20261001_20261231"]
    assert refresh()["status"] == "already_attempted"


def test_promotion_and_rollback_wait_their_turn_and_keep_the_pointer_history(tmp_path, monkeypatch, capsys):
    """Without the lock the second command would record a stale previous model and drop one from the history."""
    import threading

    from ai_research_trends.ml import model_activation

    root, web = tmp_path / "models", tmp_path / "web"
    first = bundle(root, web)
    second = bundle(root, web, name="candidate_20270101_20270331", after=first)
    third = bundle(root, web, name="candidate_20270401_20270630", after=second)
    promote(root, first, web)
    verifying, proceed = threading.Event(), threading.Event()
    original = model_activation.verify_candidate

    def slow_verify(directory, web_dir=None):
        if directory.name == second.name and threading.current_thread() is not threading.main_thread():
            verifying.set()
            assert proceed.wait(30)
        return original(directory, web_dir)
    monkeypatch.setattr(model_activation, "verify_candidate", slow_verify)
    timer = threading.Thread(target=lambda: promote(root, second, web))
    timer.start()
    assert verifying.wait(30)
    before = (root / "active.json").read_bytes()
    with pytest.raises(RuntimeError, match="nothing was changed"):
        promote(root, third, web)
    with pytest.raises(RuntimeError, match="nothing was changed"):
        rollback(root, web)
    assert refresh_main(["--output-root", str(root), "--web-dir", str(web), "--rollback"]) == 1
    assert "is active" in capsys.readouterr().err
    assert (root / "active.json").read_bytes() == before
    proceed.set()
    timer.join(30)
    assert json.loads((root / "active.json").read_text())["previous_directory"] == first.name
    assert promote(root, third, web)["previous_directory"] == second.name
    assert rollback(root, web)["directory"] == second.name
    assert active_model(root, web) == second


def test_model_lock_is_released_when_its_process_is_killed(tmp_path):
    import subprocess
    import sys

    script = ("import sys, time; from pathlib import Path; "
              "from ai_research_trends.ml.model_activation import model_lock\n"
              "with model_lock(Path(sys.argv[1])):\n    print('held', flush=True); time.sleep(60)")
    holder = subprocess.Popen([sys.executable, "-c", script, str(tmp_path)], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(RuntimeError, match="is active"):
            with model_lock(tmp_path):
                pass
    finally:
        holder.kill()
        holder.wait(10)
        holder.stdout.close()
    with model_lock(tmp_path):
        pass
