# Source code: `ai_research_trends`

One Python package, installed with `pip install -e .`. Its sub-packages follow
the project pipeline from left to right:

```text
crawling/  ──▶  preprocessing/  ──▶  analysis/  ──▶  ml/  ──▶  web/  (used by ../dashboard/)
collect         clean into           RQ1–RQ6         topic     app services,
from OpenAlex   Parquet tables       statistics      model     sync, search
```

Every command-line tool (`openalex-…`) is declared in
[`pyproject.toml`](../pyproject.toml) and runs a `main()` in one of these
modules. Each command accepts `--help`.

## What lives where

| Package | Stage | Key modules (command) |
|---|---|---|
| `crawling/` | 1. Collect | `openalex_client.py` (HTTP client with retries) · `collect_stratified.py` (12,000-work sample, `openalex-collect-stratified`) · `collect_aggregates.py` (population counts) · `verify_collection.py` · `collect_ml_expansion.py` (extra training works) |
| `preprocessing/` | 2. Clean | `pipeline.py` (`openalex-preprocess`, JSONL → 8 Parquet tables) · `normalize_*.py` (one per table) · `schemas.py` · `validate_tables.py` (`openalex-validate-processed`) |
| `analysis/` | 3. Analyse | `pipeline.py` (`openalex-analyze-phase4`, RQ1–RQ4) · `publication_trends.py` RQ1 · `citation_impact.py` RQ2 · `open_access_analysis.py` RQ3 · `collaboration_analysis.py` RQ4 · `rq6_topic_labels.py` RQ6 · `report.py`, `visualization.py` · `web_data.py` (dashboard data package) · `web_queries.py`, `paper_query.py` (filter, sort and page the papers of both sources) · `sample_representativeness.py` (`openalex-sample-representativeness`: sample vs population by topic) · `sensitivity_rq2_rq3.py` (`openalex-sensitivity-rq2-rq3`: RQ2–RQ3 for articles and preprints separately) |
| `ml/` | 4. Model | `final_experiments.py` (model comparison) · `final_open_set.py` (rejection threshold) · `final_inference.py` (bundle packaging and inference) · `final_test_gate.py` (single 2025 test) · `literature_audit.py` and `candidate_pool.py` (RQ5) · `quarterly_refresh.py`, `model_activation.py` (quarterly retrain and swap) |
| `web/` | 5. App | `service.py` (all data access for the dashboard) · `ui.py` (shared Streamlit pieces) · `reading_list.py` (saved papers and their CSV) · `paper_discovery.py` (TF-IDF paper search) · `sync_state.py` (read-only check of the sync store: missing, valid or invalid) · `sync.py`, `scheduled_sync.py`, `sync_retention.py` (14-day sync) · `ytd_counts.py` (2026 year-to-date counts) · `setup_check.py` (`openalex-check-setup`: links, Git LFS files and the search index before first start) · `search_evaluation.py` (`openalex-evaluate-search`: automatic search-quality measures) |
| top level | shared | `config.py` (study settings from `config/topics.yaml`) · `artifact_paths.py` (resolves recorded paths, including [moved files](../docs/history/relocations.md)) · `file_io.py` (SHA-256, atomic writes, locks) · `provenance.py` (what a new run records about its origin) · `env.py` |

`features/bibliometric.py` holds small work-level feature helpers used by the preprocessing pipeline.

## Why some names say "phase" or "finalization"

Module names such as `final_inference.py`, `finalization_manifest.py` or
commands such as `openalex-analyze-phase4` come from the stage that produced
them:

- **Phase 1–6**: the original research plan (feasibility, collection,
  cleaning, RQ1–RQ4, RQ5, RQ6).
- **Finalization P1–P4**: the later software stages (extra training data,
  integration, final model, web app).

They were not renamed because the SHA-256 of several modules
(`ml/final_inference.py`, `ml/integrate_topic_data.py`,
`analysis/rq6_topic_labels.py`, `analysis/web_data.py`,
`analysis/topic_population.py`) is recorded in the model and data manifests.
Changing those files, or the module names they import, would make the stored
results fail verification. Do not edit them; add new code in new modules.

If one of them really has to change:

1. Copy it to a new module with a new version in its name, and change the copy.
2. Produce a new run or bundle with a new version, such as
   `topic_placement_v3`. Keep the published one.
3. Run the checks of the published runs ([main runs](../data/README.md#main-runs));
   all must still pass.
4. Point [`config/application.yaml`](../config/application.yaml) to the new
   version only after its own checks pass.

## What a new run records

Manifests of new runs contain `provenance`, written by `provenance.py`: the Git
commit, whether tracked files had uncommitted changes, the Python and dependency
versions, and the runs it was built from. The cleaning and RQ1–RQ4 pipelines,
the paper-search index, the application sync, the year-to-date counts and the
quarterly model candidates write it. Published manifests are never rewritten, so
older runs do not have it.

## Tests

Tests live in [`../tests/`](../tests/): `unit/` for pure functions,
`integration/` for checks against the stored data, and `browser/` for optional
real-browser checks of the running app. Run them all with
`python -m pytest -q -o addopts=''`.
