# Documentation

The files are numbered in reading order. Files 01–08 describe the study and
09–11 describe the software.

## The study

| # | Document | Read it to learn… |
|---|---|---|
| 01 | [Project overview](01_project_overview.md) | What is studied, the six research questions and the three separate datasets |
| 02 | [Research questions](02_research_questions.md) | The original question definitions, written before any analysis |
| 03 | [Research methodology](03_research_methodology.md) | How each question is answered and how the results may (and may not) be interpreted |
| 04 | [Data collection strategy](04_data_collection_strategy.md) | How OpenAlex was queried and how the 12,000-work sample was drawn |
| 05 | [Data dictionary](05_data_dictionary.md) | The eight processed Parquet tables, their columns and their grain |
| 06 | [Statistical analysis plan](06_statistical_analysis_plan.md) | The RQ1–RQ4 models, fixed before the final results were run |
| 07 | [Model and data artifacts](07_model_and_data_artifacts.md) | What the frozen classifier bundle and the web data package contain |
| 08 | [Reproducibility](08_reproducibility.md) | Which runs produced which results, and how to verify or rebuild them |

## The software

| # | Document | Read it to learn… |
|---|---|---|
| 09 | [Web application](09_web_application.md) | What each dashboard page shows, paper search and the optional OpenAlex sync |
| 10 | [Scheduled updates](10_scheduled_updates.md) | The 14-day sync, year-to-date counts and the quarterly retrain with its promotion gates |
| 11 | [Deployment guide](11_deployment_guide.md) | Installing, restoring artifacts and running the app as a systemd service |

## History

[history/](history/README.md) keeps the pre-registered protocols, the old
project handoff and the record of where files moved. They document how the
project got here; the numbered documents above describe the current state.

The results themselves are in [reports/](../reports/README.md).
