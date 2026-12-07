# Topic classifier reports

The classifier reads a paper's title and abstract and suggests one of 14
OpenAlex topics, or answers "no confident match". It is TF-IDF features with a
Linear SVM. All scores measure agreement with OpenAlex's machine-assigned
labels, not human judgement.

## Reading order

1. [final_report.md](final_report.md): overview of the whole model, start here
2. [model_comparison.md](model_comparison.md): Naive Bayes, Logistic Regression and Linear SVM compared on 2024 data
3. [data_expansion_ablation.md](data_expansion_ablation.md): did the extra training works help?
4. [open_set_evaluation.md](open_set_evaluation.md): how the model rejects papers outside the 14 topics
5. [error_diagnostics.md](error_diagnostics.md): which topics get confused
6. [model_selection.md](model_selection.md): why this model was frozen
7. [final_test_2025.md](final_test_2025.md): the single evaluation on unseen 2025 papers
8. [inference_integration.md](inference_integration.md): how the saved bundle is loaded by the app
9. [human_validation_status.md](human_validation_status.md): why no human review was done

Figures are in [../figures/topic_model/](../figures/topic_model/).

## Training data

How the training set was built. "Finalization Phase 1/2" in the titles are
the software stages that added and merged extra training works.

| Report | What it covers |
|---|---|
| [training_data/data_gap_audit.md](training_data/data_gap_audit.md) | Which topics had too few training examples |
| [training_data/label_drift_audit.md](training_data/label_drift_audit.md) | Whether OpenAlex labels changed since the original snapshot |
| [training_data/collection_plan.md](training_data/collection_plan.md) | Plan for collecting extra examples |
| [training_data/expansion_report.md](training_data/expansion_report.md) | The 2,515 extra works that were collected |
| [training_data/integration_report.md](training_data/integration_report.md) | Merging them with the original sample without leakage |
| [training_data/tables/](training_data/tables/) | Aggregate CSV/JSON tables behind these reports |
