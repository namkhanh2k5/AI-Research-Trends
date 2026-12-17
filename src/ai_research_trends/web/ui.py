"""Shared Streamlit building blocks for the dashboard pages in ``dashboard/views/``.

The module lives in the package rather than next to the page scripts so that
the pages import it identically under ``streamlit run`` and Streamlit's
``AppTest``. Nothing here computes research results; it only loads verified
artifacts and formats them for display.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from ai_research_trends.web.evidence import ROOT
from ai_research_trends.web import reading_list as saved
from ai_research_trends.web.reading_list import ReadingList
from ai_research_trends.web.service import (artifact_paths, load_discovery, load_model, load_research,
                                            load_synced_works, sample_topic_names)
from ai_research_trends.web.sync_state import SyncSnapshot
from ai_research_trends.web.ytd_counts import change_percent, load_latest

# Translucent greys keep cards readable in both the light and the dark theme.
STYLE = """<style>
.block-container {max-width: 1180px; padding-top: 2.5rem}
[data-testid="stMetric"] {background: rgba(128,128,128,.07); border: 1px solid rgba(128,128,128,.2);
                          border-radius: .75rem; padding: .75rem 1rem}
.stMarkdown, .stCaption {overflow-wrap: anywhere}
.block-container [data-testid="stMarkdownContainer"] > p {line-height: 1.6}
/* Paper lists (Paper Explorer, similar papers, reading list): a thin rule between papers, not a box */
[class*="st-key-paper_row_"] {border-bottom: 1px solid rgba(128,128,128,.2); padding-bottom: .6rem}
[class*="st-key-paper_row_"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] {gap: .1rem}
[class*="st-key-paper_row_"] a {color: inherit; text-decoration: none}
[class*="st-key-paper_row_"] a:hover {text-decoration: underline}
/* Keyboard focus on a page link: Streamlit shows only a faint grey, which a projector loses */
[data-testid="stSidebarNavLink"]:focus-visible {outline: 2px solid #2563eb; outline-offset: 1px}
@media (max-width: 640px) {
  .block-container h1 {font-size: 2rem}
  [data-testid="stMetricValue"] {font-size: 1.75rem}
}
</style>"""
YEAR_LABELS = {"year": "Publication year", "work_count": "Works", "count": "Works"}


@st.cache_resource(show_spinner="Verifying local research data…")
def research(path: str):
    return load_research(Path(path))


def research_data():
    """The verified web-data package currently configured for the app."""
    return research(str(artifact_paths()[0]))


# One entry each: a quarterly promotion or a new sync changes the path, and the
# long-running app must not keep every superseded model or index in memory.
@st.cache_resource(show_spinner="Verifying local model…", max_entries=1)
def model(model_path: str, web_path: str):
    return load_model(Path(model_path), Path(web_path))


@st.cache_resource(show_spinner="Verifying local paper-discovery index…", max_entries=1)
def paper_discovery(path: str):
    return load_discovery(Path(path))


@st.cache_resource(show_spinner="Loading synced works…", max_entries=1)
def synced_works(path: str, sha256: str):
    """Keyed by the verified checksum, so a new sync replaces the cached copy."""
    return load_synced_works(Path(path))


@st.cache_data(ttl=600, show_spinner=False)
def ytd_snapshot() -> dict | None:
    return load_latest()


# ---------------------------------------------------------------- session state

def remember(key: str, default, options=None) -> None:
    """Keep a widget's value while the user is on another page.

    Streamlit forgets the value of a widget that is not drawn, so leaving a page would reset every input
    bound to it. A plain session key keeps a copy, and the widget gets it back only when its own value is
    missing, so the browser's latest input is never overwritten during normal use.
    """
    copy = f"kept_{key}"
    if key in st.session_state:
        st.session_state[copy] = st.session_state[key]
        return
    value = st.session_state.get(copy, default)
    st.session_state[key] = value if options is None or value in options else default


def forget(*keys: str) -> None:
    for key in keys:
        st.session_state.pop(key, None)
        st.session_state.pop(f"kept_{key}", None)


def reading_list() -> ReadingList:
    """The saved papers, read from their file on every run, so a reload, another tab or a restart sees them."""
    papers = saved.load(saved.storage_path())
    st.session_state["reading_list"] = papers
    return papers


def change_reading_list(change: Callable[[ReadingList], object]) -> None:
    """Apply one change to the list as stored now, then write it back."""
    path = saved.storage_path()
    papers = saved.load(path)
    change(papers)
    saved.store(path, papers)
    st.session_state["reading_list"] = papers


def toggle_saved(paper: dict) -> None:
    def flip(papers: ReadingList) -> None:
        if not saved.save(papers, paper):
            saved.remove(papers, paper["work_id"])
    change_reading_list(flip)


def unsave(work_id: str) -> None:
    change_reading_list(lambda papers: saved.remove(papers, work_id))


def save_button(container, paper: dict, *, key_prefix: str) -> None:
    """Save or Remove, for one paper on any page; the reading list is the same everywhere."""
    kept = saved.is_saved(reading_list(), paper["work_id"])
    container.button("Remove" if kept else "Save", key=f"{key_prefix}_{paper['work_id'].rsplit('/', 1)[-1]}",
                     icon=":material/bookmark_remove:" if kept else ":material/bookmark_add:",
                     help="Remove this paper from your reading list" if kept else "Add this paper to your reading list",
                     on_click=toggle_saved, args=(paper,), width="stretch")


# Inputs of Paper Explorer; its topic filter is the same for both sources.
PAPER_FILTERS = ("paper_keyword", "paper_topic", "paper_year", "paper_month", "paper_type", "paper_oa",
                 "paper_page")


def open_brief_on(topic_id: str) -> None:
    """Go to Topic Explorer with this topic selected."""
    st.session_state["topic_choice"] = topic_id
    st.switch_page("views/topics.py")


def open_papers_on(topic_id: str) -> None:
    """Go to Paper Explorer's 2020–2025 sample with only this topic selected; the visitor can change it there.

    The source is reset too: a visitor who last browsed synced papers would otherwise land on them, where
    only primary topics match and a topic can have no papers yet.
    """
    forget(*PAPER_FILTERS, "paper_source")
    st.session_state["paper_source"] = "sample"
    st.session_state["paper_topic"] = topic_id
    st.switch_page("views/papers.py")


# ---------------------------------------------------------------- text

def md_escape(text: object) -> str:
    """Show external text (paper titles) literally, never as Markdown or LaTeX."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~$])", r"\\\1", str(text))


def md_link(label: str, url: str) -> str:
    return f"[{label}]({url.replace(' ', '%20').replace('(', '%28').replace(')', '%29')})"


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


# ---------------------------------------------------------------- layout

def caption(scope: str, detail: str = "") -> None:
    """A one-line source note; the caveats sit in its tooltip instead of a paragraph of grey text."""
    st.caption(f"Source: {scope}", help=f"{detail[:1].upper()}{detail[1:]}" if detail else None)


def header(title: str, subtitle: str) -> None:
    st.title(title)
    st.write(subtitle)


def sync_unavailable(snapshot: SyncSnapshot) -> None:
    """Explain why there are no synced works: never collected, or collected but damaged."""
    if snapshot.state == "invalid":
        st.error(f"Synced works are not shown because the local sync data failed verification: "
                 f"{md_escape(snapshot.reason)}. The original sample is not affected. Run "
                 "`openalex-sync-if-due` in the repository for repair options.")
    else:
        st.info("No synced works yet: this copy has never been synchronized with OpenAlex. Only the original "
                "2020–2025 sample is available.")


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


def ytd_period(snapshot: dict) -> str:
    """'1 Jan–7 Dec' for the current year-to-date span."""
    end = _parse_time(snapshot["current"]["to"])
    return f"1 Jan–{end.day} {end:%b}"


YTD_CAVEAT = ("Exploratory, not part of the 2020–2025 study: {year} is still being indexed, and OpenAlex dates "
              "year-only works to 1 January. OpenAlex has also re-indexed earlier years since the study snapshot "
              "(live {prev} total {live:,} vs {study} in the study), so compare {year} only with the same span of "
              "{prev} from the same snapshot, never with the study's annual bars.")


def ytd_caveat(snapshot: dict, study_previous: int | None = None) -> str:
    previous = snapshot["previous_full_year"]
    study = f"{study_previous:,}" if study_previous is not None else "a different figure"
    return YTD_CAVEAT.format(year=snapshot["current"]["year"], prev=previous["year"], live=previous["works"],
                             study=study)


def ytd_topic(snapshot: dict | None, topic_id: str) -> None:
    """Two compact metrics for one topic's year-to-date count."""
    if not snapshot:
        return
    current, previous = snapshot["current"], snapshot["previous"]
    change = change_percent(snapshot, topic_id)
    a, b = st.columns(2)
    a.metric(f"{current['year']} so far · {ytd_period(snapshot)}", f"{current['topic_works'][topic_id]:,}",
             delta=None if change is None else f"{change:+.1f}% vs same span of {previous['year']}",
             delta_color="off", help="Exploratory live OpenAlex aggregate; see the caption below.")
    b.metric(f"Same span of {previous['year']}", f"{previous['topic_works'][topic_id]:,}")
    caption(f"Live OpenAlex aggregate snapshot {human_date(snapshot['retrieved_at_utc'])}",
            f"exploratory: {current['year']} is still being indexed, and live counts for earlier years differ "
            "from the study series above, so compare only these two numbers.")


def published_figure(relative_path: str, description: str, width: int = 760) -> None:
    """Display only a tracked, previously published figure; never synthesize results."""
    path = ROOT / relative_path
    if path.is_file():
        st.image(str(path), width=width)
        st.caption(description)
    else:
        st.warning(f"Published figure unavailable locally: {path.name}")


SUBFIELDS = {"1702": "Artificial Intelligence", "1707": "Computer Vision and Pattern Recognition"}


def topic_label(topic_id: str, names: dict[str, str]) -> str:
    """The topic's name: from the fourteen, else from the sample's OpenAlex topics, else its short ID."""
    short = str(topic_id).rsplit("/", 1)[-1]
    return names.get(short) or sample_topic_names().get(short) or f"Other topic ({short})"


def show_brief(brief: dict, names: dict[str, str]) -> None:
    """One topic's brief; shared by Topic Explorer and the confirmed topic in Classify."""
    topic_id = brief["topic_id"]
    subfield = SUBFIELDS.get(str(brief["parent_subfield"]), "AI/CV")
    st.subheader(brief["official_name"])
    st.caption(f"Part of {subfield} · {md_link(f'OpenAlex topic {topic_id}', f'https://openalex.org/{topic_id}')}")
    st.write(brief["official_description"])
    if st.button("Find papers on this topic", type="primary", icon=":material/search:",
                 key=f"find_papers_{topic_id}",
                 help="Opens Paper Explorer's 2020–2025 sample with this topic already selected."):
        open_papers_on(topic_id)
    a, b, c = st.columns(3)
    a.metric("Sampled papers (main topic)", f"{brief['sample_primary_topic_works']:,}",
             help="Papers in the 12,000-work study sample whose primary OpenAlex topic this is. Not an estimate "
                  "of the topic's share of all AI/CV research.")
    b.metric("Sampled papers (any topic)", f"{brief['sample_any_topic_works']:,}",
             help="Papers in the study sample with this topic among their top three OpenAlex topics; this overlaps "
                  "the main-topic count.")
    c.metric("Median citations", f"{brief['sample_citation_median']:g}",
             help="Among the main-topic sampled papers. Citation counts depend on a paper's age and do not "
                  "measure scientific quality.")
    population = pd.DataFrame({"year": [int(y) for y in brief["population_topic_year_counts"]],
                               "count": list(brief["population_topic_year_counts"].values())})
    chart(px.line(population, x="year", y="count", markers=True, labels=YEAR_LABELS),
          "All AI/CV papers with this topic, per year")
    caption(f"OpenAlex topic counts, snapshot {human_date(brief['population_topic_snapshot_utc'])}",
            "every work in the defined AI/CV population that has this topic. Topics overlap, so counts of "
            "different topics cannot be added up.")
    ytd_topic(ytd_snapshot(), topic_id)
    st.subheader("In the study sample")
    left, right = st.columns(2)
    with left:
        years = pd.DataFrame({"year": [int(y) for y in brief["sample_year_counts"]],
                              "works": list(brief["sample_year_counts"].values())})
        chart(px.bar(years, x="year", y="works", text_auto=True,
                     labels={"year": "Publication year", "works": "Sampled papers"}),
              "Sampled papers per year (main topic)", height=300)
    with right:
        oa = pd.DataFrame({"oa_status": [str(status).capitalize() for status in brief["sample_oa_counts"]],
                           "works": list(brief["sample_oa_counts"].values())})
        chart(px.bar(oa, x="oa_status", y="works", text_auto=True,
                     labels={"oa_status": "Open-access status", "works": "Sampled papers"}),
              "Open access among them", years=False, height=300)
    caption("12,000-work study sample",
            "descriptive counts only; no causal open-access inference and no population estimate.")
    st.subheader("Related topics")
    related = pd.DataFrame(brief["related_native_topics"])
    if not related.empty:
        related.insert(0, "topic", related.topic_id.map(lambda url: topic_label(url, names)))
        st.dataframe(related, hide_index=True, column_config={
            "topic": "Topic",
            "topic_id": st.column_config.LinkColumn("OpenAlex", display_text=r"https://openalex\.org/(T\d+)"),
            "shared_sample_works": st.column_config.NumberColumn("Sampled papers in both", format="localized")})
        caption("12,000-work study sample",
                "topics that share papers' top-three OpenAlex topics with this one; not a recommendation or a "
                "semantic validation.")
    else:
        st.caption("No related-topic relationships are available in this package.")
    st.subheader("Recent papers in the sample")
    lines = []
    for paper in brief["representative_papers"]:
        cited = int(paper["cited_by_count"] or 0)
        lines.append(f"- {md_link(md_escape(paper['title']), paper['work_id'])} · "
                     f"{human_date(paper['publication_date'])}"
                     + (f" · {cited:,} citation{'' if cited == 1 else 's'}" if cited else ""))
    st.markdown("\n".join(lines))
    caption("12,000-work study sample",
            f"selection rule: {brief['representative_rule']}. Not a quality ranking."
            + (f" {'. '.join(brief['warnings'])}." if brief["warnings"] else ""))
