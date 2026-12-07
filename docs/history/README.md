# Documentation history

These documents record decisions as they were made. They are kept for the
record and are **not** a description of the current project. Some say that the
2025 test is sealed or that human review is pending; both are out of date. The
2025 hold-out was evaluated once on 2026-11-20, and human review was withdrawn.
The current state is described in the [numbered docs](../README.md).

| File | What it is |
|---|---|
| [relocations.md](relocations.md) | Table of old → new paths from the December 2026 reorganization |
| [project_handoff.md](project_handoff.md) | Map of the workspace written for the next developer (formerly `PROJECT_HANDOFF.md`) |
| [repository_cleanup.md](repository_cleanup.md) | Which artifacts were kept, deduplicated or removed, and why |
| [phase4_presentation_brief.md](phase4_presentation_brief.md) | Slide-by-slide brief for the RQ1–RQ4 presentation |
| [protocols/](protocols/) | Protocols written *before* each experiment, so results could not influence the rules |

## Protocols

| Protocol | Stage |
|---|---|
| [PHASE5_RQ5_PLAN.md](protocols/PHASE5_RQ5_PLAN.md) | RQ5 reference-network study and its go/no-go gate |
| [PHASE6_TOPIC_SELECTION_PROTOCOL.md](protocols/PHASE6_TOPIC_SELECTION_PROTOCOL.md) | Choosing the first topic catalogue (RQ6 pilot) |
| [PHASE6_HUMAN_ANNOTATION_GUIDELINES.md](protocols/PHASE6_HUMAN_ANNOTATION_GUIDELINES.md) | Planned blind label review (never carried out) |
| [PHASE6B_EXPANDED_CATALOGUE_PROTOCOL.md](protocols/PHASE6B_EXPANDED_CATALOGUE_PROTOCOL.md) | Expanding to the final 14-topic catalogue |
| [PHASE6B_DECISION_CRITERIA.md](protocols/PHASE6B_DECISION_CRITERIA.md) | Criteria fixed before seeing the expanded results |
| [PHASE6B_HUMAN_REVIEW_INSTRUCTIONS.md](protocols/PHASE6B_HUMAN_REVIEW_INSTRUCTIONS.md) | Reviewer instructions (review later withdrawn) |
| [FINALIZATION_P2_INTEGRATION_PROTOCOL.md](protocols/FINALIZATION_P2_INTEGRATION_PROTOCOL.md) | Merging the original sample with the extra training works |
| [FINALIZATION_P2_WEB_DATA_CONTRACT.md](protocols/FINALIZATION_P2_WEB_DATA_CONTRACT.md) | What data the web app may show |
| [FINALIZATION_P2_HUMAN_REVIEW.md](protocols/FINALIZATION_P2_HUMAN_REVIEW.md) | Independent label review handoff (withdrawn) |
| [FINALIZATION_P3_ML_EXPERIMENT_PROTOCOL.md](protocols/FINALIZATION_P3_ML_EXPERIMENT_PROTOCOL.md) | Model candidates, splits and metrics, fixed before training |
| [FINALIZATION_P3_FROZEN_EVALUATION_PROTOCOL.md](protocols/FINALIZATION_P3_FROZEN_EVALUATION_PROTOCOL.md) | The frozen model and the rules for the single 2025 test |

"Phase" names come from the original research plan (phases 1–6). "Finalization"
names (P1–P4) are the later software stages: extra training data (P1),
integration (P2), the final model (P3) and the web app (P4).

## Byte-locked files

`protocols/FINALIZATION_P2_INTEGRATION_PROTOCOL.md` is byte-identical to the
version whose SHA-256 is recorded in the integration manifests, so it was moved
without edits. Two consequences:

- Its link `../config/finalization_phase2_integration.yaml` was written for the
  old location `docs/`. The file is at
  [`config/finalization_phase2_integration.yaml`](../../config/finalization_phase2_integration.yaml).
- `openalex-integrate-topics` still defaults to the old path. To re-run it,
  pass `--protocol docs/history/protocols/FINALIZATION_P2_INTEGRATION_PROTOCOL.md`.
  Verification commands already find the file at its new location.

The same applies to [`../06_statistical_analysis_plan.md`](../06_statistical_analysis_plan.md),
formerly `docs/PHASE4_STATISTICAL_ANALYSIS_PLAN.md`, which has no stale links.
