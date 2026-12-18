# Research reports

The folders are numbered in the order the work was done.

| Folder | Covers | Main report |
|---|---|---|
| [1_data_collection/](1_data_collection/) | The 12,000-work OpenAlex sample, population counts and the eight cleaned tables | [collection_report.md](1_data_collection/collection_report.md), then [data_quality_report.md](1_data_collection/data_quality_report.md) and [sample_representativeness.md](1_data_collection/sample_representativeness.md) |
| [2_rq1-rq4_landscape/](2_rq1-rq4_landscape/) | RQ1 publication trends, RQ2 citations, RQ3 Open Access, RQ4 collaboration | [analysis_report.md](2_rq1-rq4_landscape/analysis_report.md), then [sensitivity_rq2_rq3.md](2_rq1-rq4_landscape/sensitivity_rq2_rq3.md) (RQ2–RQ3 for articles and preprints separately) |
| [3_rq5_references/](3_rq5_references/) | RQ5: what literature the sample cites, and whether a citation recommender is feasible | [PHASE5_FINAL_DECISION.md](3_rq5_references/PHASE5_FINAL_DECISION.md) |
| [4_rq6_topic_labels/](4_rq6_topic_labels/) | RQ6: how reliable OpenAlex topic labels are, and whether a classifier can learn them | [rq6_report.md](4_rq6_topic_labels/rq6_report.md) |

Inside the folders, titles mention "Phase 2" to "Phase 6". These are the
stages of the original research plan: phase 2 collection, phase 3 cleaning,
phase 4 RQ1–RQ4, phase 5 RQ5 and phase 6 RQ6.

Two machine-readable RQ2–RQ3 tables in the Phase 4 run carry labelling errors
that do not change any reported result; the corrections are next to the table
links in the [analysis report](2_rq1-rq4_landscape/analysis_report.md) and in
[data/README.md](../../data/README.md#known-issues-in-retained-runs).

## RQ5 reports

The RQ5 reports are generated files whose checksums are recorded, so they keep
their original names. Read them in this order:

1. [PHASE5_REFERENCE_EDA_REPORT.md](3_rq5_references/PHASE5_REFERENCE_EDA_REPORT.md): descriptive answer to RQ5
2. [PHASE5_FEASIBILITY_REPORT.md](3_rq5_references/PHASE5_FEASIBILITY_REPORT.md): could references support a recommender?
3. [PHASE5_ML_PILOT_REPORT.md](3_rq5_references/PHASE5_ML_PILOT_REPORT.md): pilot decision (revise)
4. [PHASE5_COVERAGE_REASSESSMENT.md](3_rq5_references/PHASE5_COVERAGE_REASSESSMENT.md): wider candidate pool
5. [PHASE5_RETRIEVAL_DIAGNOSTIC.md](3_rq5_references/PHASE5_RETRIEVAL_DIAGNOSTIC.md): bounded retrieval test
6. [PHASE5_FINAL_DECISION.md](3_rq5_references/PHASE5_FINAL_DECISION.md): no-go

## RQ6 folder contents

| Path | What it is |
|---|---|
| [rq6_report.md](4_rq6_topic_labels/rq6_report.md) | Unified RQ6 answer |
| [classification_feasibility.md](4_rq6_topic_labels/classification_feasibility.md) | First pilot catalogue (phase 6A) |
| [topic_catalogue_validation.md](4_rq6_topic_labels/topic_catalogue_validation.md) | Expanded 14-topic catalogue (phase 6B) |
| [label_reliability_analysis.md](4_rq6_topic_labels/label_reliability_analysis.md) | Label audit on the integrated training data |
| [pilot/](4_rq6_topic_labels/pilot/README.md), [validation/](4_rq6_topic_labels/validation/README.md), [label_audit/](4_rq6_topic_labels/label_audit/) | Aggregate CSV tables behind those three reports |
| [figures/](4_rq6_topic_labels/figures/), [label_audit/figures/](4_rq6_topic_labels/label_audit/figures/) | RQ6 figures |
| [artifact_map.json](4_rq6_topic_labels/artifact_map.json) | Which data run produced each published table |
