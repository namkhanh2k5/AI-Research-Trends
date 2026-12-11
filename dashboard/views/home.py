"""Home: corpus overview and an entry point to every page."""

import pandas as pd
import plotly.express as px
import streamlit as st

from ai_research_trends.web.service import current_2025_test_notice, sync_snapshot
from ai_research_trends.web.ui import (YEAR_LABELS, caption, chart, header, human_date, open_brief_on,
                                       research_data, ytd_period, ytd_snapshot)
from ai_research_trends.web.ytd_counts import change_percent

EXAMPLE_TOPIC = "T10052"  # Medical Image Segmentation Techniques
ENTRY_POINTS = (
    ("views/landscape.py", "Research Landscape", ":material/insights:",
     "Six research questions: publication growth, citations, open access, collaboration, references and "
     "topic-label reliability."),
    ("views/topics.py", "Topic Explorer", ":material/category:",
     "Browse the fourteen native OpenAlex topics, their population trends and sampled papers, or compare two "
     "topics."),
    ("views/classify.py", "Classify My Research", ":material/edit_note:",
     "Paste a title and abstract to get three topic suggestions you confirm yourself, and find papers with "
     "similar text."),
    ("views/papers.py", "Paper Explorer", ":material/search:",
     "Filter the original 12,000 sampled works, or the works synced from OpenAlex since 2026, by keyword, "
     "topic, type and publication date."),
    ("views/reading_list.py", "Reading List", ":material/bookmarks:",
     "The papers you saved in this browser session, with a CSV download of title, year and link."),
    ("views/methodology.py", "Methodology & Model Evaluation", ":material/science:",
     "How the data were collected, how the model was trained and evaluated, and the limits of the evidence."),
)



def getting_started() -> None:
    """The main use of the site: from a thesis idea to a list of papers to read."""
    synced = sync_snapshot().status
    recent = (f"It also has {synced['application_rows']:,} works synced from OpenAlex since 2026." if synced
              else "Works from 2026 onward are added once this copy has been synchronized with OpenAlex.")
    with st.container(border=True):
        st.subheader("Start from a thesis topic")
        st.write("Example: a thesis on segmenting brain tumours in MRI scans.")
        steps = (
            ("1. Read about the topic", "Topic Explorer describes fourteen AI and computer vision topics: what each "
             "one covers, how fast it is growing and which topics it overlaps with."),
            ("2. Find papers on it", "The topic page opens Paper Explorer with that topic selected. It searches a "
             f"sample of 12,000 works from 2020–2025. {recent}"),
            ("3. Save what you want to read", "Narrow the results with a keyword such as MRI, save a few papers, and "
             "download your reading list as CSV."),
        )
        for column, (title, text) in zip(st.columns(3), steps):
            column.markdown(f"**{title}**")
            column.caption(text)
        example, own, _ = st.columns([2, 1, 1])
        if example.button("Open the example: Medical Image Segmentation", type="primary", width="stretch",
                          icon=":material/category:"):
            open_brief_on(EXAMPLE_TOPIC)
        if own.button("Choose another topic", width="stretch"):
            st.switch_page("views/topics.py")


data = research_data()
overview = data.get_research_overview()
header("Explore AI & Computer Vision Research",
       "Find your way into an AI or computer vision topic, and see how the field grew from 2020 to 2025.")
getting_started()
st.subheader("The field at a glance")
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
        f"{overview['population_scope']}. {overview['sample_abstract_missing']:,} sampled works have no abstract.")
chart(px.line(trends, x="year", y="work_count", markers=True, labels=YEAR_LABELS),
      "Annual publication counts — complete defined AI/CV corpus")
if snapshot := ytd_snapshot():
    current, previous = snapshot["current"], snapshot["previous"]
    change = change_percent(snapshot)
    with st.container(border=True):
        left, right = st.columns([3, 1], vertical_alignment="center")
        left.markdown(f"**{current['year']} so far:** {current['works']:,} works published "
                      f"{ytd_period(snapshot)}"
                      + ("" if change is None else f", {change:+.1f}% vs the same span of {previous['year']}")
                      + f". :orange-badge[Exploratory] live snapshot {human_date(snapshot['retrieved_at_utc'])}, "
                      "not part of the 2020–2025 study and not comparable with the chart above.")
        right.page_link("views/landscape.py", label="Details in RQ1", icon=":material/arrow_forward:",
                        icon_position="right")
st.subheader("All pages")
for row in range(0, len(ENTRY_POINTS), 2):
    for column, (path, title, icon, blurb) in zip(st.columns(2), ENTRY_POINTS[row:row + 2]):
        with column.container(border=True, height="stretch"):
            st.markdown(f"#### {icon} {title}")
            st.caption(blurb)
            st.page_link(path, label="Open", icon=":material/arrow_forward:", icon_position="right")
st.info(f"OpenAlex labels are machine-assigned silver labels; model scores measure agreement with them, not "
        f"human-judged topic truth. {current_2025_test_notice()} This corpus is not all global AI research.")
