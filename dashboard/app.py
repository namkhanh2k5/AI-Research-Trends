"""Local, read-only OpenAlex research explorer. Run: streamlit run dashboard/app.py"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from ai_research_trends.web.service import (
    artifact_paths, classify, current_2025_test_notice, discovery_path, doi_url, draft_fingerprint, load_discovery,
    load_model, load_research, model_activation_status, suggestion_message, sync_status, topic_brief,
)
from ai_research_trends.web.evidence import ROOT, load_published_evidence

st.set_page_config(page_title="AI/CV Research Landscape", page_icon="🔭", layout="wide")
# Colours use translucent greys so cards stay readable in both light and dark themes.
st.markdown("""<style>
.block-container {max-width: 1180px; padding-top: 2.5rem}
[data-testid="stMetric"] {background: rgba(128,128,128,.07); border: 1px solid rgba(128,128,128,.2);
                          border-radius: .75rem; padding: .75rem 1rem}
.stMarkdown, .stCaption {overflow-wrap: anywhere}
@media (max-width: 640px) {
  .block-container h1 {font-size: 2rem}
  [data-testid="stMetricValue"] {font-size: 1.75rem}
}
</style>""", unsafe_allow_html=True)

# Navigation label -> (URL slug, icon, one-line description for the Home page).
PAGES = {
    "Home": ("home", ":material/home:", ""),
    "Research Landscape": ("landscape", ":material/insights:",
                           "Six research questions: publication growth, citations, open access, collaboration, "
                           "references and topic-label reliability."),
    "Topic Explorer": ("topics", ":material/category:",
                       "Browse the fourteen native OpenAlex topics, their population trends and sampled papers, "
                       "or compare two topics."),
    "Classify My Research": ("classify", ":material/edit_note:",
                             "Paste a title and abstract to get three topic suggestions you confirm yourself, "
                             "and find papers with similar text."),
    "Paper Explorer": ("papers", ":material/search:",
                       "Filter the original 12,000 sampled works by keyword, year, topic, type and "
                       "open-access status."),
    "Methodology & Model Evaluation": ("methodology", ":material/science:",
                                       "How the data were collected, how the model was trained and evaluated, "
                                       "and the limits of the evidence."),
}
YEAR_LABELS = {"year": "Publication year", "work_count": "Works", "count": "Works"}


@st.cache_resource(show_spinner="Verifying local research data…")
def research(path: str):
    return load_research(Path(path))


@st.cache_resource(show_spinner="Verifying local model…")
def model(model_path: str, web_path: str):
    return load_model(Path(model_path), Path(web_path))


@st.cache_resource(show_spinner="Verifying local paper-discovery index…")
def paper_discovery(path: str):
    return load_discovery(Path(path))


# ---------------------------------------------------------------- formatting helpers

def md_escape(text: object) -> str:
    """Show external text (paper titles) literally, never as Markdown or LaTeX."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~$])", r"\\\1", str(text))


def md_link(label: str, url: str) -> str:
    return f"[{label}]({url.replace(' ', '%20').replace('(', '%28').replace(')', '%29')})"


def record_links(work_id: str, doi: str | None) -> str:
    links = [md_link("Open OpenAlex record", work_id)]
    if url := doi_url(doi):
        links.append(md_link("Open DOI", url))
    return " · ".join(links)


def _parse_time(value: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def human_date(value: object) -> str:
    """'2026-11-25' or an ISO timestamp -> '25 Nov 2026'; unknown formats pass through."""
    parsed = _parse_time(value)
    return f"{parsed.day} {parsed:%b %Y}" if parsed else str(value)


def human_time(value: object) -> str:
    parsed = _parse_time(value)
    if not parsed:
        return str(value)
    if parsed.tzinfo:
        parsed = parsed.astimezone(timezone.utc)
    return f"{parsed.day} {parsed:%b %Y, %H:%M} UTC"


def since(hours: float | None) -> str:
    if hours is None:
        return ""
    return f"{hours:.0f} hours ago" if hours < 48 else f"{hours / 24:.0f} days ago"


def caption(scope: str, detail: str = "") -> None:
    st.caption(f"Source: {scope}. {detail[:1].upper()}{detail[1:]}")


def header(title: str, subtitle: str) -> None:
    st.title(title)
    st.write(subtitle)


def chart(fig, title: str, *, years: bool = True, height: int = 340) -> None:
    """Plotly chart with the title as text above it, so long titles wrap on phones."""
    fig.update_layout(title=None, height=height, margin=dict(l=10, r=10, t=10, b=10), legend_title_text="",
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0))
    fig.update_yaxes(rangemode="tozero")  # counts start at zero so growth is not exaggerated
    fig.update_traces(selector=dict(type="bar"), textposition="outside", cliponaxis=False)  # a 0 stays visible
    if years:
        fig.update_xaxes(tickformat="d", dtick=1)
    st.markdown(f"**{title}**")
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def published_figure(relative_path: str, description: str, width: int = 760) -> None:
    """Display only a tracked, previously published figure; never synthesize results."""
    path = ROOT / relative_path
    if path.is_file():
        st.image(str(path), width=width)
        st.caption(description)
    else:
        st.warning(f"Published figure unavailable locally: {path.name}")


def go_to(page: str) -> None:
    st.session_state["nav"] = page


# ---------------------------------------------------------------- pages

def home(data) -> None:
    overview = data.get_research_overview()
    header("Explore AI & Computer Vision Research",
           "An evidence-based research landscape and assisted topic explorer, 2020–2025.")
    trends = pd.DataFrame(data.get_publication_trends())
    latest = trends.iloc[-1]
    a, b, c, d = st.columns(4)
    a.metric("AI/CV works, 2020–2025", f"{int(trends.work_count.sum()):,}", height="stretch",
             help="Complete defined OpenAlex population, summed over the six publication years.")
    b.metric(f"Works published in {int(latest.year)}", f"{int(latest.work_count):,}", height="stretch",
             delta=f"{latest.yoy_growth_percent:+.1f}% vs {int(latest.year) - 1}", delta_color="off")
    c.metric("Detailed sampled works", f"{overview['detailed_sample_works']:,}", height="stretch")
    d.metric("OpenAlex topics in catalogue", overview["selected_topics"], height="stretch")
    caption("Verified OpenAlex population aggregates and separate 12,000-work detailed sample",
            f"{overview['population_scope']}. {overview['sample_abstract_missing']:,} sampled works have no "
            "abstract.")
    chart(px.line(trends, x="year", y="work_count", markers=True, labels=YEAR_LABELS),
          "Annual publication counts — complete defined AI/CV corpus")
    st.subheader("What this site can help you do")
    st.write("Explore publication trends, citation and OA context, collaboration, fourteen native topics, and "
             "original sampled papers. A trained model can suggest topics for your own title and abstract; it "
             "never assigns one automatically.")
    cards = [name for name in PAGES if name != "Home"]
    for row in range(0, len(cards), 2):
        for column, name in zip(st.columns(2), cards[row:row + 2]):
            _, icon, blurb = PAGES[name]
            with column.container(border=True, height="stretch"):
                st.markdown(f"#### {icon} {name}")
                st.caption(blurb)
                st.button("Open", key=f"home_{PAGES[name][0]}", on_click=go_to, args=(name,),
                          icon=":material/arrow_forward:", icon_position="right")
    st.info(f"OpenAlex labels are machine-assigned silver labels; model scores measure agreement with them, not "
            f"human-judged topic truth. {current_2025_test_notice()} This corpus is not all global AI research.")


def landscape(data) -> None:
    header("Research Landscape",
           "Six questions; population aggregates, original-sample analyses and ML diagnostics remain distinct.")
    evidence = load_published_evidence()
    tabs = st.tabs(["RQ1 · Publications", "RQ2 · Citations", "RQ3 · Open Access",
                    "RQ4 · Collaboration", "RQ5 · References", "RQ6 · Topic labels"])
    with tabs[0]:
        frame = pd.DataFrame(data.get_publication_trends())
        chart(px.bar(frame, x="year", y="work_count", labels=YEAR_LABELS, text_auto=".3s"),
              "Complete non-retracted AI/CV primary-subfield population")
        st.dataframe(frame[["year", "work_count", "yoy_growth_percent"]], hide_index=True, placeholder="—",
                     column_config={
                         "year": st.column_config.NumberColumn("Year", format="%d"),
                         "work_count": st.column_config.NumberColumn("Works", format="localized"),
                         "yoy_growth_percent": st.column_config.NumberColumn("Change vs previous year",
                                                                             format="%+.1f%%")})
        caption("Complete OpenAlex aggregation, 2020–2025",
                "Defined primary subfields 1702/1707, article/review/preprint; not the detailed sample.")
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
                "Citations depend on publication age and do not measure scientific quality. FWCI is unavailable "
                "for all sampled preprints.")
        published_figure("reports/figures/phase4/rq2_fwci_by_subfield.png",
                         "FWCI among observed complete cases in the original sample; all sampled preprints lack "
                         "FWCI.")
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
                         "fwci_coverage_percent": st.column_config.NumberColumn("FWCI coverage",
                                                                                format="%.1f%%")})
        caption("Original 12,000-work sample",
                "The adjusted Phase 4 analysis finds associations, not causal OA effects; groups differ in "
                "year/type composition.")
        published_figure("reports/figures/phase4/rq3_adjusted_coefficients.png",
                         "Phase 4 adjusted six-status OLS on ln(1 + citations), HC3 95% intervals; original sample, "
                         "not a causal effect.")
        st.write("Gold versus closed: β = +0.463, HC3 95% CI [0.396, 0.531]. Green versus closed: β = +0.178, CI "
                 "[0.087, 0.269]. The unadjusted binary model instead pools all OA statuses (β = −0.330); these "
                 "are different contrasts. Green contains many preprints and all sampled preprints lack FWCI.")
    with tabs[3]:
        info = data.get_collaboration_summary()
        frame = pd.DataFrame(info["collaboration_descriptives"])
        overall = frame[frame.group_by == "all"].iloc[0]
        a, b, c = st.columns(3)
        a.metric("Median authors per work", f"{overall['median_authorships']:g}")
        b.metric("International co-affiliation", f"{overall['international_rate_known_percent']:.1f}%",
                 help=f"Among {int(overall['international_known_denominator']):,} sampled works whose "
                      "affiliation countries are known.")
        c.metric("Works without an observed institution", f"{int(overall['zero_observed_institutions']):,}")
        pairs = (pd.DataFrame(info["country_collaboration_edges"])
                 .sort_values(["weight_works", "country_a", "country_b"], ascending=[False, True, True]))
        st.markdown("**Top 20 sampled country co-affiliation pairs**")
        st.dataframe(pairs.head(20), hide_index=True, column_config={
            "country_a": "Country A", "country_b": "Country B",
            "weight_works": st.column_config.NumberColumn("Weight (works)", format="localized"),
            "supporting_unique_works": st.column_config.NumberColumn("Supporting unique works",
                                                                     format="localized"),
            "complete_coverage_works": st.column_config.NumberColumn("Complete-coverage works",
                                                                     format="localized")})
        with st.expander("All collaboration descriptives (all sampled works)"):
            st.dataframe(frame[frame.group_by == "all"], hide_index=True)
        caption("Sampled co-affiliation network",
                "Country means affiliation geography, not nationality. Missing affiliations must not be "
                "interpreted as no collaboration.")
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
                 f"{reference['original_pool_median_id_overlap']:.1%}. Allowing all historical edge-bearing works "
                 f"gave {reference['all_historical_pool_candidate_ids']:,} IDs and "
                 f"{reference['all_historical_pool_median_id_overlap']:.1%}. These are different pool definitions, "
                 "not retrieval accuracy.")
        published_figure("reports/figures/phase5/pool_saturation_2023.png",
                         "Historical 2020–2022 sampled citing-work subsets versus 2023 reference-ID overlap; no "
                         "extrapolated population claim.")
        st.warning(f"A bounded metadata-subset retrieval diagnostic reached only "
                   f"{reference['bounded_retrieval_end_to_end_recall_at_20']:.2%} mean end-to-end Recall@20. The "
                   "project therefore rejected citation-aware literature recommendation as its main ML task; this "
                   "does not measure semantic relevance for uncited papers.")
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
        published_figure("reports/finalization_p2/figures/rq6_topic_cooccurrence.png",
                         "Top-three OpenAlex topic memberships can overlap in the original sample; overlap is not "
                         "label error.")
        published_figure("reports/finalization_p2/figures/rq6_score_gaps.png",
                         "OpenAlex top-one/top-two score gaps are model outputs, not calibrated probabilities or "
                         "quality scores.")
        st.warning("No independent human semantic review was performed. Missing abstracts vary by topic; no website "
                   "metric establishes the true accuracy of OpenAlex labels.")
        caption("Verified RQ6 aggregate audit, original sample and integrated train", evidence["rq6"]["source"])


def show_brief(brief: dict, names: dict[str, str]) -> None:
    st.subheader(brief["official_name"])
    st.caption(f"OpenAlex {brief['topic_id']} · primary subfield {brief['parent_subfield']} · "
               f"scope: {brief['scope_status']}")
    st.write(brief["official_description"])
    a, b, c = st.columns(3)
    a.metric("Primary-topic sample works", f"{brief['sample_primary_topic_works']:,}")
    b.metric("Any-topic sample works", f"{brief['sample_any_topic_works']:,}")
    c.metric("Median observed citations", f"{brief['sample_citation_median']:g}",
             help="Among primary-topic sampled works.")
    st.caption("Primary- and any-topic counts are different, overlapping membership definitions in the original "
               "12,000-work sample; neither is a population prevalence estimate. Citation counts depend on "
               "publication age and are not a measure of scientific quality.")
    population = pd.DataFrame({"year": [int(y) for y in brief["population_topic_year_counts"]],
                               "count": list(brief["population_topic_year_counts"].values())})
    chart(px.line(population, x="year", y="count", markers=True, labels=YEAR_LABELS),
          "OpenAlex native-topic population aggregates")
    caption("Native OpenAlex topic aggregate",
            f"Snapshot {human_date(brief['population_topic_snapshot_utc'])}; topic overlaps other topics. Not "
            "custom text-derived labels.")
    st.subheader("Original-sample context")
    left, right = st.columns(2)
    with left:
        years = pd.DataFrame({"year": [int(y) for y in brief["sample_year_counts"]],
                              "works": list(brief["sample_year_counts"].values())})
        chart(px.bar(years, x="year", y="works", text_auto=True,
                     labels={"year": "Publication year", "works": "Sampled works"}),
              "Primary-topic sampled works by year", height=300)
    with right:
        oa = pd.DataFrame({"oa_status": list(brief["sample_oa_counts"]),
                           "works": list(brief["sample_oa_counts"].values())})
        chart(px.bar(oa, x="oa_status", y="works", text_auto=True,
                     labels={"oa_status": "OA status", "works": "Sampled works"}),
              "OA status among primary-topic sampled works", years=False, height=300)
    st.caption("Descriptive original-sample counts; no causal OA inference or population prevalence estimate.")
    st.subheader("Related native topics")
    related = pd.DataFrame(brief["related_native_topics"])
    if not related.empty:
        related.insert(0, "topic", related.topic_id.map(
            lambda url: names.get(url.rsplit("/", 1)[-1], "Topic outside the 14-topic catalogue")))
        st.dataframe(related, hide_index=True, column_config={
            "topic": "Topic",
            "topic_id": st.column_config.LinkColumn("OpenAlex topic", display_text=r"https://openalex\.org/(T\d+)"),
            "shared_sample_works": st.column_config.NumberColumn("Shared sampled works", format="localized")})
        st.caption("Shared top-three topic memberships in the original sample, not a recommendation or semantic "
                   "validation.")
    else:
        st.caption("No related-topic relationships are available in this package.")
    st.subheader("Representative works")
    st.caption(f"Recent primary-topic papers from the original sample; not a quality ranking. Selection rule: "
               f"{brief['representative_rule']}.")
    st.markdown("\n".join(
        f"- {md_link(md_escape(paper['title']), paper['work_id'])} · {human_date(paper['publication_date'])} · "
        f"{paper['cited_by_count']:,} observed citations" for paper in brief["representative_papers"]))
    if brief["warnings"]:
        st.caption(" · ".join(brief["warnings"]))


def topics(data) -> None:
    header("Topic Explorer", "Browse native OpenAlex topics directly—no model or draft required.")
    items = data.get_topics()
    names = {item["topic_id"]: item["official_name"] for item in items}
    selected = st.selectbox("Choose a topic", items, format_func=lambda t: f"{t['official_name']} ({t['topic_id']})")
    brief_tab, compare_tab = st.tabs(["Topic brief", "Compare two topics"])
    with brief_tab:
        show_brief(topic_brief(data, selected["topic_id"]), names)
    with compare_tab:
        other = st.selectbox("Second topic", [t for t in items if t != selected],
                             format_func=lambda t: t["official_name"])
        first = topic_brief(data, selected["topic_id"])
        second = topic_brief(data, other["topic_id"])
        comparison = pd.DataFrame([
            {"topic": item["official_name"], "primary_topic_sample_works": item["sample_primary_topic_works"],
             "any_topic_sample_works": item["sample_any_topic_works"],
             "sample_median_citations": item["sample_citation_median"]}
            for item in (first, second)
        ])
        st.dataframe(comparison, hide_index=True, column_config={
            "topic": "Topic",
            "primary_topic_sample_works": st.column_config.NumberColumn("Primary-topic sample works",
                                                                        format="localized"),
            "any_topic_sample_works": st.column_config.NumberColumn("Any-topic sample works", format="localized"),
            "sample_median_citations": st.column_config.NumberColumn("Median observed citations", format="%g")})
        counts = pd.DataFrame({"year": [int(y) for y in first["population_topic_year_counts"]],
                               first["official_name"]: list(first["population_topic_year_counts"].values()),
                               second["official_name"]: list(second["population_topic_year_counts"].values())})
        chart(px.line(counts, x="year", y=[first["official_name"], second["official_name"]], markers=True,
                      labels={"year": "Publication year", "value": "Works"}),
              "OpenAlex native-topic population series")
        st.caption("Compatible native-topic aggregate definition, but snapshot times may differ and topic "
                   "memberships overlap. Sample counts and citation medians are descriptive only; no topic quality "
                   "ranking.")


def classify_page(data, web_path: Path, model_path: Path) -> None:
    header("Classify My Research", "Explore possible topics and similar papers from your research title and abstract.")
    def clear_draft_result() -> None:
        for key in ("suggestion", "suggestion_fingerprint", "confirmed_topic", "manual_topic_choice",
                    "discovery_result", "discovery_fingerprint"):
            st.session_state.pop(key, None)

    if st.session_state.get("active_model_path") not in (None, str(model_path)):
        clear_draft_result()
    st.session_state["active_model_path"] = str(model_path)

    title = st.text_input("Research title", max_chars=500, key="draft_title", on_change=clear_draft_result,
                          placeholder="e.g. Multilingual neural machine translation for low-resource languages")
    abstract = st.text_area("Abstract", height=200, max_chars=20000, key="draft_abstract",
                            on_change=clear_draft_result, placeholder="Paste your abstract here…")
    st.caption(f"{len(title.split())} title words · {len(abstract.split())} abstract words. Topic suggestions need "
               "an abstract of at least 8 words and 50 characters; similar-paper search needs a title of at least "
               "five words.")
    fingerprint = draft_fingerprint(title, abstract)
    if st.session_state.get("active_draft_fingerprint") not in (None, fingerprint):
        clear_draft_result()
    st.session_state["active_draft_fingerprint"] = fingerprint
    if st.button("Suggest topics", type="primary"):
        clear_draft_result()
        try:
            service = model(str(model_path), str(web_path))
            st.session_state["suggestion"] = classify(service, title, abstract)
            st.session_state["suggestion_fingerprint"] = fingerprint
        except (ValueError, FileNotFoundError, KeyError, OSError) as exc:
            st.error(f"Suggestion unavailable: {exc}")
    result = (st.session_state.get("suggestion")
              if st.session_state.get("suggestion_fingerprint") == fingerprint else None)
    if result:
        notice = st.warning if result["status"] == "no_confident_match" else st.info
        notice(suggestion_message(result["status"]))
        with st.container(border=True):
            for prediction in result["predictions"]:
                st.markdown(f"**{prediction['rank']}.** {md_escape(prediction['topic_name'])} "
                            f"({prediction['topic_id']}) · margin {prediction['score']:.3f}")
            st.caption(f"Model status: {result['status']} · version {result['model_version']}")
            st.caption("SVM margins rank model candidates; they are not probabilities. OpenAlex labels are silver "
                       "labels, and outside-catalogue drafts may still receive a false suggestion.")
    choices = {x["topic_id"]: x["official_name"] for x in data.get_topics()}
    def clear_confirmed_topic() -> None:
        st.session_state.pop("confirmed_topic", None)

    pick, confirm = st.columns([4, 1], vertical_alignment="bottom")
    choice = pick.selectbox("Choose a topic yourself (optional, independent of model status)",
                            [None, *choices], format_func=lambda x: "No selection" if x is None else choices[x],
                            key="manual_topic_choice", on_change=clear_confirmed_topic)
    if confirm.button("Confirm my topic choice", disabled=choice is None, width="stretch"):
        st.session_state["confirmed_topic"] = choice
    if st.session_state.get("confirmed_topic"):
        st.success("Your choice is confirmed for this session only; no OpenAlex record is changed.")
        try:
            show_brief(topic_brief(data, st.session_state["confirmed_topic"]), choices)
        except KeyError:
            st.error("The selected Topic Brief is unavailable in this verified data package.")
    st.divider()
    st.subheader("Discover papers with similar text")
    st.write("This searches titles and abstracts in the original sample and, when available, the validated "
             "application sync. It is not a comprehensive literature search, plagiarism check, or novelty detector. "
             "A high score does not verify relevance.")
    status = sync_status()
    if status:
        st.caption(f"Last successful sync {human_time(status['last_success_at_utc'])} · publication dates scanned "
                   f"through {human_date(status['window_end'])} · {status['application_rows']:,} application papers "
                   f"observed · {status['indexed_application_works']:,} application papers in Paper Discovery. "
                   "These dates differ; this is not complete change-data capture.")
        if status["stale"]:
            st.warning(f"Application sync is older than {status['stale_after_hours']:g} hours. Recent publications "
                       "may be unavailable; the last verified index remains usable.")
    else:
        st.info("Recent application papers are not synchronized yet; discovery uses only the original sample.")
    st.caption("Paper discovery works independently of the classifier, including when it finds no confident topic "
               "match. Title-only indexed papers are marked explicitly.")
    with st.container(border=True):
        left, middle, right = st.columns(3)
        top_k = left.selectbox("Results", [5, 10, 20], index=1)
        latest_year = max(2025, int(status["window_end"][:4])) if status else 2025
        years = middle.slider("Publication years", 2020, latest_year, (2020, latest_year))
        work_type = right.selectbox("Work type", [None, "article", "review", "preprint"],
                                    format_func=lambda x: x.capitalize() if x else "All types")
        topic_filter = st.selectbox("Primary OpenAlex topic filter", [None, *choices],
                                    format_func=lambda x: "All topics" if x is None else choices[x])
        include_title_only = st.checkbox("Include title-only papers (scores are less comparable)", value=False)
        active_index = discovery_path()
        search_fingerprint = draft_fingerprint(fingerprint, repr((top_k, years, work_type, topic_filter,
                                                               include_title_only, str(active_index))))
        search = st.button("Find similar papers")
    if search:
        st.session_state.pop("discovery_result", None)
        try:
            with st.spinner("Searching the verified local text index…"):
                index = paper_discovery(str(active_index))
                st.session_state["discovery_result"] = index.search(
                    title, abstract, top_k=top_k, year_min=years[0], year_max=years[1],
                    topic_id=topic_filter, work_type=work_type,
                    include_title_only=include_title_only)
                st.session_state["discovery_fingerprint"] = search_fingerprint
        except (FileNotFoundError, ValueError, OSError, KeyError) as exc:
            st.error(f"Paper discovery unavailable: {exc}")
            st.caption("If the index has not been built, run `openalex-paper-discovery build` from the repository "
                       "root after fetching the original works LFS file.")
    found = (st.session_state.get("discovery_result")
             if st.session_state.get("discovery_fingerprint") == search_fingerprint else None)
    if found:
        st.caption(f"{found['eligible_matches']:,} positive-score matches after filters · search "
                   f"{found['latency_ms']:.1f} ms · {str(found['scope']).replace('_', ' ')} · observed citation "
                   "counts are descriptive, not a quality score")
        if not found["items"]:
            st.info("No sampled papers match this text and filter combination. Try broader wording or remove a "
                    "filter.")
        for rank, paper in enumerate(found["items"], 1):
            topic_name = (choices.get(paper["primary_topic_id"].rsplit("/", 1)[-1], "Other native OpenAlex topic")
                          if paper.get("primary_topic_id") else "Topic unavailable")
            with st.container(border=True):
                st.markdown(f"**{rank}. {md_escape(paper['title'])}**")
                st.caption(f"{paper['publication_year']} · {paper['work_type']} · {topic_name} · textual cosine "
                           f"similarity {paper['similarity']:.3f} · {paper['text_status'].replace('_', ' ')} · "
                           f"{paper['cited_by_count']:,} observed citations")
                st.markdown(record_links(paper["work_id"], paper.get("doi")))
    st.caption("For trend charts and manual catalogue browsing, use Research Landscape and Topic Explorer in the "
               "sidebar.")


def papers(data) -> None:
    header("Paper Explorer", "Search original sampled works. This is not the complete OpenAlex population.")
    def reset_paper_page() -> None:
        st.session_state["paper_page"] = 1

    def shift_page(step: int, last: int) -> None:
        st.session_state["paper_page"] = min(last, max(1, int(st.session_state.get("paper_page", 1)) + step))

    sorts = {"publication_date_desc": "Newest first", "citations_desc": "Most cited first"}
    a, b, c = st.columns(3)
    keyword = a.text_input("Title keyword", on_change=reset_paper_page)
    year = b.selectbox("Year", [None, *range(2020, 2026)],
                       format_func=lambda x: "All years" if x is None else str(x), on_change=reset_paper_page)
    topic_names = {x["topic_id"]: x["official_name"] for x in data.get_topics()}
    topic_id = c.selectbox("Native topic membership", [None, *topic_names],
                           format_func=lambda x: "All topics" if x is None else topic_names[x],
                           on_change=reset_paper_page)
    d, e, f = st.columns(3)
    work_type = d.selectbox("Work type", [None, "article", "review", "preprint"],
                            format_func=lambda x: x.capitalize() if x else "All types", on_change=reset_paper_page)
    oa = e.selectbox("OA status", [None, "closed", "bronze", "diamond", "gold", "green", "hybrid"],
                     format_func=lambda x: x.capitalize() if x else "All statuses", on_change=reset_paper_page)
    sort = f.selectbox("Sort", list(sorts), format_func=sorts.get, on_change=reset_paper_page)
    first = data.search_papers(keyword=keyword, topic_id=topic_id, year=year, work_type=work_type,
                               oa_status=oa, sort=sort, page=1, page_size=20)
    max_page = max(1, (first["total"] + 19) // 20)
    if "paper_page" not in st.session_state:
        st.session_state["paper_page"] = 1
    if st.session_state.get("paper_page", 1) > max_page:
        st.session_state["paper_page"] = max_page
    summary, pager = st.columns([3, 1], vertical_alignment="bottom")
    page = pager.number_input("Page", min_value=1, max_value=max_page, key="paper_page")
    result = data.search_papers(keyword=keyword, topic_id=topic_id, year=year, work_type=work_type,
                                oa_status=oa, sort=sort, page=int(page), page_size=20)
    summary.caption(f"{result['total']:,} matching sampled works · page {result['page']} of {max_page:,} · "
                    "20 per page")
    if not result["items"]:
        st.info("No sampled works match these filters. Try a different keyword or clear a filter.")
    for paper in result["items"]:
        full_title = paper.get("title") or "[Title unavailable]"
        display_title = full_title if len(full_title) <= 150 else f"{full_title[:147]}…"
        with st.expander(f"{md_escape(display_title)} · {paper['publication_year']}"):
            st.markdown(f"**{md_escape(full_title)}**")
            details = [f"Published {human_date(paper.get('publication_date'))}"]
            if paper.get("work_type"):
                details.append(str(paper["work_type"]).capitalize())
            if paper.get("language"):
                details.append(f"language: {paper['language']}")
            if paper.get("cited_by_count") is not None:
                details.append(f"{int(paper['cited_by_count']):,} observed citations")
            if paper.get("oa_status"):
                details.append(f"OA: {paper['oa_status']}")
            st.caption(" · ".join(details))
            st.markdown(record_links(paper["work_id"], paper.get("doi")))
    if max_page > 1:
        back, _, forward = st.columns([1, 2, 1])
        back.button("Previous page", icon=":material/chevron_left:", disabled=int(page) <= 1,
                    on_click=shift_page, args=(-1, max_page), width="stretch")
        forward.button("Next page", icon=":material/chevron_right:", icon_position="right",
                       disabled=int(page) >= max_page, on_click=shift_page, args=(1, max_page), width="stretch")
    caption("Original 12,000-work detailed sample",
            "Title search is literal and case-insensitive; citation sorting is descriptive, not a quality ranking.")


def methodology(data, model_path: Path) -> None:
    header("Methodology & Model Evaluation", "Research design, evidence boundaries, and honest model limitations.")
    evidence = load_published_evidence()
    comparison = evidence["model_comparison"]
    open_set = evidence["open_set"]
    st.subheader("Collection and preprocessing")
    st.write("The approved population is non-retracted OpenAlex article/review/preprint works dated 2020–2025 with "
             "primary subfield 1702 or 1707. Complete OpenAlex aggregates answer publication-count questions. The "
             "separate 12,000-work year-stratified detailed sample supports bibliometric descriptions; its nominal "
             "weights are not certified inverse inclusion probabilities.")
    st.write("Nested work records were normalized into eight Parquet tables, preserving unique Work IDs, "
             "multi-valued topic/affiliation/reference relationships, missing metadata and source checksums. The "
             "targeted 2,515-work expansion contributes only to historical ML training, never to population "
             "prevalence or the original paper index.")
    st.subheader("Temporal split, features and fitted models")
    st.write(f"The fourteen-topic supervised task predicts OpenAlex machine-assigned primary-topic silver labels from "
             f"title and abstract only. Version groups were isolated by the original protocol: 2020–2023 historical "
             f"train, original-sample 2024 development, and a 2025 temporal hold-out. {current_2025_test_notice()} "
             f"TF-IDF was fit inside historical training folds. Candidate models were ComplementNB, Logistic "
             f"Regression and Linear SVM; the selected saved model is TF-IDF plus LinearSVC(C=1).")
    st.subheader("Closed-set model comparison · 2024 development")
    st.dataframe(pd.DataFrame(comparison["methods"]), hide_index=True, column_config={
        "name": "Method",
        "macro_f1": st.column_config.NumberColumn("Macro-F1", format="%.3f"),
        "accuracy": st.column_config.NumberColumn("Accuracy", format="%.3f")})
    st.caption(f"Same {comparison['validation_in_catalogue']} original-sample 2024 in-catalogue works; macro-F1 and "
               f"accuracy measure agreement with OpenAlex silver labels, not independent topic truth. Source SHA-256 "
               f"{comparison['source_sha256']}.")
    published_figure("reports/figures/finalization_p3/model_comparison.png",
                     "Published model comparison on the same 681 in-catalogue 2024 development works.")
    st.subheader("Training expansion ablation and classwise errors")
    original_svm = next(item for item in comparison["methods"] if item["name"] == "Linear SVM · original only")
    expanded_svm = next(item for item in comparison["methods"] if item["name"] == "Linear SVM · expanded")
    st.write(f"The expanded training set has {comparison['training_original_selected']:,} original plus "
             f"{comparison['training_expansion_selected']:,} targeted selected-topic examples. Original-only SVM "
             f"macro-F1 was {original_svm['macro_f1']:.4f} versus {expanded_svm['macro_f1']:.4f} with expansion on "
             f"the same development denominator. A paired 500-resample bootstrap interval for the difference was "
             f"[{comparison['ablation_bootstrap_macro_f1_difference_95'][0]:.4f}, "
             f"{comparison['ablation_bootstrap_macro_f1_difference_95'][1]:.4f}]. It does not address silver-label "
             f"error or future-year generalization.")
    left, right = st.columns(2)
    with left:
        published_figure("reports/figures/finalization_p3/per_class_f1.png",
                         "Per-class F1 against OpenAlex primary-topic labels; class denominators vary.")
    with right:
        published_figure("reports/figures/finalization_p3/confusion.png",
                         "Confusion matrix on the 2024 in-catalogue development set; disagreements may reflect "
                         "overlapping labels.")
    st.subheader("Open-set rejection · 2024 development only")
    a, b, c = st.columns(3)
    a.metric("In-catalogue acceptance", f"{open_set['in_catalogue_acceptance']:.1%}")
    b.metric("Outside false acceptance", f"{open_set['outside_false_acceptance']:.1%}")
    c.metric("AUROC", f"{open_set['auroc']:.3f}")
    st.write(f"Threshold calibration used {open_set['calibration_n']} works; a separate version-group evaluation "
             f"used {open_set['evaluation_n']} works ({open_set['evaluation_in_catalogue']} in-catalogue, "
             f"{open_set['evaluation_outside_catalogue']} outside). The frozen SVM-margin threshold is "
             f"{open_set['threshold']:.6f}; margins are not probabilities. Correct accepted placement across all "
             f"eligible evaluation works was {open_set['end_to_end_correct_placement']:.1%}.")
    published_figure("reports/figures/finalization_p3/open_set_roc.png",
                     "2024 development open-set ROC; the 2025 hold-out result is reported below.", width=560)
    st.warning(f"The 20% outside false-acceptance calibration target was not met on the 2024 evaluation group "
               f"(observed {open_set['outside_false_acceptance']:.2%}). Model selection also used 2024 development "
               f"results; the 2024 open-set check is not fully external. Never place a topic automatically.")
    final = evidence["final_test_2025"]
    st.subheader("2025 temporal hold-out · evaluated once")
    a, b, c, d = st.columns(4)
    a.metric("Macro-F1 (in-catalogue)", f"{final['closed_macro_f1']:.4f}")
    b.metric("In-catalogue acceptance", f"{final['in_catalogue_acceptance']:.1%}")
    c.metric("Outside false acceptance", f"{final['outside_false_acceptance']:.1%}")
    d.metric("AUROC", f"{final['auroc']:.3f}")
    low, high = final["closed_macro_f1_bootstrap_95"]
    far_low, far_high = final["outside_false_acceptance_bootstrap_95"]
    st.write(f"The unchanged frozen model and 2024 threshold were applied once to {final['open_set_total']:,} "
             f"eligible original-sample 2025 works ({final['closed_set_in_catalogue']} in-catalogue, "
             f"{final['open_set_outside_catalogue']:,} outside). Macro-F1 {final['closed_macro_f1']:.4f} (bootstrap "
             f"95% [{low:.4f}, {high:.4f}]) is close to the 2024 development value {expanded_svm['macro_f1']:.4f}. "
             f"Outside false acceptance was {final['outside_false_acceptance']:.2%} ([{far_low:.2%}, "
             f"{far_high:.2%}]), again above the 20% target. Correct accepted placement across all eligible works "
             f"was {final['end_to_end_correct_placement']:.1%}.")
    st.caption(f"Authorized by {final['authorization']} after human review was withdrawn; agreement with OpenAlex "
               f"silver labels only. Source SHA-256 {final['source_sha256']}.")
    st.subheader("Governance and research limits")
    try:
        config = json.loads((model_path / "frozen_config.json").read_text())
        st.caption(f"Verified local model: {config.get('model_version')} · {config.get('model_family')} · "
                   f"{config.get('score_method')}")
    except OSError:
        st.warning("Local model bundle unavailable; research explorer remains usable.")
    st.write(f"No independent human semantic review was performed; metrics measure agreement with OpenAlex silver "
             f"labels. {current_2025_test_notice()} Citation counts are age-dependent, FWCI is missing for every "
             f"sampled preprint, affiliation coverage is incomplete, and OA comparisons are observational rather "
             f"than causal. The app is a local research prototype; private artifacts and redistribution rights "
             f"prevent a public deployment claim.")
    reports = (
        ("Download academic report (PDF)", ROOT / "deliverables/report/FINAL_ACADEMIC_REPORT.pdf", "application/pdf"),
        ("Download Phase 3 ML report (Markdown)", ROOT / "reports/machine_learning/FINALIZATION_P3_FINAL_ML_REPORT.md",
         "text/markdown"),
    )
    for column, (label, path, mime) in zip(st.columns(len(reports)), reports):
        if path.is_file():
            column.download_button(label, path.read_bytes(), file_name=path.name, mime=mime,
                                   icon=":material/download:", width="stretch")
        else:
            column.warning(f"Optional report unavailable locally: {path.name}")


# ---------------------------------------------------------------- shell

def sidebar_status() -> None:
    side = st.sidebar
    side.divider()
    side.markdown("**Data status**")
    model_status = model_activation_status()
    if model_status["warning"]:
        side.warning("Quarterly model verification failed; using the frozen model. Check model-refresh logs.")
    elif model_status["override"]:
        side.caption(":material/model_training: Topic model: explicit local override")
    else:
        side.caption(":material/model_training: Topic model: "
                     + ("verified quarterly refresh" if model_status["active"] else "frozen original"))
    status = sync_status()
    if status:
        ago = since(status.get("hours_since_success"))
        side.caption(f":material/sync: Last sync {human_time(status['last_success_at_utc'])}"
                     + (f" ({ago})" if ago else ""))
        side.caption(f":material/calendar_month: Publications through {human_date(status['window_end'])} · "
                     f"{status['application_rows']:,} app papers · {status['indexed_application_works']:,} indexed")
        side.caption(":material/manage_search: Discovery: historical sample + application data"
                     if status["indexed_application_works"] else
                     ":material/manage_search: Discovery: historical sample only")
        if status["stale"]:
            side.warning("Application sync is stale; displayed index is the last verified version.")
    else:
        side.caption(":material/sync_disabled: Application sync: never completed · historical sample only")
    side.caption(":material/lock: Local verified artifacts · No OpenAlex API request during browsing")


def main() -> None:
    web_path, model_path = artifact_paths()
    try:
        data = research(str(web_path))
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Verified local web-data package unavailable: {exc}")
        st.stop()
    if "nav" not in st.session_state:  # a bookmarked ?page=<slug> opens that page
        wanted = st.query_params.get("page")
        st.session_state["nav"] = next((name for name, (slug, *_) in PAGES.items() if slug == wanted), "Home")
    st.sidebar.title("AI/CV Research")
    st.sidebar.caption("OpenAlex research explorer · 2020–2025")
    page = st.sidebar.radio("Navigate", list(PAGES), key="nav", label_visibility="collapsed")
    slug = PAGES[page][0]
    if slug == "home":
        st.query_params.pop("page", None)
    elif st.query_params.get("page") != slug:
        st.query_params["page"] = slug
    sidebar_status()
    {"Home": home, "Research Landscape": landscape, "Topic Explorer": topics,
     "Classify My Research": lambda d: classify_page(d, web_path, model_path),
     "Paper Explorer": papers,
     "Methodology & Model Evaluation": lambda d: methodology(d, model_path)}[page](data)


if __name__ == "__main__":
    main()
