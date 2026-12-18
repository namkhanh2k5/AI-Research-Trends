# Reports

Every result in this project has a report here. If you read only one per
question, read the **bold** one.

## Research questions

| Question | Start here | Also in the folder |
|---|---|---|
| Data: what was collected and how clean it is | **[Collection report](research/1_data_collection/collection_report.md)** | [Data quality report](research/1_data_collection/data_quality_report.md), [sample vs population by topic](research/1_data_collection/sample_representativeness.md) |
| RQ1 publication trends · RQ2 citations · RQ3 Open Access · RQ4 collaboration | **[Analysis report](research/2_rq1-rq4_landscape/analysis_report.md)**, with links to the CSV tables | 22 figures (PNG and SVG) in [figures/phase4/](figures/phase4/); [RQ2–RQ3 by work type](research/2_rq1-rq4_landscape/sensitivity_rq2_rq3.md) (articles vs preprints) |
| RQ5 reference network | **[Final decision (no-go)](research/3_rq5_references/PHASE5_FINAL_DECISION.md)** | [Reference EDA](research/3_rq5_references/PHASE5_REFERENCE_EDA_REPORT.md) and the feasibility, pilot and retrieval studies behind the decision |
| RQ6 topic labels | **[RQ6 report](research/4_rq6_topic_labels/rq6_report.md)** | [Label reliability](research/4_rq6_topic_labels/label_reliability_analysis.md), [classification feasibility](research/4_rq6_topic_labels/classification_feasibility.md), [catalogue validation](research/4_rq6_topic_labels/topic_catalogue_validation.md) |

The [research/](research/README.md) folder is numbered in the order the work was done.

## The topic classifier

| Topic | Report |
|---|---|
| Overview: development and the 2025 hold-out | **[Model report](topic_model/final_report.md)** |
| The single 2025 test | [2025 hold-out result](topic_model/final_test_2025.md) |
| How the training data was built | [topic_model/training_data/](topic_model/README.md#training-data) |

[topic_model/README.md](topic_model/README.md) lists every model report in reading order.

## The web app

- [Paper discovery evaluation](web_app/paper_discovery_evaluation.md): what the
  text-similarity paper search can and cannot do. It has no human relevance
  judgements.
- [Search quality](web_app/search_quality_evaluation.md): automatic measures on
  500 sampled papers (finding a known title, and how many of ten results share
  the query's topic), compared with a random pick.
- [research_evidence.json](web_app/research_evidence.json): the small set of
  verified numbers that the dashboard displays.

## Figures and history

- [figures/](figures/README.md): published figures, their formats and the
  report that uses each group.
- [Main runs](../data/README.md#main-runs): the stored run behind each report
  and the command that checks it.
- [history/](history/README.md): planning, process and audit reports written
  along the way. They are kept as a record and are not current.

## Reading older reports

- Reports in `history/` may say that the 2025 test is sealed, that human
  review is pending, or that runs and the model are Git-ignored. All three are
  out of date: the 2025 hold-out was evaluated once on 2026-11-20, human review
  was withdrawn, and runs and the model are tracked with Git LFS. Only the
  rebuildable paper-search index, the local sync store and `data/interim/` are
  Git-ignored. The current reports outside `history/` were corrected on
  2026-12-17.
- Paths changed in the December 2026 reorganization; see
  [relocations](../docs/history/relocations.md).
