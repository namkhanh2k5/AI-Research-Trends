"""Local, read-only OpenAlex research explorer. Run: streamlit run dashboard/app.py

This entry point sets up the page style, the sidebar navigation and the data
status card. Each page lives in ``dashboard/views/``; shared display helpers are
in ``ai_research_trends.web.ui``.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from ai_research_trends.web.service import artifact_paths, model_activation_status, sync_snapshot
from ai_research_trends.web.ui import STYLE, human_date, human_time, md_escape, research, since

LOGO = Path(__file__).parent / "assets" / "logo.svg"


def pages() -> dict[str, list]:
    return {
        "": [st.Page("views/home.py", title="Home", icon=":material/home:", default=True)],
        "Explore": [
            st.Page("views/landscape.py", title="Research Landscape", icon=":material/insights:"),
            st.Page("views/topics.py", title="Topic Explorer", icon=":material/category:"),
            st.Page("views/papers.py", title="Paper Explorer", icon=":material/search:"),
        ],
        "Your research": [
            st.Page("views/classify.py", title="Classify My Research", icon=":material/edit_note:"),
            st.Page("views/reading_list.py", title="Reading List", icon=":material/bookmarks:"),
        ],
        "About": [
            st.Page("views/methodology.py", title="Methodology & Model Evaluation", icon=":material/science:"),
        ],
    }


def data_status() -> None:
    """Sync freshness and active model, below the navigation."""
    with st.sidebar.container(border=True):
        st.markdown("**Data status**")
        snapshot = sync_snapshot()
        status = snapshot.status
        if status:
            if status["stale"]:
                st.badge("Sync overdue", icon=":material/warning:", color="orange")
            else:
                ago = since(status.get("hours_since_success"))
                st.badge(f"Synced {ago}" if ago else "Synced", icon=":material/check_circle:", color="green")
            scope = ("historical sample + application data" if status["indexed_application_works"]
                     else "historical sample only")
            st.caption(f"Last sync {human_time(status['last_success_at_utc'])}  \n"
                       f"Publications through {human_date(status['window_end'])}  \n"
                       f"{status['application_rows']:,} app papers · {status['indexed_application_works']:,} indexed  \n"
                       f"Discovery: {scope}")
            if status["stale"]:
                st.warning("Application sync is stale; displayed index is the last verified version.")
        elif snapshot.state == "invalid":
            st.badge("Sync data damaged", icon=":material/error:", color="red")
            st.caption(f"{md_escape(snapshot.reason)}  \nSynced works are hidden · historical sample only")
        else:
            st.badge("Not synced", icon=":material/sync_disabled:", color="gray")
            st.caption("Application sync: never completed · historical sample only")
        model_status = model_activation_status()
        if model_status["warning"]:
            st.warning("Quarterly model verification failed; using the frozen model. Check model-refresh logs.")
        else:
            label = ("explicit local override" if model_status["override"]
                     else "verified quarterly refresh" if model_status["active"] else "frozen original")
            st.badge(f"Topic model: {label}", icon=":material/model_training:", color="blue")
        st.caption("Local verified artifacts · No OpenAlex API request during browsing")


def main() -> None:
    page = st.navigation(pages())
    st.set_page_config(page_title=f"{page.title} · AI/CV Research", page_icon="🔭", layout="wide")
    st.logo(str(LOGO), icon_image=":material/insights:", size="large")
    st.markdown(STYLE, unsafe_allow_html=True)
    try:
        research(str(artifact_paths()[0]))
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Verified local web-data package unavailable: {exc}")
        st.stop()
    data_status()
    page.run()


if __name__ == "__main__":
    main()
