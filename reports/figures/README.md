# Published figures

| Folder | Figures for | Files | Published in |
|---|---|---|---|
| [phase4/](phase4/) | RQ1–RQ4: publication counts, topic trends, citations, Open Access, collaboration | 22 figures, each as PNG and SVG | [RQ1–RQ4 analysis report](../research/2_rq1-rq4_landscape/analysis_report.md) |
| [phase5/](phase5/) | RQ5: reference counts, concentration and candidate-pool coverage | 5 PNG | [Reference EDA](../research/3_rq5_references/PHASE5_REFERENCE_EDA_REPORT.md), [feasibility](../research/3_rq5_references/PHASE5_FEASIBILITY_REPORT.md) and [coverage reassessment](../research/3_rq5_references/PHASE5_COVERAGE_REASSESSMENT.md) |
| [topic_model/](topic_model/) | The classifier: model comparison, per-topic F1, confusion matrix, open-set ROC | 9 PNG | [Model report](../topic_model/final_report.md) and the [other classifier reports](../topic_model/README.md) |
| [../research/4_rq6_topic_labels/](../research/4_rq6_topic_labels/) (next to the reports) | RQ6: topic support, co-occurrence and score gaps | 6 PNG | [RQ6 report](../research/4_rq6_topic_labels/rq6_report.md) |

PNG files are for reports and slides. The SVG files are the same RQ1–RQ4
figures as vector graphics, for printing or enlarging.

The RQ1–RQ6 files are byte-identical copies of figures in the
[main runs](../../data/README.md#main-runs).
[phase4_figure_publication.json](phase4_figure_publication.json) records the
SHA-256 of the RQ1–RQ4 PNG files, the run's own manifest covers the SVG files,
and [topic_model/manifest.json](topic_model/manifest.json) covers the classifier
figures, which are drawn from the model runs' results. The folder names `phase4` and `phase5` are referenced by generated
reports, so they keep the names of the original research phases.
