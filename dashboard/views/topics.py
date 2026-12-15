"""Topic Explorer: native OpenAlex topic briefs and a two-topic comparison."""

import pandas as pd
import plotly.express as px
import streamlit as st

from ai_research_trends.web.service import topic_brief
from ai_research_trends.web.ui import (caption, chart, header, remember, research_data, show_brief, ytd_period,
                                       ytd_snapshot)

data = research_data()
header("Topic Explorer", "What each of the fourteen AI and computer vision topics covers, how fast it is growing and "
       "which topics it overlaps with.")
items = data.get_topics()
names = {item["topic_id"]: item["official_name"] for item in items}
remember("topic_choice", items[0]["topic_id"], list(names))
selected = st.selectbox("Choose a topic", list(names), format_func=names.get, key="topic_choice")
brief_tab, compare_tab = st.tabs(["Topic brief", "Compare two topics"])
with brief_tab:
    show_brief(topic_brief(data, selected), names)
with compare_tab:
    other = st.selectbox("Second topic", [topic for topic in names if topic != selected], format_func=names.get)
    first = topic_brief(data, selected)
    second = topic_brief(data, other)
    comparison = pd.DataFrame([
        {"topic": item["official_name"], "primary_topic_sample_works": item["sample_primary_topic_works"],
         "any_topic_sample_works": item["sample_any_topic_works"],
         "sample_median_citations": item["sample_citation_median"]}
        for item in (first, second)
    ])
    snapshot = ytd_snapshot()
    ytd_columns = {}
    if snapshot:
        year = snapshot["current"]["year"]
        current_label = f"{year} so far ({ytd_period(snapshot)}, exploratory)"
        previous_label = f"Same span of {snapshot['previous']['year']}"
        comparison[current_label] = [snapshot["current"]["topic_works"][t["topic_id"]] for t in (first, second)]
        comparison[previous_label] = [snapshot["previous"]["topic_works"][t["topic_id"]] for t in (first, second)]
        ytd_columns = {label: st.column_config.NumberColumn(label, format="localized")
                       for label in (current_label, previous_label)}
    st.dataframe(comparison, hide_index=True, column_config={
        **ytd_columns,
        "topic": "Topic",
        "primary_topic_sample_works": st.column_config.NumberColumn("Sampled papers (main topic)",
                                                                    format="localized"),
        "any_topic_sample_works": st.column_config.NumberColumn("Sampled papers (any topic)", format="localized"),
        "sample_median_citations": st.column_config.NumberColumn("Median citations", format="%g")})
    counts = pd.DataFrame({"year": [int(y) for y in first["population_topic_year_counts"]],
                           first["official_name"]: list(first["population_topic_year_counts"].values()),
                           second["official_name"]: list(second["population_topic_year_counts"].values())})
    chart(px.line(counts, x="year", y=[first["official_name"], second["official_name"]], markers=True,
                  labels={"year": "Publication year", "value": "Papers"}),
          "All AI/CV papers with each topic, per year")
    caption("OpenAlex topic counts and the 12,000-work study sample",
            "the snapshot times of the two series may differ, and topics overlap. Sample counts and citation medians "
            "are descriptive only, not a ranking of topics.")
