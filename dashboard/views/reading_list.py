"""Reading List: the saved papers, kept in a local file, with a CSV download."""

import streamlit as st

from ai_research_trends.web import reading_list as saved
from ai_research_trends.web.ui import header, md_escape, md_link, reading_list, unsave


papers = reading_list()
header("Reading List", "The papers you saved in Paper Explorer or from similar-paper results in Classify My Research.")
if not papers:
    st.info("Nothing saved yet. Choose a topic, open its papers, and press Save next to the ones you want to read.")
    st.page_link("views/topics.py", label="Choose a topic", icon=":material/category:")
    st.page_link("views/papers.py", label="Open Paper Explorer", icon=":material/search:")
    st.stop()

summary, download = st.columns([3, 1], vertical_alignment="center")
summary.markdown(f"**{len(papers)} paper{'' if len(papers) == 1 else 's'} saved**")
download.download_button("Download CSV", data=saved.to_csv(papers), file_name="reading_list.csv", mime="text/csv",
                         type="primary", icon=":material/download:", on_click="ignore", width="stretch",
                         help="Title, year, and the DOI link (or the OpenAlex page for papers without a DOI)")
st.caption("Saved on this computer, so the list stays after a reload or a restart.",
           help=f"Stored in {saved.storage_path().name} in the app's data/application folder; nothing is sent "
                "anywhere. Download the CSV to use the list elsewhere.")
for paper in list(papers.values()):
    with st.container(key=f"paper_row_reading_{paper['work_id'].rsplit('/', 1)[-1]}"):
        text, action = st.columns([6, 1], vertical_alignment="center")
        text.markdown(f"**{md_link(md_escape(paper['title']), saved.paper_link(paper))}**")
        details = [str(paper["publication_year"] or "Year unavailable")]
        if paper.get("work_type"):
            details.append(str(paper["work_type"]).capitalize())
        text.caption(" · ".join(details))
        action.button("Remove", key=f"drop_{paper['work_id'].rsplit('/', 1)[-1]}", icon=":material/bookmark_remove:",
                      on_click=unsave, args=(paper["work_id"],), width="stretch")
st.page_link("views/papers.py", label="Find more papers", icon=":material/search:")
