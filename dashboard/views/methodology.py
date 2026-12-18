"""Methodology & Model Evaluation: research design, evidence boundaries and model limits."""

import json

import pandas as pd
import streamlit as st

from ai_research_trends.web.evidence import ROOT, load_published_evidence
from ai_research_trends.web.service import artifact_paths, current_2025_test_notice
from ai_research_trends.web.ui import header, published_figure

model_path = artifact_paths()[1]
header("Methodology & Model Evaluation", "Research design, evidence boundaries, and honest model limitations.")
evidence = load_published_evidence()
comparison = evidence["model_comparison"]
open_set = evidence["open_set"]
st.subheader("Collection and preprocessing")
st.write("The approved population is non-retracted OpenAlex article/review/preprint works dated 2020–2025 with primary "
         "subfield 1702 or 1707. Complete OpenAlex aggregates answer publication-count questions. The separate "
         "12,000-work year-stratified detailed sample supports bibliometric descriptions; its nominal weights are not "
         "certified inverse inclusion probabilities.")
st.write("Nested work records were normalized into eight Parquet tables, preserving unique Work IDs, multi-valued "
         "topic/affiliation/reference relationships, missing metadata and source checksums. The targeted 2,515-work "
         "expansion contributes only to historical ML training, never to population prevalence or the original paper "
         "index.")
st.subheader("Temporal split, features and fitted models")
st.write(f"The fourteen-topic supervised task predicts OpenAlex machine-assigned primary-topic silver labels from title "
         f"and abstract only. Version groups were isolated by the original protocol: 2020–2023 historical train, "
         f"original-sample 2024 development, and a 2025 temporal hold-out. {current_2025_test_notice()} TF-IDF was fit "
         f"inside historical training folds. Candidate models were ComplementNB, Logistic Regression and Linear SVM; "
         f"the selected saved model is TF-IDF plus LinearSVC(C=1).")
st.subheader("Closed-set model comparison · 2024 development")
st.dataframe(pd.DataFrame(comparison["methods"]), hide_index=True, column_config={
    "name": "Method",
    "macro_f1": st.column_config.NumberColumn("Macro-F1", format="%.3f"),
    "accuracy": st.column_config.NumberColumn("Accuracy", format="%.3f")})
st.caption(f"Same {comparison['validation_in_catalogue']} original-sample 2024 in-catalogue works; macro-F1 and "
           "accuracy measure agreement with OpenAlex silver labels, not independent topic truth.",
           help=f"Source SHA-256 {comparison['source_sha256']}")
published_figure("reports/figures/topic_model/model_comparison.png",
                 "Published model comparison on the same 681 in-catalogue 2024 development works.")
st.subheader("Training expansion ablation and classwise errors")
original_svm = next(item for item in comparison["methods"] if item["name"] == "Linear SVM · original only")
expanded_svm = next(item for item in comparison["methods"] if item["name"] == "Linear SVM · expanded")
low_diff, high_diff = comparison["ablation_bootstrap_macro_f1_difference_95"]
st.write(f"The expanded training set has {comparison['training_original_selected']:,} original plus "
         f"{comparison['training_expansion_selected']:,} targeted selected-topic examples. Original-only SVM macro-F1 "
         f"was {original_svm['macro_f1']:.4f} versus {expanded_svm['macro_f1']:.4f} with expansion on the same "
         f"development denominator. A paired 500-resample bootstrap interval for the difference was "
         f"[{low_diff:.4f}, {high_diff:.4f}]. It does not address silver-label error or future-year generalization.")
published_figure("reports/figures/topic_model/per_class_f1.png",
                 "Per-class F1 against OpenAlex primary-topic labels; class denominators vary.", width=1000)
published_figure("reports/figures/topic_model/confusion.png",
                 "Confusion matrix on the 2024 in-catalogue development set; disagreements may reflect "
                 "overlapping labels.", width=820)
st.subheader("Open-set rejection · 2024 development only")
a, b, c = st.columns(3)
a.metric("In-catalogue acceptance", f"{open_set['in_catalogue_acceptance']:.1%}")
b.metric("Outside false acceptance", f"{open_set['outside_false_acceptance']:.1%}")
c.metric("AUROC", f"{open_set['auroc']:.3f}")
st.write(f"Threshold calibration used {open_set['calibration_n']} works; a separate version-group evaluation used "
         f"{open_set['evaluation_n']} works ({open_set['evaluation_in_catalogue']} in-catalogue, "
         f"{open_set['evaluation_outside_catalogue']} outside). The frozen SVM-margin threshold is "
         f"{open_set['threshold']:.6f}; margins are not probabilities. Of the suggestions it accepted, "
         f"{open_set['accepted_correct_precision_all']:.1%} matched the OpenAlex label "
         f"({open_set['accuracy_among_accepted_in']:.1%} for in-catalogue works). Correct accepted placement across "
         f"all eligible evaluation works was {open_set['end_to_end_correct_placement']:.1%}.")
published_figure("reports/figures/topic_model/open_set_roc.png",
                 "2024 development open-set ROC; the 2025 hold-out result is reported below.", width=560)
st.warning(f"The 20% outside false-acceptance calibration target was not met on the 2024 evaluation group (observed "
           f"{open_set['outside_false_acceptance']:.2%}). Model selection also used 2024 development results; the 2024 "
           f"open-set check is not fully external. Never place a topic automatically.")
final = evidence["final_test_2025"]
st.subheader("2025 temporal hold-out · evaluated once")
a, b, c, d = st.columns(4)
a.metric("Macro-F1 (in-catalogue)", f"{final['closed_macro_f1']:.4f}")
b.metric("In-catalogue acceptance", f"{final['in_catalogue_acceptance']:.1%}")
c.metric("Outside false acceptance", f"{final['outside_false_acceptance']:.1%}")
d.metric("AUROC", f"{final['auroc']:.3f}")
accepted = final["accepted_in_catalogue"] + final["accepted_outside_catalogue"]
a, b = st.columns(2)
a.metric("Accepted suggestions that were correct", f"{final['accepted_correct_precision_all']:.1%}",
         help=f"{final['correct_accepted']:,} of the {accepted:,} suggestions the model accepted matched the "
              f"paper's OpenAlex primary topic. The others were "
              f"{final['accepted_in_catalogue'] - final['correct_accepted']:,} wrong topics for papers in the "
              f"fourteen topics and {final['accepted_outside_catalogue']:,} papers outside them. This is the "
              "figure to expect for a draft whose topic is not known in advance.")
b.metric("Same, papers in the fourteen topics only", f"{final['accuracy_among_accepted_in']:.1%}",
         help=f"{final['correct_accepted']:,} of the {final['accepted_in_catalogue']:,} accepted suggestions for "
              "papers whose OpenAlex topic is one of the fourteen. It leaves out papers outside the catalogue, so it "
              "is higher than what an unknown draft should expect.")
low, high = final["closed_macro_f1_bootstrap_95"]
far_low, far_high = final["outside_false_acceptance_bootstrap_95"]
st.write(f"The unchanged frozen model and 2024 threshold were applied once to {final['open_set_total']:,} eligible "
         f"original-sample 2025 works ({final['closed_set_in_catalogue']} in-catalogue, "
         f"{final['open_set_outside_catalogue']:,} outside). Macro-F1 {final['closed_macro_f1']:.4f} (bootstrap 95% "
         f"[{low:.4f}, {high:.4f}]) is close to the 2024 development value {expanded_svm['macro_f1']:.4f}. Outside "
         f"false acceptance was {final['outside_false_acceptance']:.2%} ([{far_low:.2%}, {far_high:.2%}]), again "
         f"above the 20% target. Correct accepted placement across all eligible works was "
         f"{final['end_to_end_correct_placement']:.1%}.")
st.caption(f"Authorized by {final['authorization']} after human review was withdrawn; agreement with OpenAlex silver "
           "labels only.", help=f"Source SHA-256 {final['source_sha256']}")
st.subheader("Quarterly refresh")
st.write("From January 2027, a quarterly candidate retrains the same TF-IDF + Linear SVM on every labelled 2020–2025 "
         "work (the 2024 and 2025 tables have served their one-off evaluation of the frozen model above) plus synced "
         "2026+ works published before the latest quarter. It replaces the active model only if it passes the "
         "comparative gates on that quarter, which it never trains on; the frozen bundle itself is never modified.")
st.subheader("Governance and research limits")
try:
    config = json.loads((model_path / "frozen_config.json").read_text())
    st.caption(f"Verified local model: {config.get('model_version')} · {config.get('model_family')} · "
               f"{config.get('score_method')}")
except OSError:
    st.warning("Local model bundle unavailable; research explorer remains usable.")
st.write(f"No independent human semantic review was performed; metrics measure agreement with OpenAlex silver labels. "
         f"{current_2025_test_notice()} Citation counts are age-dependent, FWCI is missing for every sampled preprint, "
         f"affiliation coverage is incomplete, and OA comparisons are observational rather than causal. The app is a "
         f"local research prototype; private artifacts and redistribution rights prevent a public deployment claim.")
reports = (
    ("Download academic report (PDF)", ROOT / "deliverables/english/report/main.pdf",
     "AI_Research_Trends_Report.pdf", "application/pdf"),
    ("Download Phase 3 ML report (Markdown)", ROOT / "reports/topic_model/final_report.md",
     "final_report.md", "text/markdown"),
)
for column, (label, path, file_name, mime) in zip(st.columns(len(reports)), reports):
    if path.is_file():
        column.download_button(label, path.read_bytes(), file_name=file_name, mime=mime,
                               icon=":material/download:", width="stretch")
    else:
        column.warning(f"Optional report unavailable locally: {path.name}")
