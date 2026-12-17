"""From a thesis topic to a reading list: topic brief, filtered papers, saved papers, CSV."""

import csv
import io
import json
from pathlib import Path

import pytest

from ai_research_trends.web import reading_list as saved
from ai_research_trends.web.service import artifact_paths, load_research

APP = Path(__file__).resolve().parents[2] / "dashboard" / "app.py"
SEGMENTATION = "T10052"
TOPICS, PAPERS, READING = "views/topics.py", "views/papers.py", "views/reading_list.py"


@pytest.fixture
def app(require_lfs, monkeypatch, tmp_path):
    if not artifact_paths()[0].exists():
        pytest.skip("Verified local web artifacts absent from clean clone")
    require_lfs(artifact_paths()[0] / "paper_index.parquet")
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("AI_TRENDS_APPLICATION_SYNC_ROOT", str(tmp_path / "never_synced"))
    return AppTest.from_file(str(APP), default_timeout=60).run()


def ok(app):
    assert not app.exception, [error.value for error in app.exception]
    return app


def click(app, label: str, index: int = 0):
    return ok([button for button in app.button if button.label == label][index].click().run())


def matching(app) -> int:
    text = next(caption.value for caption in app.caption if "matching sampled works" in caption.value)
    return int(text.split()[0].replace(",", ""))


def test_topic_brief_opens_its_papers_with_a_filter_the_visitor_can_change(app):
    ok(app.switch_page(PAPERS).run())
    app.text_input(key="paper_keyword").set_value("translation").run()  # left over from an earlier search
    app.selectbox(key="paper_year").set_value(2021).run()
    app.session_state["paper_source"] = "synced"  # left on the synced papers, which match primary topics only
    ok(app.run())
    ok(app.switch_page(TOPICS).run())
    app.selectbox(key="topic_choice").set_value(SEGMENTATION).run()
    assert any("Medical Image Segmentation" in heading.value for heading in app.subheader)
    click(app, "Find papers on this topic")
    assert app.title[0].value == "Paper Explorer"
    assert app.session_state["paper_source"] == "sample"
    assert app.selectbox(key="paper_topic").value == SEGMENTATION
    assert app.text_input(key="paper_keyword").value == "" and app.selectbox(key="paper_year").value is None
    brief = load_research().get_topic_brief(SEGMENTATION)
    assert matching(app) == brief["sample_any_topic_works"]
    # AppTest does not notice a page change made by the app itself; the browser test covers the real one.
    ok(app.switch_page(PAPERS).run())
    assert matching(app) == brief["sample_any_topic_works"]

    app.text_input(key="paper_keyword").set_value("MRI").run()
    narrowed = matching(app)
    assert 3 <= narrowed < brief["sample_any_topic_works"]
    app.selectbox(key="paper_topic").set_value(None).run()
    assert matching(app) > narrowed
    click(app, "Clear filters")
    assert matching(app) == 12000 and app.text_input(key="paper_keyword").value == ""
    # Going back keeps the topic that was being read.
    ok(app.switch_page(TOPICS).run())
    assert app.selectbox(key="topic_choice").value == SEGMENTATION


def test_reading_list_survives_navigation_and_stores_each_work_once(app):
    ok(app.switch_page(PAPERS).run())
    app.selectbox(key="paper_topic").set_value(SEGMENTATION).run()
    app.text_input(key="paper_keyword").set_value("MRI").run()
    for _ in range(3):  # a saved paper's button becomes "Remove", so the first "Save" is always the next paper
        click(app, "Save")
    papers = dict(app.session_state["reading_list"])
    assert len(papers) == 3 and len([button for button in app.button if button.label == "Remove"]) == 3
    assert not saved.save(app.session_state["reading_list"], next(iter(papers.values())))

    ok(app.switch_page("views/home.py").run())
    ok(app.switch_page(READING).run())
    assert dict(app.session_state["reading_list"]) == papers
    assert any("3 papers saved" in text.value for text in app.markdown)
    click(app, "Remove", 1)
    assert list(app.session_state["reading_list"]) == [list(papers)[0], list(papers)[2]]
    # Paper Explorer comes back with the same filters and shows which papers are still saved.
    ok(app.switch_page(PAPERS).run())
    assert app.text_input(key="paper_keyword").value == "MRI"
    assert app.selectbox(key="paper_topic").value == SEGMENTATION
    assert len([button for button in app.button if button.label == "Remove"]) == 2
    click(app, "Remove")
    click(app, "Remove")
    ok(app.switch_page(READING).run())
    assert any("Nothing saved yet" in info.value for info in app.info)


def test_page_and_filters_are_kept_while_visiting_another_page(app):
    ok(app.switch_page(PAPERS).run())
    app.selectbox(key="paper_topic").set_value(SEGMENTATION).run()
    click(app, "Next page")
    assert app.number_input(key="paper_page").value == 2
    ok(app.switch_page(READING).run())
    ok(app.switch_page(PAPERS).run())
    assert app.number_input(key="paper_page").value == 2
    app.selectbox(key="paper_type").set_value("review").run()
    # One page of reviews: the list returns to page 1 and the page box is not drawn.
    assert app.session_state["paper_page"] == 1 and not app.number_input
    assert any("page 1 of 1" in caption.value for caption in app.caption)


def test_csv_has_title_year_and_a_working_link():
    papers: saved.ReadingList = {}
    assert saved.save(papers, {"work_id": "https://openalex.org/W1", "title": "Phân đoạn u não, \"MRI\"",
                               "publication_year": 2024, "doi": "https://doi.org/10.1000/x"})
    assert saved.save(papers, {"work_id": "W2", "title": None, "publication_year": 2026, "doi": "not a doi"})
    assert saved.save(papers, {"work_id": "https://openalex.org/W3", "title": "=HYPERLINK(1)",
                               "publication_year": None, "doi": None})
    for same in ("https://openalex.org/W1", "W1", "w1", "https://api.openalex.org/works/W1"):
        assert saved.is_saved(papers, same) and not saved.save(papers, {"work_id": same, "title": "x"})
    content = saved.to_csv(papers)
    assert content.startswith(b"\xef\xbb\xbf")  # Excel needs the mark to read accents
    assert list(csv.reader(io.StringIO(content.decode("utf-8-sig")))) == [
        ["title", "year", "link"],
        ["Phân đoạn u não, \"MRI\"", "2024", "https://doi.org/10.1000/x"],
        ["[Title unavailable]", "2026", "https://openalex.org/W2"],
        ["'=HYPERLINK(1)", "", "https://openalex.org/W3"]]
    assert saved.remove(papers, "W2") and not saved.remove(papers, "W2")
    with pytest.raises(ValueError, match="Work ID"):
        saved.save(papers, {"work_id": "https://example.org/W1", "title": "x"})


def test_saved_papers_survive_a_reload_and_a_restart(app):
    """A new AppTest is a new browser session, as after a reload, a second tab or a server restart."""
    from streamlit.testing.v1 import AppTest

    ok(app.switch_page(PAPERS).run())
    app.selectbox(key="paper_topic").set_value(SEGMENTATION).run()
    click(app, "Save")
    click(app, "Save")
    papers = dict(app.session_state["reading_list"])
    assert saved.load(saved.storage_path()) == papers

    reloaded = ok(AppTest.from_file(str(APP), default_timeout=60).run())
    ok(reloaded.switch_page(READING).run())
    assert dict(reloaded.session_state["reading_list"]) == papers
    assert any("2 papers saved" in text.value for text in reloaded.markdown)
    click(reloaded, "Remove")
    # The first session sees the removal on its next run instead of writing its old copy back.
    ok(app.switch_page(READING).run())
    assert list(app.session_state["reading_list"]) == list(papers)[1:]


def test_stored_list_keeps_order_skips_bad_entries_and_never_overwrites_an_unreadable_file(tmp_path):
    path = tmp_path / "data" / "reading_list.json"
    assert saved.load(path) == {}
    papers: saved.ReadingList = {}
    for work_id, title in (("W3", "Third saved first"), ("W1", "Phân đoạn u não")):
        saved.save(papers, {"work_id": work_id, "title": title, "publication_year": 2024, "doi": None})
    saved.store(path, papers)
    assert saved.load(path) == papers and list(saved.load(path)) == list(papers)
    assert not path.with_name("reading_list.json.partial").exists()

    stored = json.loads(path.read_text(encoding="utf-8"))
    stored["papers"] += [{"title": "no ID"}, {"work_id": "not a work"}, "text"]
    path.write_text(json.dumps(stored), encoding="utf-8")
    assert saved.load(path) == papers

    path.write_text("{not json", encoding="utf-8")
    assert saved.load(path) == {}
    assert (tmp_path / "data" / "reading_list.unreadable.json").read_text(encoding="utf-8") == "{not json"
    assert not path.exists()
