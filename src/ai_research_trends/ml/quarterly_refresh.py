"""Quarterly, evaluation-gated *candidate* retraining from post-2025 sync data.

Never reads the 2025 final test or replaces the frozen deployed bundle. A
candidate requires a complete prior quarter, genuinely new training rows and
an independent recent evaluation split. OpenAlex topics remain silver labels.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import f1_score

from ai_research_trends.ml.final_experiments import INTEGRATED
from ai_research_trends.ml.integrate_topic_data import quality_status
from ai_research_trends.ml.topic_final_validation import make_pipeline
from ai_research_trends.ml.topic_pilot import clean_text, title_key
from ai_research_trends.preprocessing.validate_tables import file_sha256
from ai_research_trends.web.sync import DEFAULT_ROOT, read_sync_status

BASE_MODEL = Path("models/topic_placement_v2")
DEFAULT_OUTPUT = Path("data/application/model_refresh")


def prior_quarter(today: date) -> tuple[date, date]:
    current = date(today.year, 1 + 3 * ((today.month - 1) // 3), 1)
    end = current - timedelta(days=1)
    return date(end.year, 1 + 3 * ((end.month - 1) // 3), 1), end


def _source_rows(train: pd.DataFrame, application: pd.DataFrame,
                 quarter_start: date, quarter_end: date, classes: set[str]) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Deduplicate without labels; exclude overlap with old training and across splits."""
    required = {"work_id", "title", "abstract", "doi", "primary_topic_id", "publication_date"}
    if not required.issubset(train) or not required.issubset(application):
        raise ValueError("Missing training or application columns")
    original = train[list(required)].copy()
    original["source"] = "original_2020_2023"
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
    fit = combined.loc[(combined.source.eq("original_2020_2023") |
                        combined.publication_date.lt(quarter_start)) &
                       combined.primary_topic_id.isin(classes)].copy()
    holdout = combined.loc[combined.source.eq("application_2026_plus") &
                           combined.publication_date.ge(quarter_start)].copy()
    if set(fit.work_id) & set(holdout.work_id):
        raise ValueError("Train/holdout Work ID overlap")
    return fit, holdout, {"new_fit_rows": int(fit.source.eq("application_2026_plus").sum()),
                          "holdout_rows": len(holdout)}


def evaluate_candidate(fit: pd.DataFrame, holdout: pd.DataFrame, classes: list[str],
                       baseline, *, min_new: int = 100, min_holdout_per_class: int = 3) -> tuple[object, dict]:
    if int(fit.source.eq("application_2026_plus").sum()) < min_new:
        raise ValueError("Insufficient new pre-holdout training examples")
    selected = holdout.loc[holdout.primary_topic_id.isin(classes)].copy()
    support = selected.primary_topic_id.value_counts()
    if any(int(support.get(topic, 0)) < min_holdout_per_class for topic in classes):
        raise ValueError("Recent holdout does not cover all fourteen classes")
    if len(holdout) < 100 or len(selected) < 70:
        raise ValueError("Recent holdout too small for a candidate comparison")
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


def run(sync_root: Path, integrated: Path, base_dir: Path, output_root: Path,
        as_of: date, *, execute: bool = False) -> dict:
    start, end = prior_quarter(as_of)
    preview = {"quarter_start": start.isoformat(), "quarter_end": end.isoformat(),
               "execute": execute, "status": "dry_run" if not execute else "not_run"}
    if not execute:
        return preview
    state = read_sync_status(sync_root)
    if state is None or date.fromisoformat(state["window_end"]) < end:
        raise ValueError("Application sync has not covered the entire prior quarter")
    split = json.loads((integrated / "split_manifest.json").read_text())
    train_path = integrated / "train.parquet"
    if split.get("status") != "complete" or file_sha256(train_path) != split["outputs"]["train.parquet"]["sha256"]:
        raise ValueError("Original training source checksum mismatch")
    manifest = json.loads((base_dir / "manifest.json").read_text())
    frozen = json.loads((base_dir / "frozen_config.json").read_text())
    if (manifest.get("status") != "complete" or
            file_sha256(integrated / "split_manifest.json") != manifest.get("integrated_manifest_sha256") or
            file_sha256(base_dir / "model.joblib") != manifest["files"]["model.joblib"]["sha256"] or
            file_sha256(base_dir / "frozen_config.json") != manifest["files"]["frozen_config.json"]["sha256"] or
            frozen.get("model_family") != "linear_svm" or frozen.get("selected_parameter", {}).get("model__C") != 1.0):
        raise ValueError("Frozen baseline model is not the approved SVM")
    classes = frozen["classes"]
    if len(classes) != 14 or len(set(classes)) != 14:
        raise ValueError("Frozen catalogue changed")
    application_path = Path(state["application_works"])
    if not application_path.resolve().is_relative_to(sync_root.resolve()):
        raise ValueError("Application source escapes sync root")
    if file_sha256(application_path) != state["application_sha256"]:
        raise ValueError("Application source checksum mismatch")
    original = pd.read_parquet(train_path, columns=["work_id", "title", "abstract", "doi", "primary_topic_id", "publication_date"])
    application = pd.read_parquet(application_path, columns=["work_id", "title", "abstract", "doi", "primary_topic_id", "publication_date"])
    fit, holdout, counts = _source_rows(original, application, start, end, set(classes))
    candidate, metrics = evaluate_candidate(fit, holdout, classes, joblib.load(base_dir / "model.joblib"))
    if not metrics["candidate_not_worse_by_0_02"]:
        raise ValueError("Candidate failed recent held-out macro-F1 gate")
    output_root.mkdir(parents=True, exist_ok=True)
    run_dir = output_root / f"candidate_{start:%Y%m%d}_{end:%Y%m%d}"
    if run_dir.exists():
        raise FileExistsError(f"Quarterly candidate is immutable: {run_dir}")
    with tempfile.TemporaryDirectory(prefix=".quarterly_", dir=output_root) as temp:
        stage = Path(temp)
        joblib.dump(candidate, stage / "model.joblib", compress=3)
        result = {**preview, **counts, **metrics, "status": "candidate_requires_review",
                  "created_at_utc": datetime.now(timezone.utc).isoformat(),
                  "training_source_sha256": file_sha256(train_path),
                  "application_source_sha256": file_sha256(application_path),
                  "baseline_model_sha256": file_sha256(base_dir / "model.joblib"),
                  "candidate_model_sha256": file_sha256(stage / "model.joblib"),
                  "uses_2025_final_test": False, "deployed": False}
        (stage / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")
        stage.rename(run_dir)
    return {**result, "output_dir": str(run_dir)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync-root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--integrated", type=Path, default=INTEGRATED)
    parser.add_argument("--base-model", type=Path, default=BASE_MODEL)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    parser.add_argument("--execute", action="store_true", help="Train a reviewed candidate if all gates pass")
    args = parser.parse_args(argv)
    print(json.dumps(run(args.sync_root, args.integrated, args.base_model, args.output_root,
                         args.as_of, execute=args.execute), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
