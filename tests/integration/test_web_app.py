"""The public explorer must remain read-only and the classifier opt-in."""

from pathlib import Path

import pytest

from ai_research_trends.web.sync_state import SyncSnapshot
from ai_research_trends.web.service import (
    artifact_paths, classify, discovery_path, doi_url, draft_fingerprint, load_research,
    topic_brief, validate_draft,
)


def test_draft_fingerprint_and_doi_links():
    assert draft_fingerprint("  My   title ", "An  abstract") == draft_fingerprint("My title", "An abstract")
    assert draft_fingerprint("My title", "An abstract") != draft_fingerprint("Another title", "An abstract")
    assert draft_fingerprint("My title", "An abstract") != draft_fingerprint("My title", "Another abstract")
    assert doi_url("https://doi.org/10.1000/example") == "https://doi.org/10.1000/example"
    assert doi_url("10.1000/example") == "https://doi.org/10.1000/example"
    assert doi_url(None) is None
    assert doi_url("not-a-doi") is None


def test_manual_topic_browse_does_not_load_model(monkeypatch, require_lfs):
    if not artifact_paths()[0].exists():
        pytest.skip("Verified local web artifacts absent from clean clone")
    require_lfs(artifact_paths()[0] / "paper_index.parquet")
    data = load_research()
    import ai_research_trends.web.service as service

    monkeypatch.setattr(service, "load_model", lambda *a, **kw: pytest.fail("model loaded"))
    brief = topic_brief(data, data.get_topics()[0]["topic_id"])
    assert brief["topic_id"] in {t["topic_id"] for t in data.get_topics()}


@pytest.mark.parametrize("title,abstract", [("", "eight words in a sufficiently long abstract content today"),
                                             ("Title", "short"), ("Title\x00", "This is a long enough abstract for testing the input validation rules clearly")])
def test_invalid_drafts(title, abstract):
    with pytest.raises(ValueError):
        validate_draft(title, abstract)


def test_no_automatic_placement():
    class Safe:
        def place_research_draft(self, *args, **kwargs):
            return {"automatic_placement": False, "requires_user_confirmation": True}

    class Unsafe:
        def place_research_draft(self, *args, **kwargs):
            return {"automatic_placement": True, "requires_user_confirmation": False}

    text = "This abstract contains enough words and characters to satisfy the draft rules today."
    assert classify(Safe(), "A title", text)["requires_user_confirmation"]
    with pytest.raises(ValueError):
        classify(Unsafe(), "A title", text)


# Page files registered by st.navigation in dashboard/app.py, relative to that script.
VIEWS = {"Research Landscape": "views/landscape.py", "Topic Explorer": "views/topics.py",
         "Classify My Research": "views/classify.py", "Paper Explorer": "views/papers.py",
         "Reading List": "views/reading_list.py",
         "Methodology & Model Evaluation": "views/methodology.py", "Home": "views/home.py"}


def test_app_loads_home(require_lfs):
    if not artifact_paths()[0].exists():
        pytest.skip("Verified local web artifacts absent from clean clone")
    require_lfs(artifact_paths()[0] / "paper_index.parquet")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "dashboard" / "app.py"), default_timeout=30).run()
    assert not app.exception
    assert any("Explore AI" in x.value for x in app.title)


def test_every_public_page_renders_without_unwanted_inference(require_lfs):
    if not artifact_paths()[0].exists():
        pytest.skip("Verified local web artifacts absent from clean clone")
    require_lfs(artifact_paths()[0] / "paper_index.parquet")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "dashboard" / "app.py"), default_timeout=40).run()
    for name, view in VIEWS.items():
        app.switch_page(view).run()
        assert not app.exception, (name, [error.value for error in app.exception])
        expected = "Explore AI" if name == "Home" else name
        assert any(expected in heading.value for heading in app.title), (name, [t.value for t in app.title])


def test_actual_local_inference_requires_confirmation(require_lfs):
    web, model = artifact_paths()
    if not web.exists() or not model.exists():
        pytest.skip("Private model/web artifacts absent from clean clone")
    require_lfs(web / "paper_index.parquet", model / "model.joblib")
    from ai_research_trends.web.service import load_model

    result = classify(load_model(), "Interpretable computer vision for medical images",
                      "This study investigates interpretable computer vision for medical image analysis "
                      "using convolutional neural networks, segmentation and visual explanation methods.")
    assert len(result["predictions"]) == 3
    assert result["automatic_placement"] is False
    assert result["requires_user_confirmation"] is True
    assert result["status"] in {"confident_suggestion", "needs_user_confirmation", "no_confident_match"}


def test_app_confirmation_and_stale_draft_state(require_lfs):
    web, model = artifact_paths()
    if not web.exists() or not model.exists():
        pytest.skip("Private model/web artifacts absent from clean clone")
    require_lfs(web / "paper_index.parquet", model / "model.joblib")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "dashboard" / "app.py"),
                            default_timeout=45).run()
    app.switch_page(VIEWS["Classify My Research"]).run()
    app.text_input[0].set_value("Interpretable medical image segmentation").run()
    app.text_area[0].set_value(
        "This synthetic draft investigates convolutional neural networks for medical image segmentation "
        "and visual explanation methods across clinical imaging data.").run()
    app.button[0].click().run()
    assert not app.exception
    assert "suggestion" in app.session_state
    assert len(app.session_state["suggestion"]["predictions"]) == 3
    selected = app.selectbox[0].options[1]
    app.selectbox[0].set_value(selected).run()
    app.button[1].click().run()
    assert not app.exception
    expected_id = next(item["topic_id"] for item in load_research().get_topics()
                       if item["official_name"] == selected)
    assert app.session_state["confirmed_topic"] == expected_id
    app.text_input[0].set_value("A changed research title").run()
    assert "suggestion" not in app.session_state
    assert "confirmed_topic" not in app.session_state


def test_paper_discovery_works_without_topic_suggestion_and_resets_on_edit(require_lfs):
    if not artifact_paths()[0].exists() or not discovery_path().exists():
        pytest.skip("Verified local web/retrieval artifacts absent from clean clone")
    require_lfs(artifact_paths()[0] / "paper_index.parquet")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "dashboard" / "app.py"),
                            default_timeout=45).run()
    app.switch_page(VIEWS["Classify My Research"]).run()
    app.text_input[0].set_value("Neural machine translation with attention models").run()
    app.button[2].click().run()
    assert not app.exception
    assert "suggestion" not in app.session_state
    assert app.session_state["discovery_result"]["items"]
    assert all(item["work_id"].startswith("https://openalex.org/W")
               for item in app.session_state["discovery_result"]["items"])
    app.text_input[0].set_value("Satellite image segmentation and forest monitoring").run()
    assert "discovery_result" not in app.session_state


def test_manual_topic_confirmation_does_not_require_inference(require_lfs):
    if not artifact_paths()[0].exists():
        pytest.skip("Verified web package absent from clean clone")
    require_lfs(artifact_paths()[0] / "paper_index.parquet")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "dashboard" / "app.py"),
                            default_timeout=45).run()
    app.switch_page(VIEWS["Classify My Research"]).run()
    selected = app.selectbox[0].options[1]
    app.selectbox[0].set_value(selected).run()
    app.button[1].click().run()
    assert not app.exception
    assert "suggestion" not in app.session_state
    assert app.session_state["confirmed_topic"] is not None
    app.text_input[0].set_value("A different draft research title").run()
    assert "confirmed_topic" not in app.session_state


def test_paper_explorer_browses_synced_works(tmp_path, monkeypatch, require_lfs):
    if not artifact_paths()[0].exists():
        pytest.skip("Verified local web artifacts absent from clean clone")
    require_lfs(artifact_paths()[0] / "paper_index.parquet")
    import pandas as pd
    from streamlit.testing.v1 import AppTest

    from ai_research_trends.web import service

    works = tmp_path / "application_works.parquet"
    pd.DataFrame([{"work_id": f"https://openalex.org/W{i + 1}", "title": f"Synced segmentation paper {i}",
                   "abstract": None, "publication_date": "2026-01-01" if i == 0 else f"2026-0{1 + i % 3}-15",
                   "publication_year": 2026,
                   "work_type": "article", "doi": None, "primary_topic_id": "https://openalex.org/T10052",
                   "cited_by_count": i, "first_seen_at_utc": "x", "last_seen_at_utc": "x"}
                  for i in range(25)]).to_parquet(works)
    status = {"application_works": str(works), "application_sha256": "fixture", "window_end": "2026-03-31",
              "application_rows": 25, "indexed_application_works": 25, "stale": False,
              "hours_since_success": 1.0, "last_success_at_utc": "2026-04-01T00:00:00+00:00"}
    monkeypatch.setattr(service, "sync_snapshot", lambda: SyncSnapshot("valid", status=status))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "dashboard" / "app.py"), default_timeout=40).run()
    app.switch_page(VIEWS["Paper Explorer"]).run()
    app.segmented_control(key="paper_source").set_value("synced").run()
    assert not app.exception, [error.value for error in app.exception]
    assert any("25 matching synced works" in caption.value for caption in app.caption)
    rows = [text.value for text in app.markdown if "Synced segmentation paper" in text.value]
    assert len(rows) == 20 and "openalex.org/W" in rows[0]  # the title links to the OpenAlex page (no DOI)
    assert any("Medical Image Segmentation" in caption.value for caption in app.caption)
    assert app.selectbox(key="paper_month").options == [
        "All months", "March 2026", "February 2026", "January 2026 · from 2 January",
        "Dated 1 January 2026 · mostly year-only"]
    app.selectbox(key="paper_month").set_value("2026-02").run()
    assert any("8 matching synced works" in caption.value for caption in app.caption)
    monkeypatch.setattr(service, "sync_snapshot", lambda: SyncSnapshot("missing"))
    app.run()
    assert any("never been synchronized" in info.value for info in app.info) and not app.error
    monkeypatch.setattr(service, "sync_snapshot", lambda: SyncSnapshot("invalid", reason="checksum differs"))
    app.run()
    assert any("failed verification: checksum differs" in error.value for error in app.error)
    assert not any("never been synchronized" in info.value for info in app.info)
