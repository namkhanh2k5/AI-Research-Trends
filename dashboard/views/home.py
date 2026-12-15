"""Home: the main use of the site, and the field at a glance."""

import pandas as pd
import plotly.express as px
import streamlit as st

from ai_research_trends.web.service import current_2025_test_notice, sync_snapshot
from ai_research_trends.web.ui import (YEAR_LABELS, caption, chart, header, human_date, open_brief_on,
                                       research_data, ytd_period, ytd_snapshot)
from ai_research_trends.web.ytd_counts import change_percent

EXAMPLE_TOPIC = "T10052"  # Medical Image Segmentation Techniques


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
c.metric("Papers in the study sample", f"{overview['detailed_sample_works']:,}", height="stretch",
         help="A year-stratified sample of the population, used for citations, open access and collaboration.")
d.metric("Topics covered", overview["selected_topics"], height="stretch",
         help="OpenAlex topics in AI and computer vision that this site describes and suggests.")
caption("Verified OpenAlex population aggregates and separate 12,000-work detailed sample",
        f"{overview['population_scope']}. {overview['sample_abstract_missing']:,} sampled works have no abstract.")
chart(px.line(trends, x="year", y="work_count", markers=True, labels=YEAR_LABELS),
      "AI/CV papers published per year")
if snapshot := ytd_snapshot():
    current, previous = snapshot["current"], snapshot["previous"]
    change = change_percent(snapshot)
    with st.container(border=True):
        left, right = st.columns([3, 1], vertical_alignment="center")
        left.markdown(f"**{current['year']} so far:** {current['works']:,} papers published "
                      f"{ytd_period(snapshot)}"
                      + ("" if change is None else f", {change:+.1f}% vs the same span of {previous['year']}")
                      + ". :orange-badge[Exploratory]",
                      help=f"Live OpenAlex snapshot {human_date(snapshot['retrieved_at_utc'])}. Not part of the "
                           "2020–2025 study and not comparable with the chart above.")
        right.page_link("views/landscape.py", label="Details in RQ1", icon=":material/arrow_forward:",
                        icon_position="right")
st.caption("Topic labels come from OpenAlex's own machine assignment, and this site's topic suggestions are "
           "measured against those labels, not against human experts.",
           help=f"{current_2025_test_notice()} The corpus covers OpenAlex's AI and computer vision subfields, not all "
                "global AI research.")
