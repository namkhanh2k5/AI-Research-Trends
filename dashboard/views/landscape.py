"""Research Landscape: RQ1–RQ6, keeping population, sample and ML evidence distinct."""

import pandas as pd
import plotly.express as px
import streamlit as st

from ai_research_trends.web.evidence import ROOT, load_published_evidence, native_topic_trends
from ai_research_trends.web.ui import (YEAR_LABELS, caption, chart, header, human_date, published_figure,
                                       research_data, ytd_caveat, ytd_period, ytd_snapshot)
from ai_research_trends.web.ytd_counts import change_percent

data = research_data()
header("Research Landscape", "Six research questions about AI and computer vision publishing, 2020–2025.")
evidence = load_published_evidence()
tabs = st.tabs(["RQ1 · Publications", "RQ2 · Citations", "RQ3 · Open Access",
                "RQ4 · Collaboration", "RQ5 · References", "RQ6 · Topic labels"])
with tabs[0]:
    frame = pd.DataFrame(data.get_publication_trends())
    chart(px.bar(frame, x="year", y="work_count", labels=YEAR_LABELS, text_auto=".3s"),
          "AI/CV papers published per year")
    st.dataframe(frame[["year", "work_count", "yoy_growth_percent"]], hide_index=True, placeholder="—",
                 column_config={
                     "year": st.column_config.NumberColumn("Year", format="%d"),
                     "work_count": st.column_config.NumberColumn("Works", format="localized"),
                     "yoy_growth_percent": st.column_config.NumberColumn("Change vs previous year",
                                                                         format="%+.1f%%")})
    caption("Complete OpenAlex counts, 2020–2025",
            "non-retracted articles, reviews and preprints whose primary subfield is Artificial Intelligence (1702) "
            "or Computer Vision and Pattern Recognition (1707); not the study sample.")
    snapshot = ytd_snapshot()
    if snapshot:
        current, previous = snapshot["current"], snapshot["previous"]
        st.subheader(f"{current['year']} so far")
        st.badge("Exploratory · live snapshot", icon=":material/science:", color="orange")
        change = change_percent(snapshot)
        a, b, c = st.columns(3)
        a.metric(f"Works, {ytd_period(snapshot)} {current['year']}", f"{current['works']:,}", height="stretch",
                 delta=None if change is None else f"{change:+.1f}% vs same span of {previous['year']}",
                 delta_color="off")
        b.metric(f"Same span of {previous['year']}", f"{previous['works']:,}", height="stretch")
        c.metric(f"Live {snapshot['previous_full_year']['year']} full year",
                 f"{snapshot['previous_full_year']['works']:,}", height="stretch",
                 help="From the same live snapshot, for context on how far earlier years have shifted.")
        study_previous = frame.loc[frame.year.eq(snapshot["previous_full_year"]["year"]), "work_count"]
        caption(f"Live OpenAlex aggregate snapshot {human_date(snapshot['retrieved_at_utc'])}, same population "
                "definition", ytd_caveat(snapshot, int(study_previous.iloc[0]) if len(study_previous) else None))
    if series := native_topic_trends():
        topics = pd.DataFrame(series).assign(series=lambda f: f.series.str.removesuffix("_primary_non_retracted")
                                             .str.replace("_", " ").str.capitalize())
        chart(px.line(topics, x="year", y="work_count", color="series", markers=True,
                      labels={**YEAR_LABELS, "series": "Topic"}),
              "Papers with selected OpenAlex topics, per year", height=380)
        caption("Complete OpenAlex topic counts, Phase 4 run",
                "a paper can have several of these topics, so the lines overlap and cannot be added up. These "
                "topics do not divide AI/CV between them.")
    else:
        published_figure("reports/figures/phase4/rq1_native_topic_trends.png",
                         "Overlapping native-topic aggregate series within the defined AI/CV corpus; counts cannot "
                         "be summed.")
with tabs[1]:
    frame = pd.DataFrame(data.get_citation_summary())
    overall = frame[(frame.group_by == "all") & (frame.metric == "cited_by_count")].iloc[0]
    a, b, c, d = st.columns(4)
    a.metric("Median citations", f"{overall['median']:g}")
    b.metric("Mean citations", f"{overall['mean']:.1f}")
    c.metric("Works with zero citations", f"{overall['zero_percent']:.1f}%")
    d.metric("90th percentile", f"{overall['p90']:g}")
    yearly = frame[(frame.group_by == "publication_year") & (frame.metric == "cited_by_count")].copy()
    yearly["group"] = yearly["group"].astype(int)
    chart(px.bar(yearly, x="group", y="median", text_auto=True,
                 labels={"group": "Publication year", "median": "Median citations"}),
          "Median citations by publication year — original detailed sample")
    with st.expander("Full citation summary (all sampled works)"):
        st.dataframe(frame[frame.group_by == "all"], hide_index=True)
    caption("Original 12,000-work sample",
            "Citations depend on publication age and do not measure scientific quality. FWCI is unavailable for "
            "all sampled preprints.")
    published_figure("reports/figures/phase4/rq2_fwci_by_subfield.png",
                     "FWCI among observed complete cases in the original sample; all sampled preprints lack FWCI.")
with tabs[2]:
    frame = pd.DataFrame(data.get_oa_summary()).sort_values("n", ascending=False)
    chart(px.bar(frame, x="oa_status", y="n", text_auto=",", labels={"oa_status": "OA status",
                                                                   "n": "Sampled works"}),
          "Observed OA statuses — original detailed sample", years=False)
    st.dataframe(frame[["oa_status", "n", "median_citations", "fwci_coverage_percent"]], hide_index=True,
                 column_config={
                     "oa_status": "OA status",
                     "n": st.column_config.NumberColumn("Sampled works", format="localized"),
                     "median_citations": st.column_config.NumberColumn("Median citations", format="%g"),
                     "fwci_coverage_percent": st.column_config.NumberColumn("FWCI coverage", format="%.1f%%")})
    caption("Original 12,000-work sample",
            "The adjusted Phase 4 analysis finds associations, not causal OA effects; groups differ in year/type "
            "composition.")
    published_figure("reports/figures/phase4/rq3_adjusted_coefficients.png",
                     "Phase 4 adjusted six-status OLS on ln(1 + citations), HC3 95% intervals; original sample, not "
                     "a causal effect.")
    st.write("Gold versus closed: β = +0.463, HC3 95% CI [0.396, 0.531]. Green versus closed: β = +0.178, CI "
             "[0.087, 0.269]. The unadjusted binary model instead pools all OA statuses (β = −0.330); these are "
             "different contrasts. Green contains many preprints and all sampled preprints lack FWCI.")
with tabs[3]:
    info = data.get_collaboration_summary()
    frame = pd.DataFrame(info["collaboration_descriptives"])
    overall = frame[frame.group_by == "all"].iloc[0]
    a, b, c = st.columns(3)
    a.metric("Median authors per work", f"{overall['median_authorships']:g}")
    b.metric("International co-affiliation", f"{overall['international_rate_known_percent']:.1f}%",
             help=f"Among {int(overall['international_known_denominator']):,} sampled works whose affiliation "
                  "countries are known.")
    c.metric("Works without an observed institution", f"{int(overall['zero_observed_institutions']):,}")
    pairs = (pd.DataFrame(info["country_collaboration_edges"])
             .sort_values(["weight_works", "country_a", "country_b"], ascending=[False, True, True]))
    st.markdown("**Top 20 sampled country co-affiliation pairs**")
    st.dataframe(pairs.head(20), hide_index=True, column_config={
        "country_a": "Country A", "country_b": "Country B",
        "weight_works": st.column_config.NumberColumn("Weight (works)", format="localized"),
        "supporting_unique_works": st.column_config.NumberColumn("Supporting unique works", format="localized"),
        "complete_coverage_works": st.column_config.NumberColumn("Complete-coverage works", format="localized")})
    with st.expander("All collaboration descriptives (all sampled works)"):
        st.dataframe(frame[frame.group_by == "all"], hide_index=True)
    caption("Sampled co-affiliation network",
            "Country means affiliation geography, not nationality. Missing affiliations must not be interpreted as "
            "no collaboration.")
    published_figure("reports/figures/phase4/rq4_country_network.png",
                     "Sampled country co-affiliation links, not a complete global AI collaboration network.")
with tabs[4]:
    reference = evidence["reference_context"]
    st.subheader("Historical reference context, not a recommender evaluation")
    a, b, c = st.columns(3)
    a.metric("Reference edges in original sample", f"{reference['reference_edges']:,}")
    b.metric("Distinct referenced Work IDs", f"{reference['unique_referenced_work_ids']:,}")
    c.metric("2023 evaluation queries", f"{reference['evaluation_queries']:,}")
    st.write(f"With at least {reference['minimum_historical_citers']} distinct "
             f"2020–{reference['historical_cutoff_year']} citing works, the original *eligible-query* pool had "
             f"{reference['original_pool_candidate_ids']:,} IDs and median 2023 ID overlap "
             f"{reference['original_pool_median_id_overlap']:.1%}. Allowing all historical edge-bearing works gave "
             f"{reference['all_historical_pool_candidate_ids']:,} IDs and "
             f"{reference['all_historical_pool_median_id_overlap']:.1%}. These are different pool definitions, not "
             "retrieval accuracy.")
    published_figure("reports/figures/phase5/pool_saturation_2023.png",
                     "Historical 2020–2022 sampled citing-work subsets versus 2023 reference-ID overlap; no "
                     "extrapolated population claim.")
    st.warning(f"A bounded metadata-subset retrieval diagnostic reached only "
               f"{reference['bounded_retrieval_end_to_end_recall_at_20']:.2%} mean end-to-end Recall@20. The project "
               "therefore rejected citation-aware literature recommendation as its main ML task; this does not "
               "measure semantic relevance for uncited papers.")
    caption("Verified Phase 5 historical-pool audit", reference["source"])
with tabs[5]:
    st.subheader("Reliability limits of fourteen OpenAlex primary-topic silver labels")
    support = pd.read_csv(ROOT / evidence["rq6"]["source"])
    support = support[["short_id", "official_name", "integrated_train_usable", "validation_2024_usable",
                       "missing_abstract_rate"]].assign(missing_abstract_rate=lambda f: f.missing_abstract_rate * 100)
    st.dataframe(support, hide_index=True, column_config={
        "short_id": "Topic ID", "official_name": "Topic",
        "integrated_train_usable": st.column_config.NumberColumn("Usable training works", format="localized"),
        "validation_2024_usable": st.column_config.NumberColumn("Usable 2024 development works",
                                                                format="localized"),
        "missing_abstract_rate": st.column_config.NumberColumn("Missing abstracts", format="%.1f%%")})
    published_figure("reports/research/4_rq6_topic_labels/label_audit/figures/rq6_topic_cooccurrence.png",
                     "Top-three OpenAlex topic memberships can overlap in the original sample; overlap is not label "
                     "error.")
    published_figure("reports/research/4_rq6_topic_labels/label_audit/figures/rq6_score_gaps.png",
                     "OpenAlex top-one/top-two score gaps are model outputs, not calibrated probabilities or quality "
                     "scores.")
    st.warning("No independent human semantic review was performed. Missing abstracts vary by topic; no website "
               "metric establishes the true accuracy of OpenAlex labels.")
    caption("Verified RQ6 aggregate audit, original sample and integrated train", evidence["rq6"]["source"])
