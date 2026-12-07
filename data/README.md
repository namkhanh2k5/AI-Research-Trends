# Data

Large files are stored with Git LFS. A fresh clone contains small pointer
files until you run `git lfs pull` (see the [root README](../README.md#quick-start)).

| Folder | What it holds | Changes? |
|---|---|---|
| `raw/` | Original OpenAlex API responses: the 12,000-work sample (`openalex_stratified/`), population counts (`openalex_aggregates/`), extra training works (`openalex_ml_expansion/`) and topic discovery | Never |
| `interim/` | Placeholder for intermediate extracts (empty) | — |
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

## Verification

Each run can be checked against its manifest without changing anything; see
[docs/08_reproducibility.md](../docs/08_reproducibility.md). New collections
must go into a **new** versioned folder. Never overwrite an existing run.
