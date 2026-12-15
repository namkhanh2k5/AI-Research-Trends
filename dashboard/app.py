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
    """Sync freshness and the active model in two short lines; the rest under Details."""
    with st.sidebar.container(border=True):
        st.markdown("**Data status**")
        snapshot = sync_snapshot()
        status = snapshot.status
        details = []
        if status:
            if status["stale"]:
                st.badge("Sync overdue", icon=":material/warning:", color="orange")
            else:
                ago = since(status.get("hours_since_success"))
                st.badge(f"Synced {ago}" if ago else "Synced", icon=":material/check_circle:", color="green")
            st.caption(f"New papers through {human_date(status['window_end'])}")
            if status["stale"]:
                st.warning("Showing the last verified data.")
            scope = ("2020–2025 sample + synced papers" if status["indexed_application_works"]
                     else "2020–2025 sample only")
            details += [f"Last sync {human_time(status['last_success_at_utc'])}",
                        f"{status['application_rows']:,} synced papers · {status['indexed_application_works']:,} "
                        "searchable", f"Similar-paper search: {scope}"]
        elif snapshot.state == "invalid":
            st.badge("Sync data damaged", icon=":material/error:", color="red")
            st.caption("Synced papers are hidden")
            details.append(md_escape(snapshot.reason))
        else:
            st.badge("Not synced", icon=":material/sync_disabled:", color="gray")
            st.caption("2020–2025 sample only")
        model_status = model_activation_status()
        if model_status["warning"]:
            st.warning("The updated topic model failed verification; using the original one.")
        else:
            label = ("local override" if model_status["override"]
                     else "updated" if model_status["active"] else "original")
            st.badge(f"Topic model: {label}", icon=":material/model_training:", color="blue")
        details.append("Everything is read from verified local files; browsing sends no request to OpenAlex.")
        with st.expander("Details"):
            st.caption("  \n".join(details))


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
