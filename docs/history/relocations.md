# Where files moved in the December 2026 reorganization

On 2026-12-07 the documentation and reports were reorganized so that a new
reader can follow them. Files were moved and renamed, not rewritten. The only
edits were to file references: relative Markdown links were updated everywhere
so they still resolve, and plain-text path mentions were updated in current
documents. Historical documents may still mention old paths in plain text.

Files whose SHA-256 is recorded in a manifest are byte-identical to the
originals: `docs/06_statistical_analysis_plan.md`,
`docs/history/protocols/FINALIZATION_P2_INTEGRATION_PROTOCOL.md`, the
generated RQ5 reports and every CSV, PNG and `manifest.json` listed below.

Nothing under `data/`, `models/`, `config/` or `src/` was renamed, because
those paths are recorded in SHA-256 manifests. Manifests and historical
reports therefore still mention the **old** paths below. Code that reads a
recorded path falls back to its new location through
`RELOCATED` in [`src/ai_research_trends/artifact_paths.py`](../../src/ai_research_trends/artifact_paths.py).

## Whole folders

| Old folder | New folder | Files |
|---|---|---:|
| `docs/protocols/` | `docs/history/protocols/` | 10 |
| `reports/figures/finalization_p3/` | `reports/figures/topic_model/` | 10 |
| `reports/finalization_p1/` | `reports/topic_model/training_data/tables/` | 13 |
| `reports/finalization_p2/` | `reports/research/4_rq6_topic_labels/label_audit/` | 14 |
| `reports/research/phase5/` | `reports/research/3_rq5_references/` | 6 |

## Individual files: Root and docs/

| Old path | New path |
|---|---|
| `PROJECT_HANDOFF.md` | `docs/history/project_handoff.md` |
| `docs/DATA_COLLECTION_STRATEGY.md` | `docs/04_data_collection_strategy.md` |
| `docs/DATA_DICTIONARY.md` | `docs/05_data_dictionary.md` |
| `docs/DEPLOYMENT_GUIDE.md` | `docs/11_deployment_guide.md` |
| `docs/FINALIZATION_P2_INTEGRATION_PROTOCOL.md` | `docs/history/protocols/FINALIZATION_P2_INTEGRATION_PROTOCOL.md` |
| `docs/MODEL_AND_DATA_ARTIFACTS.md` | `docs/07_model_and_data_artifacts.md` |
| `docs/PHASE4_STATISTICAL_ANALYSIS_PLAN.md` | `docs/06_statistical_analysis_plan.md` |
| `docs/PROJECT_OVERVIEW.md` | `docs/01_project_overview.md` |
| `docs/REPRODUCIBILITY.md` | `docs/08_reproducibility.md` |
| `docs/RESEARCH_METHODOLOGY.md` | `docs/03_research_methodology.md` |
| `docs/RESEARCH_QUESTIONS.md` | `docs/02_research_questions.md` |
| `docs/SCHEDULED_UPDATES.md` | `docs/10_scheduled_updates.md` |
| `docs/WEB_APPLICATION.md` | `docs/09_web_application.md` |
| `docs/archive/REPOSITORY_CLEANUP.md` | `docs/history/repository_cleanup.md` |
| `docs/presentation/PHASE4_PRESENTATION_BRIEF.md` | `docs/history/phase4_presentation_brief.md` |

## Individual files: reports/

| Old path | New path |
|---|---|
| `reports/FINALIZATION_P4_1_AUDIT_ISSUES.json` | `reports/history/process/p4_1_audit_issues.json` |
| `reports/FINALIZATION_P4_RESEARCH_EVIDENCE.json` | `reports/web_app/research_evidence.json` |
| `reports/PHASE4_FIGURE_PUBLICATION.json` | `reports/figures/phase4_figure_publication.json` |
| `reports/application/FINALIZATION_P4_DEPLOYMENT_REPORT.md` | `reports/history/process/p4_deployment_report.md` |
| `reports/application/FINALIZATION_P4_FINAL_DELIVERY_REPORT.md` | `reports/history/process/p4_final_delivery_report.md` |
| `reports/application/FINALIZATION_P4_REMEDIATION_REPORT.md` | `reports/history/process/p4_remediation_report.md` |
| `reports/application/FINALIZATION_P4_SCIENTIFIC_CONSISTENCY_AUDIT.md` | `reports/history/process/p4_scientific_consistency_audit.md` |
| `reports/application/FINALIZATION_P4_TESTING_REPORT.md` | `reports/history/process/p4_testing_report.md` |
| `reports/application/FINALIZATION_P4_WEB_IMPLEMENTATION_REPORT.md` | `reports/history/process/p4_web_implementation_report.md` |
| `reports/application/PAPER_DISCOVERY_TECHNICAL_EVALUATION.md` | `reports/web_app/paper_discovery_evaluation.md` |
| `reports/audit/DEEP_REFACTOR_REPORT.md` | `reports/history/audits/deep_refactor_report.md` |
| `reports/audit/FINAL_INDEPENDENT_PROJECT_AUDIT.md` | `reports/history/audits/final_independent_project_audit.md` |
| `reports/audit/FINAL_REPOSITORY_SIMPLIFICATION.md` | `reports/history/audits/final_repository_simplification.md` |
| `reports/audit/REORGANIZATION_INVENTORY.md` | `reports/history/audits/reorganization_inventory.md` |
| `reports/audit/REPOSITORY_REORGANIZATION_REPORT.md` | `reports/history/audits/repository_reorganization_report.md` |
| `reports/final_audit/ACADEMIC_REPORT_REVIEW.md` | `reports/history/final_audit/academic_report_review.md` |
| `reports/final_audit/DATA_INTEGRITY.md` | `reports/history/final_audit/data_integrity.md` |
| `reports/final_audit/DEPLOYMENT_AND_CI_REVIEW.md` | `reports/history/final_audit/deployment_and_ci_review.md` |
| `reports/final_audit/ML_REVIEW.md` | `reports/history/final_audit/ml_review.md` |
| `reports/final_audit/PRESENTATION_REVIEW.md` | `reports/history/final_audit/presentation_review.md` |
| `reports/final_audit/REQUIRED_FIXES.md` | `reports/history/final_audit/required_fixes.md` |
| `reports/final_audit/SCIENTIFIC_REVIEW.md` | `reports/history/final_audit/scientific_review.md` |
| `reports/final_audit/UI_RESPONSIVE_REVIEW.md` | `reports/history/final_audit/ui_responsive_review.md` |
| `reports/final_audit/WEB_FUNCTIONAL_REVIEW.md` | `reports/history/final_audit/web_functional_review.md` |
| `reports/machine_learning/FINALIZATION_P3_DATA_EXPANSION_ABLATION.md` | `reports/topic_model/data_expansion_ablation.md` |
| `reports/machine_learning/FINALIZATION_P3_ERROR_DIAGNOSTICS.md` | `reports/topic_model/error_diagnostics.md` |
| `reports/machine_learning/FINALIZATION_P3_FINAL_ML_REPORT.md` | `reports/topic_model/final_report.md` |
| `reports/machine_learning/FINALIZATION_P3_FINAL_TEST_STATUS.md` | `reports/topic_model/final_test_2025.md` |
| `reports/machine_learning/FINALIZATION_P3_HUMAN_VALIDATION_STATUS.md` | `reports/topic_model/human_validation_status.md` |
| `reports/machine_learning/FINALIZATION_P3_INFERENCE_INTEGRATION.md` | `reports/topic_model/inference_integration.md` |
| `reports/machine_learning/FINALIZATION_P3_MODEL_COMPARISON.md` | `reports/topic_model/model_comparison.md` |
| `reports/machine_learning/FINALIZATION_P3_MODEL_SELECTION.md` | `reports/topic_model/model_selection.md` |
| `reports/machine_learning/FINALIZATION_P3_OPEN_SET_EVALUATION.md` | `reports/topic_model/open_set_evaluation.md` |
| `reports/machine_learning/data_expansion/FINALIZATION_P1_COLLECTION_PLAN.md` | `reports/topic_model/training_data/collection_plan.md` |
| `reports/machine_learning/data_expansion/FINALIZATION_P1_DATA_GAP_AUDIT.md` | `reports/topic_model/training_data/data_gap_audit.md` |
| `reports/machine_learning/data_expansion/FINALIZATION_P1_EXPANSION_REPORT.md` | `reports/topic_model/training_data/expansion_report.md` |
| `reports/machine_learning/data_expansion/FINALIZATION_P1_LABEL_DRIFT_AUDIT.md` | `reports/topic_model/training_data/label_drift_audit.md` |
| `reports/machine_learning/integration/FINALIZATION_P2_DATA_INTEGRATION_REPORT.md` | `reports/topic_model/training_data/integration_report.md` |
| `reports/machine_learning/integration/FINALIZATION_P2_FINAL_REPORT.md` | `reports/history/process/p2_integration_final_report.md` |
| `reports/machine_learning/integration/FINALIZATION_P2_HUMAN_VALIDATION_STATUS.md` | `reports/history/process/p2_human_validation_status.md` |
| `reports/machine_learning/integration/FINALIZATION_P2_WEB_DATA_READINESS.md` | `reports/history/process/p2_web_data_readiness.md` |
| `reports/phase6/FINALIZATION_P2_RQ6_TOPIC_LABEL_ANALYSIS.md` | `reports/research/4_rq6_topic_labels/label_reliability_analysis.md` |
| `reports/phase6/PHASE6A_TOPIC_CLASSIFICATION_FEASIBILITY.md` | `reports/research/4_rq6_topic_labels/classification_feasibility.md` |
| `reports/phase6/PHASE6B_FINAL_TOPIC_VALIDATION_REPORT.md` | `reports/research/4_rq6_topic_labels/topic_catalogue_validation.md` |
| `reports/phase6/PHASE6_REPORT.md` | `reports/research/4_rq6_topic_labels/rq6_report.md` |
| `reports/phase6/artifact_map.json` | `reports/research/4_rq6_topic_labels/artifact_map.json` |
| `reports/phase6/figures/topic_support.png` | `reports/research/4_rq6_topic_labels/figures/topic_support.png` |
| `reports/phase6/pilot/README.md` | `reports/research/4_rq6_topic_labels/pilot/README.md` |
| `reports/phase6/pilot/confusion_matrix.csv` | `reports/research/4_rq6_topic_labels/pilot/confusion_matrix.csv` |
| `reports/phase6/pilot/per_class.csv` | `reports/research/4_rq6_topic_labels/pilot/per_class.csv` |
| `reports/phase6/pilot/scope_review.csv` | `reports/research/4_rq6_topic_labels/pilot/scope_review.csv` |
| `reports/phase6/pilot/top3_cooccurrence.csv` | `reports/research/4_rq6_topic_labels/pilot/top3_cooccurrence.csv` |
| `reports/phase6/pilot/topic_by_language.csv` | `reports/research/4_rq6_topic_labels/pilot/topic_by_language.csv` |
| `reports/phase6/pilot/topic_by_type.csv` | `reports/research/4_rq6_topic_labels/pilot/topic_by_type.csv` |
| `reports/phase6/pilot/topic_by_year.csv` | `reports/research/4_rq6_topic_labels/pilot/topic_by_year.csv` |
| `reports/phase6/pilot/topic_summary.csv` | `reports/research/4_rq6_topic_labels/pilot/topic_summary.csv` |
| `reports/phase6/validation/README.md` | `reports/research/4_rq6_topic_labels/validation/README.md` |
| `reports/phase6/validation/catalogue_a_linear_svm_confusion.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_a_linear_svm_confusion.csv` |
| `reports/phase6/validation/catalogue_a_linear_svm_per_class.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_a_linear_svm_per_class.csv` |
| `reports/phase6/validation/catalogue_a_svm_ablation.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_a_svm_ablation.csv` |
| `reports/phase6/validation/catalogue_a_svm_top_terms.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_a_svm_top_terms.csv` |
| `reports/phase6/validation/catalogue_b_coverage_language.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_b_coverage_language.csv` |
| `reports/phase6/validation/catalogue_b_coverage_subfield.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_b_coverage_subfield.csv` |
| `reports/phase6/validation/catalogue_b_coverage_work_type.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_b_coverage_work_type.csv` |
| `reports/phase6/validation/catalogue_b_coverage_year.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_b_coverage_year.csv` |
| `reports/phase6/validation/catalogue_b_linear_svm_confusion.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_b_linear_svm_confusion.csv` |
| `reports/phase6/validation/catalogue_b_linear_svm_per_class.csv` | `reports/research/4_rq6_topic_labels/validation/catalogue_b_linear_svm_per_class.csv` |
| `reports/phase6/validation/scope_review.csv` | `reports/research/4_rq6_topic_labels/validation/scope_review.csv` |
| `reports/phase6/validation/summary.json` | `reports/research/4_rq6_topic_labels/validation/summary.json` |
| `reports/research/phase1/PRE_PHASE2_REVIEW.md` | `reports/history/planning/pre_collection_review.md` |
| `reports/research/phase1/data_feasibility.md` | `reports/history/planning/data_feasibility.md` |
| `reports/research/phase1/topic_discovery.md` | `reports/history/planning/topic_discovery.md` |
| `reports/research/phase2/PHASE2_COLLECTION_FINAL_GATE.md` | `reports/history/planning/collection_final_gate.md` |
| `reports/research/phase2/PHASE2_COLLECTION_REPORT.md` | `reports/research/1_data_collection/collection_report.md` |
| `reports/research/phase3/PHASE3_DATA_QUALITY_REPORT.md` | `reports/research/1_data_collection/data_quality_report.md` |
| `reports/research/phase4/PHASE4_ANALYSIS_REPORT.md` | `reports/research/2_rq1-rq4_landscape/analysis_report.md` |
