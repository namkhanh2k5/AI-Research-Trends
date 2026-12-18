# AI Research Trends & Scientific Impact

An undergraduate Data Science project that studies **six years of AI and
Computer Vision research (2020–2025)** using the open bibliographic database
[OpenAlex](https://openalex.org). It answers six research questions about
publication growth, citations, Open Access, collaboration, reference networks
and topic labels. It also includes a local web app that helps someone new to a
topic find papers to read.

> **Scope.** "AI/CV research" here means OpenAlex articles, reviews and
> preprints whose *primary* topic is in subfield 1702 (Artificial Intelligence)
> or 1707 (Computer Vision and Pattern Recognition), excluding retractions.
> It is not all AI research in the world.

## What you can do with the app

Say you have just chosen a thesis on **segmenting brain tumours in MRI scans**:

1. **Read about the topic.** On *Home*, open the example *Medical Image
   Segmentation*, or pick another of the fourteen topics. The topic brief says
   what it covers, how fast it is growing and which topics it overlaps with.
2. **Find papers on it.** *Find papers on this topic* opens *Paper Explorer*
   with that topic already selected: 466 papers of the sample. Adding the
   keyword `MRI` leaves 29. You can change or clear every filter there.
3. **Save what you want to read.** Save three papers, open *Reading List* and
   download it as CSV (title, year, DOI or OpenAlex link). The list is kept in
   a local file, so it stays after a reload or a restart.

If you already have a draft, *Classify My Research* suggests topics from its
title and abstract, and you confirm one yourself. It also finds papers with
similar text, which you can save to the same reading list.

*Paper Explorer* always has the 2020–2025 sample. Works from 2026 onward are a
second source, available only after [a sync](#keeping-the-app-up-to-date-optional)
whose data pass verification. A fresh clone has none.

## The project in one picture

```text
 1. Collect          2. Clean             3. Analyse            4. Model              5. Web app
 OpenAlex API  ──▶  8 Parquet tables ──▶ RQ1–RQ6 reports ──▶  topic classifier ──▶  Streamlit dashboard
 (counts for all     (works, authors,     and figures          (TF-IDF + Linear      (explore, search,
  937,493 works +     topics, references)                       SVM, 14 topics)       classify a draft)
  12,000 sampled)                                                                           ▲
                                                                    every 14 days: new 2026 papers synced
                                                                    every quarter: retrain, swap only if it passes the gates
```

Two datasets are kept strictly apart:

- **Population counts** for all 937,493 works, from OpenAlex aggregate
  queries. They answer "how many papers?" questions.
- **A 12,000-work sample**, stratified by year, with full metadata. It
  supports the detailed citation, Open Access and collaboration analyses.

A third dataset, 2,515 extra works collected only to train the classifier, is
never used as evidence about the population.

## Key results

![Annual AI/CV publications, 2020–2025](reports/figures/phase4/rq1_population_counts.png)

| Question | Finding | Read more |
|---|---|---|
| **RQ1** Publication trends | Works per year grew from 125,506 (2020) to 232,476 (2025), +30.1% in the last year alone. See also the [native-topic trends](reports/figures/phase4/rq1_native_topic_trends.png). | [Analysis report](reports/research/2_rq1-rq4_landscape/analysis_report.md) |
| **RQ2** Citation impact | Citations are very skewed: median 2, mean 11.2, and 37.8% of sampled works had no citations. See the [citation distribution](reports/figures/phase4/rq2_citation_distribution.png). | Same report |
| **RQ3** Open Access | After adjusting for year, work type and subfield, Gold OA works have higher citation levels than closed works (β = +0.463 on log(1 + citations)), while Bronze and Diamond are lower. These are **associations, not causal effects**. See the [adjusted coefficients](reports/figures/phase4/rq3_adjusted_coefficients.png). | Same report |
| **RQ4** Collaboration | Institution and country co-affiliation networks within the sample; missing affiliations are reported, not read as "no collaboration". See the [country network](reports/figures/phase4/rq4_country_network.png). | Same report |
| **RQ5** Reference network | A citation-based paper recommender was tested and **rejected**: for the median 2023 paper, only about 12% of the works it cited were among the candidates drawn from 2020–2022 reference lists (16.7% pooled over all 2023 citations). | [RQ5 decision](reports/research/3_rq5_references/PHASE5_FINAL_DECISION.md) |
| **RQ6** Topic labels | OpenAlex topic labels overlap and are noisy, so the classifier only *suggests* one of 14 topics and can answer "no confident match". See [topic support](reports/research/4_rq6_topic_labels/figures/topic_support.png). | [RQ6 report](reports/research/4_rq6_topic_labels/rq6_report.md) |
| **Classifier** | Macro-F1 0.881 on 2024 development data and 0.870 on a 2025 hold-out evaluated once. Both are measured only on papers whose OpenAlex topic is one of the 14 (681 and 831 papers, about 36–37% of those eligible). It still wrongly accepts about 21% of papers from outside the 14 topics, so on 2025 papers 64% of its accepted suggestions match OpenAlex's label (95% when the paper belongs to one of the 14). | [Model report](reports/topic_model/final_report.md) |

All classifier scores measure agreement with OpenAlex's machine-assigned
("silver") labels, not human judgement. No human review was performed.

## Where to start reading

| If you want to… | Read |
|---|---|
| Understand the project in 10 minutes | [docs/01_project_overview.md](docs/01_project_overview.md) |
| Follow the documentation in order | [docs/README.md](docs/README.md) (files numbered 01–11) |
| Find the report for each research question | [reports/README.md](reports/README.md) |
| Read the final submitted report or slides | [deliverables/README.md](deliverables/README.md) |
| Run the web app | [Quick start](#quick-start) below, then [docs/09_web_application.md](docs/09_web_application.md) |
| Find a data or model run, and the command that checks it | [Main runs](data/README.md#main-runs) |
| Find which code does what | [src/README.md](src/README.md) |
| Find a file that used to live somewhere else | [docs/history/relocations.md](docs/history/relocations.md) |

## Repository map

```text
README.md                 ← you are here
docs/                     how the study was designed and how to run it (numbered 01–11)
reports/                  results: one folder per research question, the model and the web app
  research/                 1 data collection · 2 RQ1–RQ4 · 3 RQ5 · 4 RQ6
  topic_model/              classifier development and the 2025 hold-out test
  figures/                  published figures (PNG; RQ1–RQ4 also as SVG)
  history/                  earlier planning, process and audit reports, kept for the record
deliverables/             final report (LaTeX/PDF), slides, demo script and team split
src/ai_research_trends/   Python package: crawling → preprocessing → analysis → ml → web
dashboard/                Streamlit app: app.py plus one file per page in views/
config/                   study settings, topic catalogue and app artifact paths
data/                     raw API responses, processed tables, analysis runs (large files in Git LFS)
models/                   the frozen topic classifier bundle
deploy/systemd/           optional Ubuntu timers for the 14-day sync and quarterly retrain
notebooks/                thin inspection notebooks over verified outputs
tests/                    unit/, integration/ and browser/ tests
```

`docs/`, `reports/`, `deliverables/`, `src/`, `data/`, `models/` and `config/`
each have a README of their own. Some names inside `src/`, `data/` and
`models/` still carry stage labels such as `phase4_…` or `finalization_p3`.
They are recorded in SHA-256 checksum manifests, so renaming them would break
verification. The [src README](src/README.md) and
[data README](data/README.md) explain what each label means.

## Quick start

Python 3.11+ on Linux, or on Windows through WSL 2 (Ubuntu). On Windows, open
the Ubuntu terminal, use the `git` inside it (not Git for Windows) and clone
into your Linux home folder (`cd ~`), not under `/mnt/c`: the repository uses
symbolic links, and its checksums need files checked out byte-for-byte. Install
the tools once with `sudo apt install git git-lfs python3-venv`.

Large files are stored with Git LFS, so download only what the web app needs:

```bash
git lfs install
GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 https://github.com/namkhanh2k5/AI-Research-Trends.git
cd AI-Research-Trends
git lfs pull --include="models/topic_placement_v2/model.joblib,data/artifacts/web/topic_explorer/paper_index.parquet,data/processed/openalex_stratified/stratified_20261019T155909Z/works.parquet"
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -c constraints.txt -e ".[web]"
```

[constraints.txt](constraints.txt) pins the versions the app and the saved model
were tested with. Build the paper-search index once, then start the app:

```bash
openalex-build-web-data verify data/artifacts/web/topic_explorer
openalex-paper-discovery build
openalex-check-setup
streamlit run dashboard/app.py --server.address 127.0.0.1
```

`openalex-check-setup` checks the links, the downloaded Git LFS files and the
search index, and prints the command that fixes each problem. Open
<http://127.0.0.1:8501> (from WSL 2, a Windows browser opens it too). The app has seven pages: **Home**, **Research
Landscape** (RQ1–RQ6), **Topic Explorer**, **Paper Explorer**, **Classify My
Research**, **Reading List** and **Methodology & Model Evaluation**. Browsing
never calls OpenAlex. Only collecting new data needs a key: copy `.env.example`
to `.env` and set `OPENALEX_API_KEY`.

To work on the code, install the development tools and run the offline tests.
Tests that need other Git LFS files are skipped:

```bash
python -m pip install -c constraints.txt -e ".[dev,web,deliverables]"
python -m pytest -q -ra -o addopts=''
```

To classify a draft from the command line (the result is a suggestion for you
to confirm, not a label):

```bash
openalex-package-topic-model infer --model-dir models/topic_placement_v2 \
  --title "Image segmentation with neural networks" \
  --abstract "We study a neural network approach to segmenting images and compare its behavior across several visual datasets and evaluation settings."
```

## Keeping the app up to date (optional)

The 2020–2025 research results never change. Optional local jobs keep the app
current on top of them:

| Job | Command | What it does |
|---|---|---|
| Sync, every 14 days | `openalex-sync-if-due` | Adds newly published 2026+ papers to Paper Explorer and paper search |
| Year-to-date counts | `openalex-ytd-counts` | Exploratory "2026 so far" counts shown next to the RQ1 results |
| Retrain, quarterly | `openalex-refresh-model` | Trains a candidate model and activates it only if it passes the evaluation gates |
| Clean-up | `openalex-prune-application-sync` | Removes superseded sync snapshots |

Each command only reports what it would do until you add `--execute`.
Installing the package does not schedule anything: see
[docs/10_scheduled_updates.md](docs/10_scheduled_updates.md) to enable the
systemd timers and [docs/11_deployment_guide.md](docs/11_deployment_guide.md)
to run the app as a service.

## Checking that the data is intact

Every stored run has a manifest of SHA-256 checksums. These read-only commands
confirm that nothing has changed:

| Stage | Command |
|---|---|
| Collection | `openalex-verify-collection` |
| Processed tables | `openalex-validate-processed` |
| RQ1–RQ4 analysis | `openalex-validate-phase4` |
| RQ6 and topic runs | `openalex-verify-phase6` |
| Classifier | `openalex-verify-ml-expansion`, `openalex-verify-integrated-topics`, `openalex-verify-final-ml` |
| Web data | `openalex-build-web-data verify data/artifacts/web/topic_explorer` |

Run a full `git lfs pull` first. [Main runs](data/README.md#main-runs) lists each
run with its exact command.

## Limitations

- Counts are a timestamped OpenAlex snapshot; live OpenAlex numbers drift as it re-indexes.
- Works are counted as OpenAlex records. A preprint and its later published version are separate records, so 937,493 is a count of records, not of distinct papers, and part of the growth may be extra versions.
- The sample weights are nominal, because the API's random sampling is not proven uniform.
- Citation counts depend on paper age and do not measure quality. FWCI is missing for every preprint.
- Open Access results are observational associations only.
- Topic labels come from OpenAlex's machine labelling; the classifier was never checked by human reviewers.
- The app is a local research prototype with no public hosted URL. Data redistribution rights have not been reviewed.

**Stack:** Python 3.11+, pandas/PyArrow, scikit-learn, Matplotlib, Streamlit/Plotly, pytest.
CLI entry points are listed in [pyproject.toml](pyproject.toml). License: [LICENSE](LICENSE).
