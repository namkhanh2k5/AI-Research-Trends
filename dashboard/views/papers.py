"""Paper Explorer: the original 12,000 sampled works, or the works synced from OpenAlex (2026 onward)."""

from datetime import datetime

import streamlit as st

from ai_research_trends.analysis.paper_query import page_count, page_of
from ai_research_trends.web import reading_list as saved
from ai_research_trends.web.service import match_synced, sync_snapshot
from ai_research_trends.web.ui import (PAPER_FILTERS, forget, header, human_date, md_escape, md_link, reading_list,
                                       remember, research_data, save_button, sync_unavailable, synced_works)

SORTS = {"publication_date_desc": "Newest first", "citations_desc": "Most cited first"}
SOURCES = {"sample": "2020–2025 sample", "synced": "New papers · 2026 onward"}
TYPES = [None, "article", "review", "preprint"]
OA_STATUSES = [None, "closed", "bronze", "diamond", "gold", "green", "hybrid"]
YEARS = [None, *range(2020, 2026)]


def reset_paper_page() -> None:
    st.session_state["paper_page"] = 1


def shift_page(step: int, last: int) -> None:
    st.session_state["paper_page"] = min(last, max(1, int(st.session_state.get("paper_page", 1)) + step))


def clear_filters() -> None:
    forget(*PAPER_FILTERS)


def choose(column, label: str, key: str, options: list, format_func, **kwargs):
    """A selectbox that keeps its value across pages and returns to page 1 when it changes."""
    remember(key, options[0], options)
    # A kept value of None ("no filter") is drawn as the placeholder, so it has to read "All years" too.
    return column.selectbox(label, options, format_func=format_func, key=key, on_change=reset_paper_page,
                            placeholder=format_func(options[0]), **kwargs)


def month_label(value: str | None) -> str:
    if value is None:
        return "All months"
    if len(value) == 10:
        return f"Dated 1 January {value[:4]} · mostly year-only"
    label = f"{datetime.strptime(value, '%Y-%m'):%B %Y}"
    return f"{label} · from 2 January" if value.endswith("-01") else label


def filtered_papers(source: str, status: dict | None):
    """Draw the filters and return every match, in display order, from the chosen source."""
    a, b, c = st.columns(3)
    remember("paper_keyword", "")
    keyword = a.text_input("Title keyword", key="paper_keyword", on_change=reset_paper_page, placeholder="e.g. MRI")
    topic = choose(c, "Topic", "paper_topic", [None, *topic_names],
                   lambda x: "All topics" if x is None else topic_names[x],
                   help="Original sample: works with this topic among their topics. Synced works: works whose "
                        "primary topic it is.")
    d, e, f = st.columns(3)
    work_type = choose(d, "Work type", "paper_type", TYPES, lambda x: x.capitalize() if x else "All types")
    sort = choose(f, "Sort", "paper_sort", list(SORTS), SORTS.get)
    if source == "sample":
        year = choose(b, "Year", "paper_year", YEARS, lambda x: "All years" if x is None else str(x))
        oa = choose(e, "OA status", "paper_oa", OA_STATUSES, lambda x: x.capitalize() if x else "All statuses")
        return data.match_papers(keyword=keyword, topic_id=topic, year=year, work_type=work_type, oa_status=oa,
                                 sort=sort)
    frame = synced_works(status["application_works"], status["application_sha256"])
    # Newest month first; "dated 1 January" (YYYY-01-01) follows its January.
    months = sorted(frame.month.dropna().unique(), key=lambda x: (x[:7], len(x) == 7), reverse=True)
    month = choose(b, "Publication month", "paper_month", [None, *months], month_label)
    return match_synced(frame, keyword=keyword, topic_id=topic, work_type=work_type, month=month, sort=sort)


def paper_details(paper: dict) -> str:
    """One line to scan: date, type, primary topic (one of the fourteen), citations (if any) and open access."""
    details = [human_date(paper.get("publication_date"))]
    if paper.get("work_type"):
        details.append(str(paper["work_type"]).capitalize())
    if topic := topic_names.get(str(paper.get("primary_topic_id") or "").rsplit("/", 1)[-1]):
        details.append(topic)
    if cited := int(paper.get("cited_by_count") or 0):
        details.append(f"{cited:,} citation{'' if cited == 1 else 's'}")
    if paper.get("oa_status") not in (None, "closed"):
        details.append("Open access")
    return " · ".join(details)


def show_paper(paper: dict) -> None:
    """The title links to the DOI (or the OpenAlex page); rows are separated by a thin line, not boxed."""
    title = paper.get("title") or "[Title unavailable]"
    with st.container(key=f"paper_row_{paper['work_id'].rsplit('/', 1)[-1]}"):
        text, action = st.columns([6, 1], vertical_alignment="center")
        text.markdown(f"**{md_link(md_escape(title), saved.paper_link(paper))}**")
        text.caption(paper_details(paper))
        save_button(action, paper, key_prefix="save")


data = research_data()
topic_names = {x["topic_id"]: x["official_name"] for x in data.get_topics()}
header("Paper Explorer", "Find papers by keyword, topic and date, and save the ones you want to read.")
remember("paper_source", "sample", list(SOURCES))
source = st.segmented_control("Source", list(SOURCES), format_func=SOURCES.get, required=True, key="paper_source",
                              on_change=reset_paper_page)
snapshot = sync_snapshot() if source == "synced" else None
if snapshot is not None and snapshot.status is None:
    sync_unavailable(snapshot)
    st.stop()
status = snapshot.status if snapshot else None

matches = filtered_papers(source, status)  # filtered once; the count and the page both come from it
max_page = page_count(len(matches))
remember("paper_page", 1)
st.session_state["paper_page"] = min(max_page, max(1, int(st.session_state["paper_page"])))
page = int(st.session_state["paper_page"])  # the page box itself is drawn below the list
result = page_of(matches, scope=source, page=page)
noun = "sampled works" if source == "sample" else "synced works"
summary, reading, clear = st.columns([4, 1.2, 1.2], vertical_alignment="center")
summary.caption(f"{result['total']:,} matching {noun} · page {page} of {max_page:,}")
reading.page_link("views/reading_list.py", label=f"Reading list ({len(reading_list())})", icon=":material/bookmarks:")
clear.button("Clear filters", icon=":material/filter_alt_off:", on_click=clear_filters, width="stretch")
if not result["items"]:
    st.info(f"No {noun} match these filters. Try a different keyword or clear a filter.")
for paper in result["items"]:
    show_paper(paper)
if max_page > 1:
    back, number, forward = st.columns(3, vertical_alignment="bottom")
    back.button("Previous page", icon=":material/chevron_left:", disabled=page <= 1,
                on_click=shift_page, args=(-1, max_page), width="stretch")
    number.number_input("Page", min_value=1, max_value=max_page, key="paper_page")
    forward.button("Next page", icon=":material/chevron_right:", icon_position="right",
                   disabled=page >= max_page, on_click=shift_page, args=(1, max_page), width="stretch")
with st.expander("About these papers", icon=":material/info:"):
    if source == "sample":
        st.markdown("The study's detailed sample: 12,000 works from 2020–2025, not every AI or computer vision "
                    "paper. The title search matches your words literally, ignoring case. The topic filter keeps "
                    "works that have the topic among their OpenAlex topics; each row shows the primary topic, "
                    "which OpenAlex assigns by machine. Citation counts depend on a paper's age and are not a "
                    "quality ranking.")
    else:
        st.markdown(f"{status['application_rows']:,} works collected from OpenAlex with the study's population "
                    f"filter, published through {human_date(status['window_end'])}. They are not a sample: works "
                    "appear as they are synced. Their citation counts are very young, and the primary topic is "
                    "OpenAlex's machine-assigned label. OpenAlex dates works that give only a year as 1 January, "
                    "so that day is listed separately from January.")
