"""Classify My Research keeps the user's draft and results, and explains rejected input clearly."""

from pathlib import Path

import pytest

from ai_research_trends.web.service import abstract_snippet, artifact_paths, discovery_path, load_research
from ai_research_trends.web.ui import md_escape

APP = Path(__file__).resolve().parents[2] / "dashboard" / "app.py"
CLASSIFY = "views/classify.py"
TITLE = "Interpretable medical image segmentation with neural networks"
ABSTRACT = ("This synthetic draft investigates convolutional neural networks for medical image segmentation and "
            "visual explanation methods across clinical imaging data. It compares explanations of lesion "
            "boundaries with expert annotations and reports how they change with model depth.")
SHORT_ABSTRACT = ("This synthetic draft investigates convolutional neural networks for medical image segmentation "
                  "and visual explanation methods.")
KEPT_WIDGETS = ("draft_title", "draft_abstract", "manual_topic_choice", "discovery_top_k", "discovery_years",
                "discovery_work_type", "discovery_topic", "discovery_include_title_only")


def needs(require_lfs, *, model: bool = False, index: bool = False) -> None:
    web, model_path = artifact_paths()
    if not web.exists() or (model and not model_path.exists()):
        pytest.skip("Private model/web artifacts absent from clean clone")
    if index and not discovery_path().exists():
        pytest.skip("Verified local web/retrieval artifacts absent from clean clone")
    require_lfs(web / "paper_index.parquet", *([model_path / "model.joblib"] if model else []))


def classify_page():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(APP), default_timeout=60).run()
    app.switch_page(CLASSIFY).run()
    assert not app.exception, [error.value for error in app.exception]
    return app


def click(app, label: str) -> None:
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception, [error.value for error in app.exception]


def write_draft(app, title: str, abstract: str = "") -> None:
    app.text_input(key="draft_title").set_value(title).run()
    app.text_area(key="draft_abstract").set_value(abstract).run()


def confirm_first_topic(app) -> str:
    name = app.selectbox(key="manual_topic_choice").options[1]
    app.selectbox(key="manual_topic_choice").set_value(name).run()
    click(app, "Confirm my topic choice")
    return next(item["topic_id"] for item in load_research().get_topics() if item["official_name"] == name)


def shown(elements, text: str) -> bool:
    return any(text in element.value for element in elements)


def test_draft_choices_and_results_survive_another_page(monkeypatch, require_lfs):
    needs(require_lfs, model=True, index=True)
    from streamlit.elements.lib import policies

    # Streamlit logs this once per process when a widget gets both a default and a Session State value.
    monkeypatch.setattr(policies, "_shown_default_value_warning", False, raising=False)
    app = classify_page()
    write_draft(app, TITLE, ABSTRACT)
    app.selectbox(key="discovery_top_k").set_value(5).run()
    app.slider(key="discovery_years").set_value((2021, 2025)).run()
    app.selectbox(key="discovery_work_type").set_value("Article").run()
    app.checkbox(key="discovery_include_title_only").check().run()
    click(app, "Suggest topics")
    topic = confirm_first_topic(app)
    click(app, "Find similar papers")
    kept = {key: app.session_state[key] for key in KEPT_WIDGETS}
    suggestion, discovery = app.session_state["suggestion"], app.session_state["discovery_result"]
    assert discovery["items"] and len(discovery["items"]) <= 5

    app.switch_page("views/home.py").run()
    assert not app.exception, [error.value for error in app.exception]
    app.switch_page(CLASSIFY).run()
    assert not app.exception, [error.value for error in app.exception]

    assert {key: app.session_state[key] for key in KEPT_WIDGETS} == kept
    assert kept["discovery_top_k"] == 5 and kept["discovery_years"] == (2021, 2025)
    assert kept["discovery_work_type"] == "article" and kept["discovery_include_title_only"] is True
    assert app.text_input(key="draft_title").value == TITLE
    assert app.text_area(key="draft_abstract").value == ABSTRACT
    assert app.slider(key="discovery_years").value == (2021, 2025)
    assert app.checkbox(key="discovery_include_title_only").value is True
    assert app.session_state["suggestion"] == suggestion
    assert shown(app.caption, "Model status:")
    assert app.session_state["confirmed_topic"] == topic == app.session_state["manual_topic_choice"]
    assert shown(app.success, "Your choice is confirmed")
    assert app.session_state["discovery_result"] == discovery
    assert shown(app.caption, "positive-score matches")
    assert not getattr(policies, "_shown_default_value_warning", False)

    app.text_input(key="draft_title").set_value("A changed research title about forest monitoring").run()
    for key in ("suggestion", "confirmed_topic", "discovery_result"):
        assert key not in app.session_state
    assert app.session_state["manual_topic_choice"] is None


def test_suggest_keeps_discovery_and_confirmed_topic(require_lfs):
    needs(require_lfs, model=True, index=True)
    app = classify_page()
    write_draft(app, TITLE, ABSTRACT)
    click(app, "Find similar papers")
    discovery = app.session_state["discovery_result"]
    topic = confirm_first_topic(app)
    click(app, "Suggest topics")
    assert len(app.session_state["suggestion"]["predictions"]) == 3
    assert app.session_state["discovery_result"] == discovery
    assert shown(app.caption, "positive-score matches")
    assert app.session_state["confirmed_topic"] == topic == app.session_state["manual_topic_choice"]
    assert shown(app.success, "Your choice is confirmed")
    assert not shown(app.warning, "text-quality floor")  # this abstract has more than 30 words


def test_discovery_results_are_saved_to_the_reading_list(require_lfs):
    needs(require_lfs, index=True)
    app = classify_page()
    write_draft(app, TITLE, ABSTRACT)
    click(app, "Find similar papers")
    first, second = app.session_state["discovery_result"]["items"][:2]
    # Each result with an indexed abstract shows its first lines, read from the verified source files.
    shown_abstracts = [paper for paper in app.session_state["discovery_result"]["items"] if paper.get("abstract")]
    assert shown_abstracts and all(paper["text_status"] == "title_and_abstract" for paper in shown_abstracts)
    assert all(paper["abstract"].casefold() != paper["title"].casefold() for paper in shown_abstracts)
    snippet, cut = abstract_snippet(shown_abstracts[0]["abstract"])
    assert any(element.value == md_escape(snippet) for element in app.markdown)
    assert any(expander.label == "Read the full abstract" for expander in app.expander) or not cut
    saves = [button for button in app.button if button.label == "Save"]
    assert len(saves) == len(app.session_state["discovery_result"]["items"])
    saves[0].click().run()
    assert list(app.session_state["reading_list"]) == [first["work_id"]]
    # The saved paper's button now removes it; the next Save is the second result.
    assert [button.label for button in app.button if button.label in {"Save", "Remove"}][:2] == ["Remove", "Save"]
    click(app, "Save")
    assert list(app.session_state["reading_list"]) == [first["work_id"], second["work_id"]]
    assert app.session_state["reading_list"][first["work_id"]]["title"] == first["title"]
    assert any(link.label == "Reading list (2)" for link in app.get("page_link"))
    click(app, "Remove")
    assert list(app.session_state["reading_list"]) == [second["work_id"]]
    # The list is the one Paper Explorer and the Reading List page use.
    app.switch_page("views/reading_list.py").run()
    assert not app.exception, [error.value for error in app.exception]
    assert app.session_state["reading_list"][second["work_id"]]["work_id"] == second["work_id"]


def test_short_abstract_warning_is_shown_with_the_suggestion(require_lfs):
    needs(require_lfs, model=True)
    app = classify_page()
    write_draft(app, TITLE, SHORT_ABSTRACT)
    click(app, "Suggest topics")
    assert "Abstract shorter than the training text-quality floor." in app.session_state["suggestion"]["warnings"]
    assert any("text-quality floor" in warning.value and "30 words" in warning.value for warning in app.warning)
    assert shown(app.caption, "Model status:")
    # The model's track record on the 2025 test, both ways of counting (OpenAlex labels as the reference).
    assert shown(app.caption, "64% of the suggestions this model accepted") and shown(app.caption, "topics, 95%")


def test_invalid_search_text_is_not_reported_as_a_missing_index(require_lfs):
    needs(require_lfs, index=True)
    app = classify_page()
    for title in ("Short title", "Tiny bits of AI ok"):  # too few words; five words but under 20 characters
        write_draft(app, title)
        click(app, "Find similar papers")
        errors = [error.value for error in app.error]
        assert len(errors) == 1 and errors[0].startswith("Check your title and abstract"), errors
        assert "5 words and 20 characters" in errors[0]
        assert not shown(app.caption, "openalex-paper-discovery build")
        assert "discovery_result" not in app.session_state
    write_draft(app, TITLE, "A short abstract.")
    click(app, "Find similar papers")
    assert [error.value for error in app.error][0].startswith("Check your title and abstract: Abstract must")
    assert not shown(app.caption, "openalex-paper-discovery build")


def test_missing_index_keeps_the_rebuild_hint(tmp_path, monkeypatch, require_lfs):
    needs(require_lfs)
    monkeypatch.setenv("AI_TRENDS_DISCOVERY_INDEX", str(tmp_path / "absent_index"))
    app = classify_page()
    write_draft(app, TITLE)
    click(app, "Find similar papers")
    assert shown(app.error, "Paper discovery unavailable")
    assert shown(app.caption, "openalex-paper-discovery build")


def test_invalid_draft_is_reported_before_the_model_is_used(require_lfs):
    needs(require_lfs)
    app = classify_page()
    write_draft(app, TITLE, "Too short.")
    click(app, "Suggest topics")
    errors = [error.value for error in app.error]
    assert len(errors) == 1 and errors[0].startswith("Check your title and abstract: Abstract must"), errors
    assert "suggestion" not in app.session_state
