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

## Known issues in retained runs

The manifests fix these files byte for byte, so they are left as they are. The
code that wrote them has been corrected; a new run writes the corrected form.
No figure, coefficient or conclusion in the reports depends on them.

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
