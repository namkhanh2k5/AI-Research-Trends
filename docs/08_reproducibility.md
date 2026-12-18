# Reproducibility and artifact map

Use a clean Ubuntu/Linux Python 3.11+ environment; on Windows, use WSL 2 with
the `git` inside it and clone under the Linux home folder, not `/mnt/c` (see the
[README](../README.md#quick-start)). Retained data and model
artifacts are in Git LFS; the separate Paper Discovery index is Git-ignored and
must be built once. No collection or retraining is required to start the site.

```bash
git lfs install
GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 https://github.com/namkhanh2k5/AI-Research-Trends.git
cd AI-Research-Trends
git lfs pull --include="models/topic_placement_v2/model.joblib,data/artifacts/web/topic_explorer/paper_index.parquet,data/processed/openalex_stratified/stratified_20261019T155909Z/works.parquet"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints.txt -e ".[dev,web,deliverables]"
python -m pip check
python -m pytest -q -ra -o addopts=''
openalex-build-web-data verify data/artifacts/web/topic_explorer
openalex-paper-discovery build
openalex-paper-discovery verify
openalex-check-setup
streamlit run dashboard/app.py --server.address 127.0.0.1
```

`constraints.txt` pins the versions the model bundle was saved and tested with;
the limits in `pyproject.toml` are wider. To run only the app, install
`".[web]"`: it contains everything the dashboard, the sync and the model jobs
import. `tests/integration/test_fixed_predictions.py` checks that three known
drafts keep their topics, scores and status, so a package change that alters
predictions is caught.

With only these three LFS files, the test run skips the tests that need other
LFS files; each skip names the missing files and the `git lfs pull` command
that downloads them (the guard is the `require_lfs` fixture in
`tests/conftest.py`). Run plain `git lfs pull` for the full test suite and
complete retained-artifact verification. The
original immutable collection, processed tables, Phase 4 run, Phase 5 audit,
Phase 6 run, integrated ML tables, final model and web package have distinct
manifests and verifiers. Their exact current paths are in
[docs/history/project_handoff.md](history/project_handoff.md), the
[Phase 6 map](../reports/research/4_rq6_topic_labels/artifact_map.json), and
[artifact contract](07_model_and_data_artifacts.md). The five historical Phase 6
experiment identities (plus the RQ6 publication manifest) have been migrated into `data/analysis/phase6/` with immutable
original manifest bytes and an explicit old-to-new map; use
`openalex-verify-phase6` to check both provenance and canonical artifacts.
Other versioned analysis runs retain their original locations. For full checks
use the existing CLI `--help` and relevant phase reports, not a rerun of collection.

Active application paths are declared once in
[`config/application.yaml`](../config/application.yaml). The old web/model
run-named paths and three historical config names are symlinks to byte-identical
canonical files, so historical manifest hashes remain valid. The symbolic
links require a Git checkout with symlink support; Ubuntu/Linux is the tested
environment. Do not copy just the link without its target. `openalex-check-setup`
reports a link that Git checked out as a plain file, a Git LFS file that is
still a pointer, and line endings converted by Windows Git; `.gitattributes`
(`* -text`) stops Git from converting them. The Paper Discovery
index remains rebuildable and ignored at `data/artifacts/web/paper_discovery/`.

The original collection and preprocessing manifests contain historical
absolute paths. Their read-only verifiers map each recorded project path into
the **current checkout** and still require the original SHA-256. The original
interim JSONL was retired from the current tree; the recorded raw and interim
JSONL SHA-256 values are identical. A missing interim file is therefore
verified against the retained raw JSONL **only when both declared hashes and
the actual bytes agree**. The CLI reports
`verified_identical_raw_fallback`; it does not claim an independently restored
interim file. A present but corrupted interim file fails, without fallback.

```bash
openalex-verify-collection data/raw/openalex_stratified/stratified_20261019T155909Z/manifest.json
openalex-validate-processed --output-dir data/processed/openalex_stratified/stratified_20261019T155909Z --plan data/metadata/phase2_sampling_plan.json --population data/metadata/population_counts_pre_phase2.json --config config/topics.yaml
openalex-validate-phase4 data/analysis/phase4_stratified_20261019T155909Z_v3
openalex-verify-phase6
openalex-verify-topic-run --run-dir data/analysis/phase6/validation
openalex-verify-final-ml data/analysis/finalization_p3_models_20261101_v1
openalex-build-web-data verify data/artifacts/web/topic_explorer
```

[Main runs](../data/README.md#main-runs) lists every run with its purpose and
its command, including RQ5, the training expansion and the open-set run.

The training expansion's interim JSONL is also no longer kept. It is not
identical to the raw file, so `openalex-verify-ml-expansion` rebuilds it from
the verified pages in a temporary folder and requires the recorded SHA-256.

### Re-running the data integration

`openalex-integrate-topics` and `openalex-audit-ml-expansion` read that interim
file from its recorded path, and the integration code, pinned by checksum,
still defaults to the protocol's old location. Restore the file, pass the
protocol's current path, and compare the result with the retained run:

```bash
openalex-verify-ml-expansion data/raw/openalex_ml_expansion/ml_expansion_20261101T052506Z/manifest.json --restore-interim
openalex-integrate-topics --protocol docs/history/protocols/FINALIZATION_P2_INTEGRATION_PROTOCOL.md \
  --output-dir data/processed/ml_topic_classification/rerun_check
openalex-verify-integrated-topics data/processed/ml_topic_classification/rerun_check \
  --compare-dir data/processed/ml_topic_classification/finalization_p2_20261101_v3
```

`--restore-interim` writes the rebuilt file only after its SHA-256 matches the
manifest; `data/interim/` is Git-ignored. The output folder must be new and
inside the checkout. On 2026-12-17 all eight rebuilt tables were byte-identical
to the retained run (about two minutes). Delete `rerun_check` afterwards.

New runs also record where they came from: Git commit, uncommitted changes,
Python and dependency versions, and source runs, under `provenance` in the
manifest. See [src/README.md](../src/README.md#what-a-new-run-records), which
also explains how to change code that published manifests pin by checksum.

The model service validates its manifest and inference-code compatibility
before loading trusted local `joblib`; an arbitrary external pickle/joblib is
unsafe even if it has an internally consistent checksum. An authorized
separate transfer can use `openalex-restore-local-artifact` as documented in
the artifact contract; the local copy still requires an approved source and
manifest authentication. GitHub availability is not a redistribution-rights
assessment. The 2025 test was run once (`openalex-final-test`); its registry
receipt blocks a rerun, so verify the stored result instead of re-executing.

`python deliverables/english/build.py` regenerates the slide deck (PPTX, and
its PDF when LibreOffice is installed) and copies the report figures; add
`--latex` to compile `deliverables/english/report/main.tex`, which needs
`xelatex` or `tectonic`. Inspect rendered pages, not just the source files. A
localhost health check can use `curl --fail
http://127.0.0.1:8501/_stcore/health` after starting Streamlit; health alone
does not establish page-level or responsive UI correctness. The browser tests do
that for the main flows, on a desktop and a phone screen and with the keyboard
alone. They need Google Chrome and start their own app on a free port, with the
reading list in a temporary file, so they never change the list of an app you
are using:

```bash
python -m pip install -c constraints.txt -e ".[web,browser]" "pytest>=8,<9"
AI_TRENDS_RUN_BROWSER_TESTS=1 python -m pytest -q tests/browser
```

CI runs them on every push, on the published artifacts.

`.env` is only for authorized new OpenAlex requests. Never print or commit API
keys. The [retention policy](history/repository_cleanup.md) explains which old runs
were removed from the current tree; their commits still exist in history.
