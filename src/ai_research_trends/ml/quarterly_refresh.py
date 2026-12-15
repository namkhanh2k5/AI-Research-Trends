"""Quarterly, evaluation-gated model refresh from post-2025 sync data.

A candidate trains on every labelled 2020–2025 work of the integrated split plus
synced works published before the quarter, and is judged on the quarter itself.
It never replaces the frozen bundle: promotion changes only an atomic active
pointer after separate temporal calibration and evaluation gates. OpenAlex
topics remain silver labels.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

from ai_research_trends.file_io import atomic_write_bytes, file_sha256
from ai_research_trends.ml.final_experiments import INTEGRATED
from ai_research_trends.ml.model_activation import (
    active_model, model_lock, pointer_identity, promote, promote_locked, resume_requested_activation,
    rollback, verify_candidate,
)
from ai_research_trends.ml.integrate_topic_data import near_cross_period_risks, quality_status
from ai_research_trends.ml.topic_final_validation import make_pipeline
from ai_research_trends.ml.topic_pilot import clean_text, title_key
from ai_research_trends.provenance import run_provenance
from ai_research_trends.web.sync_state import (
    DEFAULT_ROOT, contiguous_coverage_start, published_runs, read_snapshot,
)

_REPOSITORY = Path(__file__).resolve().parents[3]
# Absolute, so the web app finds the active model whatever folder it starts from.
BASE_MODEL = _REPOSITORY / "models/topic_placement_v2"
DEFAULT_WEB_DIR = _REPOSITORY / "data/analysis/finalization_p2_web_data_20261101_v3"
# Labelled historical splits that a refresh candidate trains on (all of 2020–2025).
HISTORICAL_SPLITS = ("train.parquet", "validation_2024.parquet", "test_2025_sealed.parquet")
DEFAULT_OUTPUT = _REPOSITORY / "data/application/model_refresh"
# The first quarter the scheduled refresh attempts (on 2027-01-15); earlier
# quarters are never reported as missed.
FIRST_QUARTER_START = date(2026, 10, 1)


class RefreshSkipped(ValueError):
    """A deterministic data shortfall for this quarter; retrying will not help.

    Integrity failures and a sync that has not yet reached the quarter end stay
    plain ``ValueError`` so the daily retry window tries again.
    """


def prior_quarter(today: date) -> tuple[date, date]:
    current = date(today.year, 1 + 3 * ((today.month - 1) // 3), 1)
    end = current - timedelta(days=1)
    return date(end.year, 1 + 3 * ((end.month - 1) // 3), 1), end


def covered_from(sync_root: Path, run_id: str | None = None) -> date | None:
    """First date of the contiguous published coverage that ends at the latest date.

    The windows of the runs behind the published store (``run_id``) are merged;
    a gap (for example while an earlier range is still being backfilled) cuts
    coverage at the gap instead of hiding it.
    """
    return contiguous_coverage_start([
        (date.fromisoformat(manifest["window_start"]), date.fromisoformat(manifest["window_end"]))
        for manifest in published_runs(sync_root, run_id).values()])


def _quarter_name(start: date, end: date) -> str:
    return f"candidate_{start:%Y%m%d}_{end:%Y%m%d}"


def _skip_record(output_root: Path, start: date, end: date) -> Path:
    return output_root / f"skipped_{start:%Y%m%d}_{end:%Y%m%d}.json"


def _missed_record(output_root: Path, start: date, end: date) -> Path:
    return output_root / f"missed_{start:%Y%m%d}_{end:%Y%m%d}.json"


def missed_quarters(output_root: Path, before: date) -> list[tuple[date, date]]:
    """Quarters from ``FIRST_QUARTER_START`` up to ``before`` with no candidate or skip record."""
    missed = []
    start = FIRST_QUARTER_START
    while start < before:
        end = (date(start.year + (start.month + 2) // 12, (start.month + 2) % 12 + 1, 1)
               - timedelta(days=1))
        if not (output_root / _quarter_name(start, end)).exists() and not _skip_record(output_root, start, end).exists():
            missed.append((start, end))
        start = end + timedelta(days=1)
    return missed


def _write_json_atomic(path: Path, payload: dict) -> None:
    atomic_write_bytes(path, (json.dumps(payload, indent=2) + "\n").encode())


def _source_rows(train: pd.DataFrame, application: pd.DataFrame,
                 quarter_start: date, quarter_end: date, classes: set[str]) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Deduplicate without labels; exclude overlap with old training and across splits."""
    required = {"work_id", "title", "abstract", "doi", "primary_topic_id", "publication_date"}
    if not required.issubset(train) or not required.issubset(application):
        raise ValueError("Missing training or application columns")
    original = train[list(required)].copy()
    original["source"] = "original_2020_2025"
    recent = application[list(required)].copy()
    recent["source"] = "application_2026_plus"
    if original.work_id.duplicated().any() or recent.work_id.duplicated().any():
        raise ValueError("Duplicate Work IDs in a source")
    recent["publication_date"] = pd.to_datetime(recent.publication_date, errors="raise").dt.date
    if recent.publication_date.lt(date(2026, 1, 1)).any():
        raise ValueError("Application data contains pre-2026 publication dates")
    recent = recent.loc[recent.publication_date.le(quarter_end)].copy()
    original["publication_date"] = pd.to_datetime(original.publication_date, errors="raise").dt.date
    combined = pd.concat([original, recent], ignore_index=True)
    if combined.work_id.duplicated().any():
        # Original historical training wins; never let a later refresh cross a split.
        combined = combined.drop_duplicates("work_id", keep="first")
    combined["title_clean"] = combined.title.map(clean_text)
    combined["abstract_clean"] = combined.abstract.map(clean_text)
    # Apply the original ML cohort's 30-word/boilerplate rule to new records;
    # changing text eligibility between incumbent and challenger biases review.
    usable = [quality_status(title, abstract) == "usable" for title, abstract in
              zip(combined.title, combined.abstract)]
    combined = combined.loc[usable].copy()
    combined["doi_key"] = combined.doi.map(
        lambda x: x.strip().lower().removeprefix("https://doi.org/") if isinstance(x, str) else "")
    combined["title_key"] = combined.title_clean.map(title_key)
    # Train rows precede all evaluation rows; exact DOI/title versions never cross.
    combined = combined.sort_values(["publication_date", "work_id"], kind="stable")
    combined = combined.loc[~(combined.doi_key.ne("") & combined.doi_key.duplicated())]
    combined = combined.loc[~(combined.title_key.ne("") & combined.title_key.duplicated())]
    combined["text"] = combined.title_clean + "\n" + combined.abstract_clean
    fit = combined.loc[(combined.source.eq("original_2020_2025") |
                        combined.publication_date.lt(quarter_start)) &
                       combined.primary_topic_id.isin(classes)].copy()
    holdout = combined.loc[combined.source.eq("application_2026_plus") &
                           combined.publication_date.ge(quarter_start)].copy()
    if set(fit.work_id) & set(holdout.work_id):
        raise ValueError("Train/holdout Work ID overlap")
    # OpenAlex dates year-only works to 1 January; one of this year's may have
    # appeared inside the evaluation quarter, so it is not pre-quarter training.
    year_start = date(quarter_start.year, 1, 1)
    undated = (fit.source.eq("application_2026_plus") & fit.publication_date.eq(year_start)
               if quarter_start > year_start else pd.Series(False, index=fit.index))
    fit = fit.loc[~undated]
    # A preprint and its later journal version often differ in DOI and slightly
    # in title. As in the integrated split, the training-side record of a
    # high-similarity cross-split title pair is excluded.
    near = _near_duplicate_fit_ids(fit, holdout)
    fit = fit.loc[~fit.work_id.isin(near)].copy()
    return fit, holdout, {"new_fit_rows": int(fit.source.eq("application_2026_plus").sum()),
                          "holdout_rows": len(holdout),
                          "year_start_fit_rows_excluded": int(undated.sum()),
                          "near_duplicate_fit_rows_excluded": len(near)}


def _near_duplicate_fit_ids(fit: pd.DataFrame, holdout: pd.DataFrame) -> set[str]:
    """Training Work IDs whose title nearly matches a holdout title (similarity >= 0.96)."""
    if fit.empty or holdout.empty:
        return set()
    frame = pd.concat([fit[["work_id", "title"]].assign(split="fit"),
                       holdout[["work_id", "title"]].assign(split="holdout")], ignore_index=True)
    frame = frame.assign(version_group=frame.work_id, usable_for_ml=True)
    risks = near_cross_period_risks(frame)
    if risks.empty:
        return set()
    return (set(risks.loc[risks.split_a.eq("fit"), "work_id_a"])
            | set(risks.loc[risks.split_b.eq("fit"), "work_id_b"]))


def evaluate_candidate(fit: pd.DataFrame, holdout: pd.DataFrame, classes: list[str],
                       baseline, *, min_new: int = 100, min_holdout_per_class: int = 3) -> tuple[object, dict]:
    if int(fit.source.eq("application_2026_plus").sum()) < min_new:
        raise RefreshSkipped("Insufficient new pre-holdout training examples")
    selected = holdout.loc[holdout.primary_topic_id.isin(classes)].copy()
    support = selected.primary_topic_id.value_counts()
    if any(int(support.get(topic, 0)) < min_holdout_per_class for topic in classes):
        raise RefreshSkipped("Recent holdout does not cover all fourteen classes")
    if len(holdout) < 100 or len(selected) < 70:
        raise RefreshSkipped("Recent holdout too small for a candidate comparison")
    if set(fit.work_id) & set(holdout.work_id):
        raise ValueError("Leakage between training and holdout")
    model = make_pipeline("linear_svm", 1.0)
    model.fit(fit.text.tolist(), fit.primary_topic_id.tolist())
    if list(model.named_steps["model"].classes_) != classes:
        raise ValueError("Candidate class order differs from frozen catalogue")
    y = selected.primary_topic_id.tolist()
    incumbent = float(f1_score(y, baseline.predict(selected.text.tolist()),
                               labels=classes, average="macro", zero_division=0))
    challenger = float(f1_score(y, model.predict(selected.text.tolist()),
                                labels=classes, average="macro", zero_division=0))
    return model, {"recent_selected_n": len(selected), "recent_all_n": len(holdout),
                   "incumbent_macro_f1": incumbent, "candidate_macro_f1": challenger,
                   "candidate_not_worse_by_0_02": challenger >= incumbent - 0.02,
                   "warning": "OpenAlex silver-label agreement, not independent human semantic accuracy"}


def split_recent_holdout(holdout: pd.DataFrame, classes: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deterministic split; unlabelled/malformed topics are not outside labels."""
    if holdout.work_id.duplicated().any():
        raise ValueError("Duplicate IDs in recent holdout")
    valid_topic = holdout.primary_topic_id.map(
        lambda value: isinstance(value, str) and re.fullmatch(r"https://openalex\.org/T\d+", value) is not None)
    holdout = holdout.loc[valid_topic].copy()
    labelled = holdout.assign(_group=holdout.primary_topic_id.where(
        holdout.primary_topic_id.isin(classes), "OUTSIDE"))
    calibration, evaluation = [], []
    for _, group in labelled.groupby("_group", sort=True):
        ordered = group.assign(_hash=group.work_id.map(
            lambda item: hashlib.sha256(str(item).encode()).hexdigest()))
        ordered = ordered.sort_values(["_hash", "work_id"])
        calibration.extend(ordered.iloc[::2].index.tolist())
        evaluation.extend(ordered.iloc[1::2].index.tolist())
    cal = holdout.loc[calibration].sort_values("work_id").copy()
    eva = holdout.loc[evaluation].sort_values("work_id").copy()
    if set(cal.work_id) & set(eva.work_id):
        raise ValueError("Calibration and evaluation overlap")
    for frame in (cal, eva):
        selected = frame.primary_topic_id.isin(classes)
        if len(frame) < 100 or selected.sum() < 70 or (~selected).sum() < 20:
            raise RefreshSkipped("Recent quarter lacks independent selected/outside evaluation support")
        support = frame.loc[selected, "primary_topic_id"].value_counts()
        if any(int(support.get(topic, 0)) < 3 for topic in classes):
            raise RefreshSkipped("Recent quarter lacks three examples per class in each split")
    return cal, eva


def evaluate_promotion(candidate, incumbent, calibration: pd.DataFrame,
                       evaluation: pd.DataFrame, classes: list[str],
                       incumbent_threshold: float) -> tuple[dict, float, float]:
    """Calibrate margin on one split; apply unchanged to an independent split."""
    if ("work_id" in calibration and "work_id" in evaluation and
            set(calibration.work_id) & set(evaluation.work_id)):
        raise ValueError("Calibration/evaluation Work ID overlap")
    cal_scores = np.asarray(candidate.decision_function(calibration.text.tolist())).max(axis=1)
    if not np.isfinite(cal_scores).all() or not np.isfinite(incumbent_threshold):
        raise ValueError("Non-finite calibration margin or incumbent threshold")
    cal_outside = cal_scores[~calibration.primary_topic_id.isin(classes).to_numpy()]
    # Strictly above the 80th percentile order statistic gives <=20% empirical
    # false acceptance even when many margins are tied.
    ordered = np.sort(cal_outside)
    boundary = ordered[max(0, int(np.ceil(0.8 * len(ordered))) - 1)]
    threshold = float(np.nextafter(boundary, np.inf))
    # Same rule as the frozen bundle (final_open_set.py): the lower quartile of
    # all calibration margins. In-catalogue margins alone mostly clear the
    # threshold, which would leave no "needs confirmation" band.
    floor = float(min(np.quantile(cal_scores, 0.25), np.nextafter(threshold, -np.inf)))
    selected = evaluation.primary_topic_id.isin(classes).to_numpy()
    y = evaluation.primary_topic_id.to_numpy()
    text = evaluation.text.tolist()
    candidate_scores = np.asarray(candidate.decision_function(text)).max(axis=1)
    incumbent_scores = np.asarray(incumbent.decision_function(text)).max(axis=1)
    if not np.isfinite(candidate_scores).all() or not np.isfinite(incumbent_scores).all():
        raise ValueError("Non-finite evaluation margin")
    candidate_predictions = np.asarray(candidate.predict(text))
    incumbent_predictions = np.asarray(incumbent.predict(text))
    candidate_accept = candidate_scores >= threshold
    incumbent_accept = incumbent_scores >= incumbent_threshold
    def rate(mask: np.ndarray) -> float:
        return float(np.mean(mask))
    candidate_fpr = rate(candidate_accept[~selected])
    incumbent_fpr = rate(incumbent_accept[~selected])
    candidate_correct = rate((candidate_predictions[selected] == y[selected]) & candidate_accept[selected])
    incumbent_correct = rate((incumbent_predictions[selected] == y[selected]) & incumbent_accept[selected])
    candidate_f1 = float(f1_score(y[selected], candidate_predictions[selected],
                                  labels=classes, average="macro", zero_division=0))
    incumbent_f1 = float(f1_score(y[selected], incumbent_predictions[selected],
                                  labels=classes, average="macro", zero_division=0))
    gates = {"closed_set_macro_f1": candidate_f1 >= incumbent_f1 - 0.02,
             "outside_false_acceptance": candidate_fpr <= 0.25 and candidate_fpr <= incumbent_fpr + 0.05,
             "selected_acceptance": rate(candidate_accept[selected]) >= 0.50,
             "correct_accepted": candidate_correct >= incumbent_correct - 0.02}
    metrics = {"calibration_n": len(calibration), "evaluation_n": len(evaluation),
               "calibration_outside_n": len(cal_outside), "evaluation_outside_n": int((~selected).sum()),
               "candidate_macro_f1": candidate_f1, "incumbent_macro_f1": incumbent_f1,
               "candidate_outside_false_acceptance": candidate_fpr,
               "incumbent_outside_false_acceptance": incumbent_fpr,
               "candidate_selected_acceptance": rate(candidate_accept[selected]),
               "candidate_correct_accepted": candidate_correct,
               "incumbent_correct_accepted": incumbent_correct,
               "gates": gates, "promotion_gate_passed": all(gates.values()),
               "caution": "2026+ OpenAlex silver labels are not independent human validation"}
    return metrics, threshold, floor


def run(sync_root: Path, integrated: Path, base_dir: Path, output_root: Path,
        as_of: date, *, execute: bool = False, promote_on_pass: bool = False,
        web_dir: Path | None = None) -> dict:
    """Attempt the quarter before ``as_of`` once, or preview it without ``execute``.

    An executed attempt holds the model lock from its first check to the pointer
    change, so a timer and a manual command can neither train the same quarter
    twice nor move the active pointer underneath each other.
    """
    if not execute:
        return _run(sync_root, integrated, base_dir, output_root, as_of, execute=False,
                    promote_on_pass=promote_on_pass, web_dir=web_dir)
    with model_lock(output_root):
        return _run(sync_root, integrated, base_dir, output_root, as_of, execute=True,
                    promote_on_pass=promote_on_pass, web_dir=web_dir)


def _run(sync_root: Path, integrated: Path, base_dir: Path, output_root: Path, as_of: date, *,
         execute: bool, promote_on_pass: bool, web_dir: Path | None) -> dict:
    start, end = prior_quarter(as_of)
    run_dir = output_root / _quarter_name(start, end)
    skip_path = _skip_record(output_root, start, end)
    preview = {"quarter_start": start.isoformat(), "quarter_end": end.isoformat(),
               "execute": execute, "status": "dry_run" if not execute else "not_run"}
    # A quarter whose retry window passed without a candidate or skip record
    # (machine off, sync stuck) is recorded instead of disappearing silently.
    # The record does not block a later manual attempt with --as-of.
    missed = missed_quarters(output_root, start)
    if missed:
        preview["missed_quarters"] = [f"{a}..{b}" for a, b in missed]
        if execute:
            for a, b in missed:
                record = _missed_record(output_root, a, b)
                if not record.exists():
                    _write_json_atomic(record, {
                        "quarter_start": a.isoformat(), "quarter_end": b.isoformat(), "status": "missed",
                        "detected_at_utc": datetime.now(timezone.utc).isoformat(),
                        "detected_while_attempting": f"{start}..{end}",
                        "retry": f"openalex-refresh-model --as-of {b + timedelta(days=15)} --execute"})
    if execute and promote_on_pass and web_dir is None:
        raise ValueError("Web package path required for automatic promotion")
    if run_dir.exists() or skip_path.exists():
        # One attempt per quarter: the daily retry window must never retrain,
        # overwrite a candidate, or re-litigate a recorded data shortfall.
        result = {**preview, "status": "already_attempted", "deployed": False,
                  "output_dir": str(run_dir if run_dir.exists() else skip_path)}
        if execute and promote_on_pass and run_dir.exists():
            # The attempt that wrote the candidate may have stopped before the pointer moved.
            result.update(resume_requested_activation(output_root, run_dir, web_dir))
        return result
    if not execute:
        return preview
    snapshot = read_snapshot(sync_root)
    if snapshot.state == "invalid":
        raise ValueError(f"The published sync snapshot cannot be used: {snapshot.reason}")
    state = snapshot.status
    if state is None or date.fromisoformat(state["window_end"]) < end:
        # Transient: the 14-day sync may not have reached the quarter end yet.
        raise ValueError("Application sync has not covered the entire prior quarter"
                         + (" (nothing has been synchronized yet)" if state is None else ""))
    try:
        return _attempt(sync_root, integrated, base_dir, output_root, start, end, state,
                        preview, run_dir, promote_on_pass=promote_on_pass, web_dir=web_dir)
    except RefreshSkipped as exc:
        record = {**preview, "status": "skipped", "reason": str(exc),
                  "created_at_utc": datetime.now(timezone.utc).isoformat(),
                  "historical_training_years": "2020-2025"}
        _write_json_atomic(skip_path, record)
        return {**record, "deployed": False, "output_dir": str(skip_path)}


def _attempt(sync_root: Path, integrated: Path, base_dir: Path, output_root: Path,
             start: date, end: date, state: dict, preview: dict, run_dir: Path, *,
             promote_on_pass: bool, web_dir: Path | None) -> dict:
    split = json.loads((integrated / "split_manifest.json").read_text())
    sources = {name: integrated / name for name in HISTORICAL_SPLITS}
    if split.get("status") != "complete" or any(
            file_sha256(path) != split["outputs"][name]["sha256"] for name, path in sources.items()):
        raise ValueError("Historical labelled source checksum mismatch")
    manifest = json.loads((base_dir / "manifest.json").read_text())
    frozen = json.loads((base_dir / "frozen_config.json").read_text())
    if (manifest.get("status") != "complete" or
            file_sha256(integrated / "split_manifest.json") != manifest.get("integrated_manifest_sha256") or
            file_sha256(base_dir / "model.joblib") != manifest["files"]["model.joblib"]["sha256"] or
            file_sha256(base_dir / "frozen_config.json") != manifest["files"]["frozen_config.json"]["sha256"] or
            file_sha256(base_dir / "topic_catalogue.json") != manifest["files"]["topic_catalogue.json"]["sha256"] or
            frozen.get("model_family") != "linear_svm" or frozen.get("selected_parameter", {}).get("model__C") != 1.0):
        raise ValueError("Frozen baseline model is not the approved SVM")
    if promote_on_pass and file_sha256(web_dir / "manifest.json") != manifest["web_manifest_sha256"]:
        raise ValueError("Website data package differs from approved frozen baseline")
    classes = frozen["classes"]
    if len(classes) != 14 or len(set(classes)) != 14:
        raise ValueError("Frozen catalogue changed")
    application_path = Path(state["application_works"])
    if not application_path.resolve().is_relative_to(sync_root.resolve()):
        raise ValueError("Application source escapes sync root")
    if file_sha256(application_path) != state["application_sha256"]:
        raise ValueError("Application source checksum mismatch")
    # Raises on a corrupt pointer: never train against an unknown incumbent.
    active = active_model(output_root, web_dir)
    first = covered_from(sync_root, state.get("run_id"))
    if first is None or first > start:
        # The collector never backfills automatically, so this cannot heal by retrying.
        raise RefreshSkipped(f"Application sync coverage starts {first}, after the "
                             f"evaluation quarter start {start}; the quarter is incomplete")
    columns = ["work_id", "title", "abstract", "doi", "primary_topic_id", "publication_date"]
    original = pd.concat([pd.read_parquet(path, columns=columns) for path in sources.values()], ignore_index=True)
    application = pd.read_parquet(application_path, columns=["work_id", "title", "abstract", "doi", "primary_topic_id", "publication_date"])
    fit, holdout, counts = _source_rows(original, application, start, end, set(classes))
    calibration, evaluation = split_recent_holdout(holdout, classes)
    counts["holdout_unlabelled_or_invalid_topic_n"] = len(holdout) - len(calibration) - len(evaluation)
    frozen_model = joblib.load(base_dir / "model.joblib")
    if active is None:
        incumbent, incumbent_threshold = frozen_model, frozen["threshold"]
        incumbent_info = {"incumbent_kind": "frozen_original",
                          "incumbent_model_version": frozen.get("model_version")}
    else:
        active_config = json.loads((active / "frozen_config.json").read_text())
        incumbent = joblib.load(active / "model.joblib")  # verified by active_model
        if list(incumbent.named_steps["model"].classes_) != classes:
            raise ValueError("Active model class order differs from frozen catalogue")
        incumbent_threshold = active_config["threshold"]
        incumbent_info = {"incumbent_kind": "active_quarterly",
                          "incumbent_model_version": active_config["model_version"]}
    candidate, _ = evaluate_candidate(fit, evaluation, classes, incumbent)
    metrics, threshold, floor = evaluate_promotion(candidate, incumbent, calibration,
                                                   evaluation, classes, incumbent_threshold)
    metrics.update(incumbent_info)
    if active is not None:
        # Gate against the frozen original too, so successive promotions cannot
        # each lose a little and drift below the evaluated baseline.
        anchor, _, _ = evaluate_promotion(candidate, frozen_model, calibration,
                                          evaluation, classes, frozen["threshold"])
        metrics["frozen_anchor"] = {"macro_f1": anchor["incumbent_macro_f1"],
                                    "outside_false_acceptance": anchor["incumbent_outside_false_acceptance"],
                                    "correct_accepted": anchor["incumbent_correct_accepted"],
                                    "gates": anchor["gates"]}
        metrics["promotion_gate_passed"] = (metrics["promotion_gate_passed"]
                                            and anchor["promotion_gate_passed"])
    output_root.mkdir(parents=True, exist_ok=True)
    if run_dir.exists():
        raise FileExistsError(f"Quarterly candidate is immutable: {run_dir}")
    with tempfile.TemporaryDirectory(prefix=".quarterly_", dir=output_root) as temp:
        stage = Path(temp)
        joblib.dump(candidate, stage / "model.joblib", compress=3)
        config = {**frozen, "model_version": run_dir.name, "threshold": threshold,
                  "confirmation_floor": floor,
                  "training_source": "labelled 2020-2025 integrated split plus pre-quarter 2026+ application works",
                  "validation_source": f"disjoint calibration/evaluation in {start} to {end}"}
        config.pop("final_2025_test", None)
        config.pop("human_validation", None)
        (stage / "frozen_config.json").write_text(json.dumps(config, indent=2) + "\n")
        shutil.copyfile(base_dir / "topic_catalogue.json", stage / "topic_catalogue.json")
        files = {p.name: {"sha256": file_sha256(p), "bytes": p.stat().st_size}
                 for p in stage.iterdir() if p.is_file()}
        result = {**preview, **counts, **metrics, "status": "complete",
                  "bundle_kind": "quarterly_refresh", "model_version": run_dir.name,
                  "created_at_utc": datetime.now(timezone.utc).isoformat(),
                  "training_sources_sha256": {name: file_sha256(path) for name, path in sources.items()},
                  "application_source_sha256": file_sha256(application_path),
                  "baseline_model_sha256": file_sha256(base_dir / "model.joblib"),
                  "candidate_model_sha256": files["model.joblib"]["sha256"],
                  "web_manifest_sha256": manifest["web_manifest_sha256"],
                  "files": files, "historical_training_years": "2020-2025",
                  "promotion_requested": promote_on_pass,
                  "scored_against": pointer_identity(output_root),
                  "activation_state": "read_active_json_pointer",
                  "provenance": run_provenance({
                      "application_sync_run": state.get("run_id"),
                      "integrated_split": integrated.name, "baseline_model": base_dir.name,
                      "incumbent_model": incumbent_info["incumbent_model_version"]})}
        (stage / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")
        stage.rename(run_dir)
    if promote_on_pass and metrics["promotion_gate_passed"]:
        verify_candidate(run_dir, web_dir)
        promote_locked(output_root, run_dir, web_dir, action="promote_on_pass")
    return {**result, "deployed": promote_on_pass and metrics["promotion_gate_passed"],
            "output_dir": str(run_dir)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync-root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--integrated", type=Path, default=INTEGRATED)
    parser.add_argument("--base-model", type=Path, default=BASE_MODEL)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    parser.add_argument("--execute", action="store_true", help="Train a versioned candidate")
    parser.add_argument("--promote-on-pass", action="store_true", help="Atomically activate only if all gates pass")
    parser.add_argument("--web-dir", type=Path, default=DEFAULT_WEB_DIR)
    manual = parser.add_mutually_exclusive_group()
    manual.add_argument("--promote", metavar="CANDIDATE",
                        help="Activate an existing candidate folder under --output-root whose gates passed "
                             "(for a run made without --promote-on-pass, or an interrupted promotion)")
    manual.add_argument("--rollback", action="store_true",
                        help="Re-activate the previously active candidate, or the frozen model if none")
    args = parser.parse_args(argv)
    if args.promote or args.rollback:
        if args.execute or args.promote_on_pass:
            parser.error("--promote/--rollback cannot be combined with --execute or --promote-on-pass")
        if args.promote and Path(args.promote).name != args.promote:
            parser.error("--promote takes a candidate folder name, not a path")
    try:
        if args.promote:
            result = promote(args.output_root, args.output_root / args.promote, args.web_dir)
        elif args.rollback:
            result = rollback(args.output_root, args.web_dir)
        else:
            result = run(args.sync_root, args.integrated, args.base_model, args.output_root,
                         args.as_of, execute=args.execute, promote_on_pass=args.promote_on_pass,
                         web_dir=args.web_dir)
    except RuntimeError as exc:  # another command holds the model lock
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
