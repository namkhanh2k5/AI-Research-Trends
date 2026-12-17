# Data

Large files are stored with Git LFS. A fresh clone contains small pointer
files until you run `git lfs pull` (see the [root README](../README.md#quick-start)).

The 203 raw OpenAlex page files (`raw/**/page_*.json`, 253 MB, each under
2.1 MB) stay in plain Git on purpose. Git stores them compressed, about 41 MB in
a clone. Git LFS would not compress them, so moving them would add about 250 MB
to every full `git lfs pull`, and Git history would keep the old copies anyway.

| Folder | What it holds | Changes? |
|---|---|---|
| `raw/` | Original OpenAlex API responses: the 12,000-work sample (`openalex_stratified/`), population counts (`openalex_aggregates/`), extra training works (`openalex_ml_expansion/`) and topic discovery | Never |
| `interim/` | Intermediate extracts, Git-ignored; restore the training expansion's with `openalex-verify-ml-expansion … --restore-interim` | — |
| `processed/` | Cleaned Parquet tables: the eight research tables (`openalex_stratified/`) and the merged classifier training data (`ml_topic_classification/`) | Never |
| `analysis/` | One folder per analysis run, each with a `manifest.json` of checksums | Never |
| `metadata/` | Sampling plans, pilot profiles, population counts and topic validation snapshots | Never |
| `artifacts/web/` | `topic_explorer/`: verified data package for the dashboard · `paper_discovery/`: paper-search index, rebuilt with `openalex-paper-discovery build` (Git-ignored) | Rebuildable |
| `application/` | Local, Git-ignored store for the 14-day sync (`openalex_sync/`), 2026 year-to-date counts (`ytd_counts/`) and quarterly model candidates (`model_refresh/`) | Updated by scheduled jobs |

## Reading run folder names

Folder names record which stage produced them and when; they are referenced
by checksum manifests, so they cannot be renamed.

| Name pattern | Meaning |
|---|---|
| `stratified_20261019T155909Z` | The original sample, collected 2026-10-19 at 15:59:09 UTC |
| `phase4_stratified_…_v3` | RQ1–RQ4 analysis run (research phase 4), version 3 |
| `phase5_…` | RQ5 reference-network runs |
| `phase6/` | RQ6 topic-label runs (pilot, validation, topic analysis) |
| `finalization_p1_…` | Extra training data: gap audit, label drift, quality checks |
| `finalization_p2_…` | Data integration, topic population counts and the web data package |
| `finalization_p3_…` | Classifier experiments, open-set calibration, diagnostics and the 2025 test |
| `…_v2`, `…_v3` | A later re-run of the same stage; only the retained version is kept |

A few old paths are symbolic links to their current location; for example,
`analysis/finalization_p2_web_data_20261101_v3` points to
`artifacts/web/topic_explorer`.

## Main runs

Run a full `git lfs pull` first, then each command from the repository root.
They only read: each one compares the stored files with the SHA-256 values in
the run's manifest.

| Run | What it is for | Check it with |
|---|---|---|
| [raw/openalex_stratified/stratified_20261019T155909Z](raw/openalex_stratified/stratified_20261019T155909Z/) | The 12,000-work sample as OpenAlex returned it | `openalex-verify-collection data/raw/openalex_stratified/stratified_20261019T155909Z/manifest.json` |
| [processed/openalex_stratified/stratified_20261019T155909Z](processed/openalex_stratified/stratified_20261019T155909Z/) | The eight cleaned tables behind RQ2–RQ6 and the app's paper search | `openalex-validate-processed --output-dir data/processed/openalex_stratified/stratified_20261019T155909Z --plan data/metadata/phase2_sampling_plan.json --population data/metadata/population_counts_pre_phase2.json --config config/topics.yaml` |
| [analysis/phase4_stratified_20261019T155909Z_v3](analysis/phase4_stratified_20261019T155909Z_v3/) | RQ1–RQ4 tables and figures, published in the [analysis report](../reports/research/2_rq1-rq4_landscape/analysis_report.md) | `openalex-validate-phase4 data/analysis/phase4_stratified_20261019T155909Z_v3` |
| [analysis/phase5_literature_pilot_20261028_v4](analysis/phase5_literature_pilot_20261028_v4/) | RQ5 reference network, published in the [RQ5 reports](../reports/research/3_rq5_references/) | `openalex-verify-literature-audit data/analysis/phase5_literature_pilot_20261028_v4 --processed-dir data/processed/openalex_stratified/stratified_20261019T155909Z` |
| [analysis/phase6](analysis/phase6/) | RQ6 topic labels, published in the [RQ6 report](../reports/research/4_rq6_topic_labels/rq6_report.md) | `openalex-verify-phase6` |
| [raw/openalex_ml_expansion/ml_expansion_20261101T052506Z](raw/openalex_ml_expansion/ml_expansion_20261101T052506Z/) | The 2,515 extra works used only to train the classifier | `openalex-verify-ml-expansion data/raw/openalex_ml_expansion/ml_expansion_20261101T052506Z/manifest.json` |
| [processed/ml_topic_classification/finalization_p2_20261101_v3](processed/ml_topic_classification/finalization_p2_20261101_v3/) | Training, 2024 development and 2025 test tables | `openalex-verify-integrated-topics data/processed/ml_topic_classification/finalization_p2_20261101_v3` |
| [analysis/finalization_p3_models_20261101_v1](analysis/finalization_p3_models_20261101_v1/) | Model comparison on 2024, published in the [model report](../reports/topic_model/final_report.md) | `openalex-verify-final-ml data/analysis/finalization_p3_models_20261101_v1` |
| [analysis/finalization_p3_open_set_20261101_v1](analysis/finalization_p3_open_set_20261101_v1/) | Threshold for "no confident match", published in the [open-set report](../reports/topic_model/open_set_evaluation.md) | `openalex-verify-final-ml data/analysis/finalization_p3_open_set_20261101_v1` |
| [analysis/finalization_p3_final_test_2025_v1](analysis/finalization_p3_final_test_2025_v1/) | The single 2025 test, published in the [2025 result](../reports/topic_model/final_test_2025.md) | `python -m pytest -q tests/integration/test_web_evidence.py` (never run the 2025 test itself again) |
| [artifacts/web/topic_explorer](artifacts/web/topic_explorer/) | What the dashboard shows | `openalex-build-web-data verify data/artifacts/web/topic_explorer` |
| [models/topic_placement_v2](../models/topic_placement_v2/) | The classifier the app uses | `python -m pytest -q tests/integration/test_fixed_predictions.py` |

New collections and analyses must go into a **new** versioned folder. Never
overwrite an existing run. [docs/08_reproducibility.md](../docs/08_reproducibility.md)
explains the checks and what a new run records about its origin.

## Known issues in retained runs

The manifests fix these files byte for byte, so they are left as they are. The
[analysis report](../reports/research/2_rq1-rq4_landscape/analysis_report.md)
repeats the first two corrections next to its links to the tables. No figure,
coefficient or conclusion in the reports depends on them.

The code that wrote them has been corrected. If corrected files are needed,
write a new run; a trial on 2026-12-11 reproduced the other 17 tables and all
22 PNG figures byte for byte:

```bash
openalex-analyze-phase4 --processed-dir data/processed/openalex_stratified/stratified_20261019T155909Z \
  --output-dir data/analysis/phase4_stratified_20261019T155909Z_v4
```

**`analysis/phase4_stratified_…_v3/fwci_descriptives.csv`.** In the
`publication_year` and `primary_subfield_id` rows, `denominator` repeats `n`
(the works with FWCI). It should be every sampled work in the group, as in the
`all_eligible` and `category:` rows. The correct values (also in
`analytical_subset_audit.csv`):

| Group | n (FWCI observed) | Correct denominator |
|---|---:|---:|
| 2020 | 1,329 | 1,607 |
| 2021 | 1,295 | 1,650 |
| 2022 | 1,292 | 1,615 |
| 2023 | 1,462 | 1,865 |
| 2024 | 1,754 | 2,287 |
| 2025 | 2,190 | 2,976 |
| Subfield 1702 | 5,692 | 7,615 |
| Subfield 1707 | 3,630 | 4,385 |

The `work_type` rows are right: every article and review has FWCI, and
preprints have no row.

**`analysis/phase4_stratified_…_v3/oa_model_diagnostics.csv`.** The reference
columns are wrong for two models; the numbers in every other column are right.
`unadjusted_binary` has no year, work-type or subfield terms, so its
`reference_year`, `reference_work_type` and `reference_subfield` should read
"not in model" (not "age continuous or unadjusted", "article" and "1702").
`adjusted_status_age` uses age instead of year, so its `reference_year` should
read "age continuous".

**Report copies inside run folders.** `PHASE4_ANALYSIS_REPORT.md` in the Phase 4
run, and `PHASE5_FEASIBILITY_REPORT.md` and `PHASE5_REFERENCE_EDA_REPORT.md` in
`analysis/phase5_literature_pilot_20261028_v4/`, were written for an older
folder layout, so their figure links (and the Phase 4 report's link to the
statistical plan) do not open from here. Read the
published copies instead, whose links work and whose figures are byte-identical:
[analysis_report.md](../reports/research/2_rq1-rq4_landscape/analysis_report.md)
and the [RQ5 reports](../reports/research/3_rq5_references/).
