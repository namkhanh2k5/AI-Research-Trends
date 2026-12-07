# Project handoff (local research workspace)

Start with [README.md](../../README.md) for the study and app. This file is the short
map for the next coding agent; it is **not** permission to refresh results.
The 2025 test has been used once and must not be reused to select or tune models.

## What works now

- OpenAlex collection and validation (`src/ai_research_trends/crawling/`);
  normalized works, topics, affiliations and references
  (`preprocessing/`); bibliometric/statistical RQ1–RQ4 analyses
  (`analysis/`).
- RQ5 reference-network feasibility and RQ6 topic-label analysis; the
  citation recommender was rejected as the main ML task.
- Frozen TF-IDF/Linear SVM assisted topic placement, Topic Briefs and
  `dashboard/app.py`. A separate build-once TF-IDF/cosine index searches
  textually similar original-sample papers. Topic suggestions use OpenAlex silver labels and
  require explicit user confirmation. The frozen model was evaluated once on
  the 2025 hold-out ([result](../../reports/topic_model/final_test_2025.md)).
- Academic report and slides in `deliverables/`; research outputs and figures
  in `reports/` and `data/analysis/`.

## Research artifact map

| Purpose | Path |
|---|---|
| Original 12,000-work raw run | `data/raw/openalex_stratified/stratified_20261019T155909Z/` |
| Original eight Parquet tables | `data/processed/openalex_stratified/stratified_20261019T155909Z/` |
| Population counts and sampling plan | `data/metadata/population_counts_pre_phase2.json`, `data/metadata/phase2_sampling_plan.json` |
| Integrated ML development data | `data/processed/ml_topic_classification/finalization_p2_20261101_v3/` |
| Website data package | `data/artifacts/web/topic_explorer/` |
| Frozen topic model | `models/topic_placement_v2/` |
| Rebuildable original-sample paper-discovery index | `data/artifacts/web/paper_discovery/` (ignored; build locally) |

The original analytical sample and targeted ML development data have
**different purposes and selection mechanisms**. Do not use targeted records
for population prevalence or silently merge them into the 12,000-work sample.
The repository is public and includes raw paper text, the 2025 test table and
archived blind-review packages with answer keys. Human review was withdrawn on
2026-11-20, so those packages are historical records only. The single 2025 run
is recorded in `data/analysis/finalization_p3_final_test_registry.json`, and
`openalex-final-test` refuses a second run.

Large `*.jsonl`, `*.parquet`, `*.joblib` and `*.pkl` files use Git LFS.
Prefer a shallow clone and fetch only runtime assets for website work:

```bash
git lfs install
GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 https://github.com/namkhanh2k5/AI-Research-Trends.git
cd AI-Research-Trends
git lfs pull --include="models/topic_placement_v2/model.joblib,data/artifacts/web/topic_explorer/paper_index.parquet,data/processed/openalex_stratified/stratified_20261019T155909Z/works.parquet"
```

Run plain `git lfs pull` to fetch the 35 retained LFS paths for full research
verification. Historical reruns and intermediate outputs were intentionally
pruned from the current tree. Read [retention details](repository_cleanup.md).


The clone contains datasets and the saved model, but **not** `.env` or a
Python environment. Configure credentials locally only if making new API
requests. Public availability does not establish redistribution rights for
third-party metadata or model inputs.

## Setup and everyday commands

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,web,deliverables]"
python -m pip check
python -m pytest -q -ra -o addopts=''
openalex-build-web-data verify data/artifacts/web/topic_explorer
openalex-paper-discovery build
openalex-paper-discovery verify
streamlit run dashboard/app.py --server.address 127.0.0.1
```

`OPENALEX_API_KEY` (local ignored `.env`) is needed only for new OpenAlex
requests. `OPENALEX_CONTACT_EMAIL` is optional; `AI_TRENDS_WEB_DATA`,
`AI_TRENDS_MODEL`, and `AI_TRENDS_DISCOVERY_INDEX` can override local app artifact paths. Never print or
commit credentials.

Direct frozen-model inference:

```bash
openalex-package-topic-model infer --help
```

## Where to read and what remains

- [Project overview](../01_project_overview.md), [research methodology](../03_research_methodology.md), [web guide](../09_web_application.md), and [reproducibility](../08_reproducibility.md) are the current documentation entry points.
- RQ1–RQ4: [Phase 4 research report](../../reports/research/2_rq1-rq4_landscape/analysis_report.md).
  RQ5: [reference-network decision](../../reports/research/3_rq5_references/PHASE5_FINAL_DECISION.md).
  RQ6/ML: [unified topic report](../../reports/research/4_rq6_topic_labels/rq6_report.md)
  and [model evaluation](../../reports/topic_model/final_report.md).
- Independent human semantic review was **withdrawn** and not performed
  ([amendment](../../config/final_test_2025_amendment.yaml)); all model metrics are
  agreement with OpenAlex silver labels. Public deployment and redistribution
  rights still require separate review.
