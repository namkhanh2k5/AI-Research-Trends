"""Classify My Research: user-confirmed topic suggestions and similar-text paper discovery.

The page follows the visitor's own order, one function per step: write a draft
(``draft_form``), ask for suggestions (``suggestion_step``), confirm a topic
(``confirmation_step``) and find papers with similar text (``discovery_step``).
The steps share only the draft: discovery works without a suggestion, and a
suggestion never selects a topic. Editing the draft clears every result.
"""

from typing import NamedTuple

import streamlit as st

from ai_research_trends.web.service import (
    abstract_snippet, artifact_paths, classify, discovery_abstracts, discovery_path, draft_fingerprint,
    suggestion_message, sync_snapshot, topic_brief, validate_draft,
)
from ai_research_trends.web import reading_list as saved
from ai_research_trends.web.evidence import load_published_evidence
from ai_research_trends.web.ui import (
    forget, header, human_date, human_time, md_escape, md_link, model, paper_discovery, reading_list, remember,
    research_data, save_button, show_brief, sync_unavailable,
)

# Caveats the model attaches to every suggestion; any other warning is about this draft and is shown prominently.
STANDING_CAVEATS = (
    "Suggestions are limited to fourteen OpenAlex silver-label topics; no human semantic validation yet.",
    "The highest-ranked topic is not proof of paper quality or correct subject placement.",
)
WARNING_DETAILS = {
    "Abstract shorter than the training text-quality floor.":
        "Abstracts under 30 words are shorter than the texts the model was trained on, so these suggestions are "
        "less reliable. Add more detail if you can.",
}
DISCOVERY_RULES = ("Similar-paper search needs a title of at least 5 words and 20 characters. The abstract is "
                   "optional, but one you include needs at least 8 words and 50 characters.")
FIRST_YEAR = 2020
WORK_TYPES = [None, "article", "review", "preprint"]


class Draft(NamedTuple):
    title: str
    abstract: str
    fingerprint: str  # binds a result to the exact text it was made from


class Filters(NamedTuple):
    top_k: int
    years: tuple[int, int]
    work_type: str | None
    topic: str | None
    include_title_only: bool


# ---------------------------------------------------------------- what invalidates what

def clear_suggestion() -> None:
    forget("suggestion", "suggestion_fingerprint")


def clear_discovery() -> None:
    forget("discovery_result", "discovery_fingerprint")


def clear_confirmed_topic() -> None:
    forget("confirmed_topic")


def clear_draft_result() -> None:
    """A changed draft invalidates everything derived from it."""
    clear_suggestion()
    clear_discovery()
    forget("confirmed_topic", "manual_topic_choice")


def follow_active_model(model_path: str) -> None:
    """A different model only changes the suggestion; the manual choice and discovery do not use it."""
    if st.session_state.get("active_model_path") not in (None, model_path):
        clear_suggestion()
    st.session_state["active_model_path"] = model_path


# ---------------------------------------------------------------- step 1: the draft

def draft_form() -> Draft:
    remember("draft_title", "")
    title = st.text_input("Research title", max_chars=500, key="draft_title", on_change=clear_draft_result,
                          placeholder="e.g. Multilingual neural machine translation for low-resource languages")
    remember("draft_abstract", "")
    abstract = st.text_area("Abstract", height=200, max_chars=20000, key="draft_abstract",
                            on_change=clear_draft_result, placeholder="Paste your abstract here…")
    st.caption(f"{len(title.split())} title words · {len(abstract.split())} abstract words",
               help="Topic suggestions need a title and an abstract of at least 8 words and 50 characters; abstracts "
                    f"under 30 words get a reliability warning. {DISCOVERY_RULES}")
    fingerprint = draft_fingerprint(title, abstract)
    if st.session_state.get("active_draft_fingerprint") not in (None, fingerprint):
        clear_draft_result()
    st.session_state["active_draft_fingerprint"] = fingerprint
    return Draft(title, abstract, fingerprint)


# ---------------------------------------------------------------- step 2: suggested topics

def suggestion_step(draft: Draft, model_path: str, web_path: str) -> None:
    if st.button("Suggest topics", type="primary"):
        clear_suggestion()
        request_suggestion(draft, model_path, web_path)
    if st.session_state.get("suggestion_fingerprint") == draft.fingerprint:
        show_suggestion(st.session_state["suggestion"])


def request_suggestion(draft: Draft, model_path: str, web_path: str) -> None:
    try:
        validate_draft(draft.title, draft.abstract)
    except ValueError as exc:
        st.error(f"Check your title and abstract: {exc}.")
        return
    try:
        st.session_state["suggestion"] = classify(model(model_path, web_path), draft.title, draft.abstract)
        st.session_state["suggestion_fingerprint"] = draft.fingerprint
    except (ValueError, FileNotFoundError, KeyError, OSError) as exc:
        st.error(f"Suggestion unavailable: {exc}")


def show_suggestion(result: dict) -> None:
    notice = st.warning if result["status"] == "no_confident_match" else st.info
    notice(suggestion_message(result["status"]))
    warnings = result.get("warnings") or []
    for warning in warnings:
        if warning not in STANDING_CAVEATS:
            st.warning(" ".join(filter(None, (warning, WARNING_DETAILS.get(warning)))))
    standing = " ".join(warning for warning in warnings if warning in STANDING_CAVEATS)
    with st.container(border=True):
        for prediction in result["predictions"]:
            st.markdown(f"**{prediction['rank']}.** {md_escape(prediction['topic_name'])} · "
                        f"margin {prediction['score']:.3f}")
        st.caption(f"Model status: {result['status']} · version {result['model_version']}",
                   help="The margin ranks the model's candidates; it is not a probability. The model learned "
                        "OpenAlex's machine-assigned topic labels, and a draft outside the fourteen topics can still "
                        f"get a wrong suggestion. {standing}".strip())
        if track_record := tested_accuracy(result["model_version"]):
            st.caption(track_record)


def tested_accuracy(model_version: str) -> str | None:
    """How often this model's accepted suggestions were right on the 2025 test; ``None`` for another model."""
    final = load_published_evidence()["final_test_2025"]
    if model_version != final["model_version"]:
        return None
    return (f"On {final['open_set_total']:,} papers from 2025, {final['accepted_correct_precision_all']:.0%} of the "
            "suggestions this model accepted matched OpenAlex's topic; for papers that belong to one of the fourteen "
            f"topics, {final['accuracy_among_accepted_in']:.0%}.")


# ---------------------------------------------------------------- step 3: the visitor's own choice

def confirmation_step(data, topics: dict[str, str]) -> None:
    pick, confirm = st.columns([4, 1], vertical_alignment="bottom")
    remember("manual_topic_choice", None, [None, *topics])
    choice = pick.selectbox("Or choose a topic yourself",
                            [None, *topics], format_func=lambda x: "No selection" if x is None else topics[x],
                            key="manual_topic_choice", on_change=clear_confirmed_topic, placeholder="No selection")
    if confirm.button("Confirm my topic choice", disabled=choice is None, width="stretch"):
        st.session_state["confirmed_topic"] = choice
    if st.session_state.get("confirmed_topic"):
        st.success("Your choice is confirmed for this session only; no OpenAlex record is changed.")
        try:
            show_brief(topic_brief(data, st.session_state["confirmed_topic"]), topics)
        except KeyError:
            st.error("The selected Topic Brief is unavailable in this verified data package.")


# ---------------------------------------------------------------- step 4: papers with similar text

def discovery_step(draft: Draft, topics: dict[str, str]) -> None:
    st.subheader("Discover papers with similar text")
    snapshot = sync_snapshot()
    show_search_scope(snapshot.status)
    if not snapshot.status:
        sync_unavailable(snapshot)
    with st.container(border=True):
        filters = discovery_filters(topics, snapshot.status)
        index_path = str(discovery_path())
        fingerprint = draft_fingerprint(draft.fingerprint, repr((*filters, index_path)))
        search = st.button("Find similar papers")
    if search:
        clear_discovery()
        run_discovery(draft, filters, index_path, fingerprint)
    if st.session_state.get("discovery_fingerprint") == fingerprint:
        show_discovery(st.session_state["discovery_result"], topics)


def show_search_scope(status: dict | None) -> None:
    """One line on what is searched; how fresh it is and what it cannot do sit in the tooltip."""
    limits = ("It is not a comprehensive literature search, plagiarism check or novelty detector, and a high score "
              "does not verify relevance. It works without a topic suggestion, including when the model finds no "
              "confident match.")
    if not status or not status["indexed_application_works"]:
        st.caption("Searches the titles and abstracts of the 2020–2025 sample.", help=limits)
    else:
        st.caption(f"Searches the titles and abstracts of the 2020–2025 sample and of "
                   f"{status['indexed_application_works']:,} papers synced since 2026, published through "
                   f"{human_date(status['window_end'])}.",
                   help=f"{limits} Last sync {human_time(status['last_success_at_utc'])}; "
                        f"{status['application_rows']:,} synced papers, of which "
                        f"{status['indexed_application_works']:,} have enough text to search. The sync re-reads "
                        "recent publication dates; it does not capture every change OpenAlex makes.")
    if status and status["stale"]:
        st.warning(f"Application sync is overdue: the last sync or the latest covered publication date is more than "
                   f"{status['stale_after_hours']:g} hours old. Recent publications may be unavailable; the last "
                   "verified index remains usable.")


def discovery_filters(topics: dict[str, str], status: dict | None) -> Filters:
    left, middle, right = st.columns(3)
    remember("discovery_top_k", 10, [5, 10, 20])
    top_k = left.selectbox("Results", [5, 10, 20], key="discovery_top_k")
    latest_year = max(2025, int(status["window_end"][:4])) if status else 2025
    remember("discovery_years", (FIRST_YEAR, latest_year))
    low, high = (min(max(int(year), FIRST_YEAR), latest_year) for year in st.session_state["discovery_years"])
    if (low, high) != tuple(st.session_state["discovery_years"]):
        st.session_state["discovery_years"] = (low, high)  # a kept range can outlast a shorter year span
    years = middle.slider("Publication years", FIRST_YEAR, latest_year, key="discovery_years")
    remember("discovery_work_type", None, WORK_TYPES)
    work_type = right.selectbox("Work type", WORK_TYPES, format_func=lambda x: x.capitalize() if x else "All types",
                                key="discovery_work_type", placeholder="All types")
    remember("discovery_topic", None, [None, *topics])
    topic = st.selectbox("Topic", [None, *topics],
                         format_func=lambda x: "All topics" if x is None else topics[x], key="discovery_topic",
                         placeholder="All topics", help="Keeps papers whose primary OpenAlex topic is this one.")
    remember("discovery_include_title_only", False)
    include_title_only = st.checkbox("Include title-only papers (scores are less comparable)",
                                     key="discovery_include_title_only")
    return Filters(top_k, years, work_type, topic, include_title_only)


def run_discovery(draft: Draft, filters: Filters, index_path: str, fingerprint: str) -> None:
    try:
        index = paper_discovery(index_path)
    except (FileNotFoundError, ValueError, OSError, KeyError) as exc:
        st.error(f"Paper discovery unavailable: {exc}")
        st.caption("If the index has not been built, run `openalex-paper-discovery build` from the repository root "
                   "after fetching the original works LFS file.")
        return
    try:
        with st.spinner("Searching the verified local text index…"):
            found = index.search(
                draft.title, draft.abstract, top_k=filters.top_k, year_min=filters.years[0],
                year_max=filters.years[1], topic_id=filters.topic, work_type=filters.work_type,
                include_title_only=filters.include_title_only)
            add_abstracts(found, index.manifest["source"])
        st.session_state["discovery_result"] = found
        st.session_state["discovery_fingerprint"] = fingerprint
    except ValueError as exc:  # the index loaded, so this is about the text the user entered
        st.error(f"Check your title and abstract: {exc}. {DISCOVERY_RULES}")


def add_abstracts(found: dict, source: dict) -> None:
    """Looked up once per search and kept with the result, so later reruns do not read the files again.

    Abstracts only help the visitor choose; when they cannot be read, the results are shown without them.
    """
    try:
        abstracts = discovery_abstracts([paper["work_id"] for paper in found["items"]], source)
    except (OSError, ValueError, KeyError):
        abstracts = {}
    for paper in found["items"]:
        abstract = abstracts.get(paper["work_id"])
        # Some OpenAlex records repeat the title as the abstract; that adds nothing to read.
        if (paper["text_status"] == "title_and_abstract" and abstract
                and abstract.casefold() != " ".join(str(paper["title"]).split()).casefold()):
            paper["abstract"] = abstract


def show_discovery(found: dict, topics: dict[str, str]) -> None:
    summary, reading = st.columns([4, 1.2], vertical_alignment="center")
    summary.caption(f"{found['eligible_matches']:,} positive-score matches after filters · search "
                    f"{found['latency_ms']:.0f} ms",
                    help=f"Searched: {str(found['scope']).replace('_', ' ')}. The similarity compares the words of "
                         "titles and abstracts. Citation counts are descriptive, not a quality score.")
    if not found["items"]:
        st.info("No indexed papers match this text and filter combination. Try broader wording or remove a filter.")
        return
    reading.page_link("views/reading_list.py", label=f"Reading list ({len(reading_list())})",
                      icon=":material/bookmarks:")
    for rank, paper in enumerate(found["items"], 1):
        details = [str(paper["publication_year"]), str(paper["work_type"]).capitalize()]
        if topic := topics.get(str(paper.get("primary_topic_id") or "").rsplit("/", 1)[-1]):
            details.append(topic)
        details.append(f"similarity {paper['similarity']:.3f}")
        if paper["text_status"] == "title_only":
            details.append("title only")
        if cited := int(paper.get("cited_by_count") or 0):
            details.append(f"{cited:,} citation{'' if cited == 1 else 's'}")
        with st.container(key=f"paper_row_discovery_{paper['work_id'].rsplit('/', 1)[-1]}"):
            text, action = st.columns([6, 1], vertical_alignment="center")
            text.markdown(f"**{rank}. {md_link(md_escape(paper['title']), saved.paper_link(paper))}**")
            text.caption(" · ".join(details))
            if paper.get("abstract"):
                snippet, cut = abstract_snippet(paper["abstract"])
                text.markdown(md_escape(snippet))
                if cut:
                    text.expander("Read the full abstract").markdown(md_escape(paper["abstract"]))
            save_button(action, paper, key_prefix="discovery_save")


# ---------------------------------------------------------------- the page

data = research_data()
web_path, model_path = (str(path) for path in artifact_paths())
topic_names = {x["topic_id"]: x["official_name"] for x in data.get_topics()}
header("Classify My Research", "Get topic suggestions for your draft and find papers with similar text.")
follow_active_model(model_path)
current_draft = draft_form()
suggestion_step(current_draft, model_path, web_path)
confirmation_step(data, topic_names)
st.divider()
discovery_step(current_draft, topic_names)
