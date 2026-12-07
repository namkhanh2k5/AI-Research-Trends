"""Classify My Research: user-confirmed topic suggestions and similar-text paper discovery."""

import streamlit as st

from ai_research_trends.web.service import (
    artifact_paths, classify, discovery_path, draft_fingerprint, suggestion_message, sync_status, topic_brief,
)
from ai_research_trends.web.ui import (
    header, human_date, human_time, md_escape, model, paper_discovery, record_links, research_data, show_brief,
)

data = research_data()
web_path, model_path = artifact_paths()
header("Classify My Research", "Explore possible topics and similar papers from your research title and abstract.")


def clear_draft_result() -> None:
    for key in ("suggestion", "suggestion_fingerprint", "confirmed_topic", "manual_topic_choice",
                "discovery_result", "discovery_fingerprint"):
        st.session_state.pop(key, None)


def clear_confirmed_topic() -> None:
    st.session_state.pop("confirmed_topic", None)


if st.session_state.get("active_model_path") not in (None, str(model_path)):
    clear_draft_result()
st.session_state["active_model_path"] = str(model_path)

title = st.text_input("Research title", max_chars=500, key="draft_title", on_change=clear_draft_result,
                      placeholder="e.g. Multilingual neural machine translation for low-resource languages")
abstract = st.text_area("Abstract", height=200, max_chars=20000, key="draft_abstract",
                        on_change=clear_draft_result, placeholder="Paste your abstract here…")
st.caption(f"{len(title.split())} title words · {len(abstract.split())} abstract words. Topic suggestions need an "
           "abstract of at least 8 words and 50 characters; similar-paper search needs a title of at least five "
           "words.")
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
        st.caption("SVM margins rank model candidates; they are not probabilities. OpenAlex labels are silver labels, "
                   "and outside-catalogue drafts may still receive a false suggestion.")
choices = {x["topic_id"]: x["official_name"] for x in data.get_topics()}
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
st.write("This searches titles and abstracts in the original sample and, when available, the validated application "
         "sync. It is not a comprehensive literature search, plagiarism check, or novelty detector. A high score does "
         "not verify relevance.")
status = sync_status()
if status:
    st.caption(f"Last successful sync {human_time(status['last_success_at_utc'])} · publication dates scanned through "
               f"{human_date(status['window_end'])} · {status['application_rows']:,} application papers observed · "
               f"{status['indexed_application_works']:,} application papers in Paper Discovery. These dates differ; "
               "this is not complete change-data capture.")
    if status["stale"]:
        st.warning(f"Application sync is older than {status['stale_after_hours']:g} hours. Recent publications may be "
                   "unavailable; the last verified index remains usable.")
else:
    st.info("Recent application papers are not synchronized yet; discovery uses only the original sample.")
st.caption("Paper discovery works independently of the classifier, including when it finds no confident topic match. "
           "Title-only indexed papers are marked explicitly.")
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
                topic_id=topic_filter, work_type=work_type, include_title_only=include_title_only)
            st.session_state["discovery_fingerprint"] = search_fingerprint
    except (FileNotFoundError, ValueError, OSError, KeyError) as exc:
        st.error(f"Paper discovery unavailable: {exc}")
        st.caption("If the index has not been built, run `openalex-paper-discovery build` from the repository root "
                   "after fetching the original works LFS file.")
found = (st.session_state.get("discovery_result")
         if st.session_state.get("discovery_fingerprint") == search_fingerprint else None)
if found:
    st.caption(f"{found['eligible_matches']:,} positive-score matches after filters · search "
               f"{found['latency_ms']:.1f} ms · {str(found['scope']).replace('_', ' ')} · observed citation counts "
               "are descriptive, not a quality score")
    if not found["items"]:
        st.info("No sampled papers match this text and filter combination. Try broader wording or remove a filter.")
    for rank, paper in enumerate(found["items"], 1):
        topic_name = (choices.get(paper["primary_topic_id"].rsplit("/", 1)[-1], "Other native OpenAlex topic")
                      if paper.get("primary_topic_id") else "Topic unavailable")
        with st.container(border=True):
            st.markdown(f"**{rank}. {md_escape(paper['title'])}**")
            st.caption(f"{paper['publication_year']} · {paper['work_type']} · {topic_name} · textual cosine "
                       f"similarity {paper['similarity']:.3f} · {paper['text_status'].replace('_', ' ')} · "
                       f"{paper['cited_by_count']:,} observed citations")
            st.markdown(record_links(paper["work_id"], paper.get("doi")))
st.caption("For trend charts and manual catalogue browsing, use Research Landscape and Topic Explorer in the sidebar.")
