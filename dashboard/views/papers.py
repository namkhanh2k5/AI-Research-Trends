"""Paper Explorer: the original 12,000 sampled works, or the works synced from OpenAlex (2026 onward)."""

from datetime import datetime

import streamlit as st

from ai_research_trends.web.service import search_synced, sync_status
from ai_research_trends.web.ui import (caption, header, human_date, md_escape, record_links, research_data,
                                       synced_works)

SORTS = {"publication_date_desc": "Newest first", "citations_desc": "Most cited first"}
SOURCES = {"sample": "Original sample · 2020–2025", "synced": "Synced works · 2026 onward"}
TYPES = [None, "article", "review", "preprint"]

data = research_data()
header("Paper Explorer", "Search the original sampled works or the works synced from OpenAlex since 2026.")


def reset_paper_page() -> None:
    st.session_state["paper_page"] = 1


def shift_page(step: int, last: int) -> None:
    st.session_state["paper_page"] = min(last, max(1, int(st.session_state.get("paper_page", 1)) + step))


source = st.segmented_control("Papers", list(SOURCES), format_func=SOURCES.get, default="sample", required=True,
                              key="paper_source", on_change=reset_paper_page)
status = sync_status() if source == "synced" else None
if source == "synced" and status is None:
    st.info("No verified synced works are available locally yet. Run `openalex-sync-application --execute`, or "
            "switch back to the original sample.")
    st.stop()
topic_names = {x["topic_id"]: x["official_name"] for x in data.get_topics()}
a, b, c = st.columns(3)
keyword = a.text_input("Title keyword", on_change=reset_paper_page)
topic_label = "Native topic membership" if source == "sample" else "Primary topic"
topic_id = c.selectbox(topic_label, [None, *topic_names],
                       format_func=lambda x: "All topics" if x is None else topic_names[x],
                       on_change=reset_paper_page, key=f"paper_topic_{source}")
d, e, f = st.columns(3)
work_type = d.selectbox("Work type", TYPES, format_func=lambda x: x.capitalize() if x else "All types",
                        on_change=reset_paper_page)
sort = f.selectbox("Sort", list(SORTS), format_func=SORTS.get, on_change=reset_paper_page)
if source == "sample":
    year = b.selectbox("Year", [None, *range(2020, 2026)], format_func=lambda x: "All years" if x is None else str(x),
                       on_change=reset_paper_page)
    oa = e.selectbox("OA status", [None, "closed", "bronze", "diamond", "gold", "green", "hybrid"],
                     format_func=lambda x: x.capitalize() if x else "All statuses", on_change=reset_paper_page)

    def search(page: int) -> dict:
        return data.search_papers(keyword=keyword, topic_id=topic_id, year=year, work_type=work_type,
                                  oa_status=oa, sort=sort, page=page, page_size=20)
else:
    frame = synced_works(status["application_works"], status["application_sha256"])
    # Newest month first; "dated 1 January" (YYYY-01-01) follows its January.
    months = sorted(frame.month.dropna().unique(), key=lambda x: (x[:7], len(x) == 7), reverse=True)

    def month_label(value: str | None) -> str:
        if value is None:
            return "All months"
        if len(value) == 10:
            return f"Dated 1 January {value[:4]} · mostly year-only"
        label = f"{datetime.strptime(value, '%Y-%m'):%B %Y}"
        return f"{label} · from 2 January" if value.endswith("-01") else label

    month = b.selectbox("Publication month", [None, *months], on_change=reset_paper_page, key="paper_month",
                        format_func=month_label)

    def search(page: int) -> dict:
        return search_synced(frame, keyword=keyword, topic_id=topic_id, work_type=work_type, month=month,
                             sort=sort, page=page, page_size=20)

first = search(1)
max_page = max(1, (first["total"] + 19) // 20)
if "paper_page" not in st.session_state:
    st.session_state["paper_page"] = 1
if st.session_state.get("paper_page", 1) > max_page:
    st.session_state["paper_page"] = max_page
summary, pager = st.columns([3, 1], vertical_alignment="bottom")
page = pager.number_input("Page", min_value=1, max_value=max_page, key="paper_page")
result = search(int(page))
noun = "sampled works" if source == "sample" else "synced works"
summary.caption(f"{result['total']:,} matching {noun} · page {result['page']} of {max_page:,} · 20 per page")
if not result["items"]:
    st.info(f"No {noun} match these filters. Try a different keyword or clear a filter.")
for paper in result["items"]:
    full_title = paper.get("title") or "[Title unavailable]"
    display_title = full_title if len(full_title) <= 150 else f"{full_title[:147]}…"
    with st.expander(f"{md_escape(display_title)} · {human_date(paper.get('publication_date'))}"):
        st.markdown(f"**{md_escape(full_title)}**")
        details = [f"Published {human_date(paper.get('publication_date'))}"]
        if paper.get("work_type"):
            details.append(str(paper["work_type"]).capitalize())
        if source == "synced" and paper.get("primary_topic_id"):
            short = str(paper["primary_topic_id"]).rsplit("/", 1)[-1]
            details.append(f"primary topic: {topic_names.get(short, f'{short}, outside the 14-topic catalogue')}")
        if paper.get("language"):
            details.append(f"language: {paper['language']}")
        if paper.get("cited_by_count") is not None:
            cited = int(paper["cited_by_count"])
            details.append(f"{cited:,} observed citation{'' if cited == 1 else 's'}")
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
if source == "sample":
    caption("Original 12,000-work detailed sample",
            "Title search is literal and case-insensitive; citation sorting is descriptive, not a quality ranking.")
else:
    caption(f"Verified local sync store, publications through {human_date(status['window_end'])}",
            f"{status['application_rows']:,} works collected from OpenAlex with the study's population filter. "
            "Not a sample: works appear as they are synced, citation counts are very young, and the primary "
            "topic is OpenAlex's machine-assigned label. OpenAlex dates works that give only a year as "
            "1 January, so that day is listed separately from January.")
