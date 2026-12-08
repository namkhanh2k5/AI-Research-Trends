"""Home: corpus overview and an entry point to every page."""

import pandas as pd
import plotly.express as px
import streamlit as st

from ai_research_trends.web.service import current_2025_test_notice
from ai_research_trends.web.ui import (YEAR_LABELS, caption, chart, header, human_date, research_data,
                                       ytd_period, ytd_snapshot)
from ai_research_trends.web.ytd_counts import change_percent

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
    ("views/methodology.py", "Methodology & Model Evaluation", ":material/science:",
     "How the data were collected, how the model was trained and evaluated, and the limits of the evidence."),
)

data = research_data()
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
st.subheader("What this site can help you do")
st.write("Explore publication trends, citation and OA context, collaboration, fourteen native topics, and original "
         "sampled papers. A trained model can suggest topics for your own title and abstract; it never assigns one "
         "automatically.")
for row in range(0, len(ENTRY_POINTS), 2):
    for column, (path, title, icon, blurb) in zip(st.columns(2), ENTRY_POINTS[row:row + 2]):
        with column.container(border=True, height="stretch"):
            st.markdown(f"#### {icon} {title}")
            st.caption(blurb)
            st.page_link(path, label="Open", icon=":material/arrow_forward:", icon_position="right")
st.info(f"OpenAlex labels are machine-assigned silver labels; model scores measure agreement with them, not "
        f"human-judged topic truth. {current_2025_test_notice()} This corpus is not all global AI research.")
