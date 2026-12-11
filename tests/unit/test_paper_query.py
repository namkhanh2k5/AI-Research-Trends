"""Both Paper Explorer sources share ordering, totals and paging but keep their own topic rule."""

import pandas as pd
import pytest

from ai_research_trends.analysis.paper_query import matching_papers, page_count, page_of
from ai_research_trends.analysis.web_queries import ResearchData
from ai_research_trends.web import service

TOPIC, OTHER = "https://openalex.org/T10052", "https://openalex.org/T10028"
ROWS = [  # work, title, date, citations, primary topic, all topics
    ("W5", "Brain MRI segmentation", "2024-05-01", 3, TOPIC, f"{TOPIC}|{OTHER}"),
    ("W4", "Translation of MRI reports", "2024-05-01", 9, OTHER, f"{OTHER}|{TOPIC}"),
    ("W3", "Language models", "2023-01-02", 9, OTHER, OTHER),
    ("W2", None, "2023-01-02", 0, None, None),
    ("W1", "MRI (T2) registration", "2022-01-01", 1, TOPIC, TOPIC)]


@pytest.fixture
def sources(tmp_path, monkeypatch):
    frame = pd.DataFrame([{"work_id": f"https://openalex.org/{work}", "title": title, "publication_date": day,
                           "publication_year": int(day[:4]), "cited_by_count": cited, "primary_topic_id": primary,
                           "topic_ids": topics, "work_type": "article", "oa_status": "gold", "doi": None}
                          for work, title, day, cited, primary, topics in ROWS])
    frame.to_parquet(tmp_path / "paper_index.parquet")
    monkeypatch.setattr("ai_research_trends.analysis.web_data.verify", lambda _: None)
    return ResearchData(tmp_path), service.load_synced_works(tmp_path / "paper_index.parquet")


def ids(result):
    return [item["work_id"].rsplit("/", 1)[-1] for item in result["items"]]


def test_topic_means_membership_in_the_sample_and_primary_topic_in_synced_works(sources):
    sample, synced = sources
    assert ids(sample.search_papers(topic_id="T10052")) == ["W4", "W5", "W1"]
    assert ids(service.search_synced(synced, topic_id="T10052")) == ["W5", "W1"]
    assert ids(service.search_synced(synced, topic_id=TOPIC)) == ["W5", "W1"]


@pytest.mark.parametrize("sort,expected", [("publication_date_desc", ["W4", "W5", "W2", "W3", "W1"]),
                                           ("citations_desc", ["W3", "W4", "W5", "W1", "W2"])])
def test_order_totals_and_pages_agree_between_sources(sources, sort, expected):
    sample, synced = sources
    for search in (sample.search_papers, lambda **kw: service.search_synced(synced, **kw)):
        assert ids(search(sort=sort)) == expected
        pages = [search(sort=sort, page=number, page_size=2) for number in (1, 2, 3, 4)]
        assert [ids(page) for page in pages] == [expected[:2], expected[2:4], expected[4:], []]
        assert {page["total"] for page in pages} == {5}
        assert ids(search(keyword="mri", sort=sort)) == [work for work in expected if work in {"W5", "W4", "W1"}]
        assert ids(search(keyword="(t2)")) == ["W1"]  # literal text, not a pattern
        with pytest.raises(ValueError, match="pagination"):
            search(page=0)
        with pytest.raises(ValueError, match="pagination"):
            search(page_size=101)
        with pytest.raises(ValueError, match="sort"):
            search(sort="random")


def test_missing_values_are_none_and_counts_stay_numbers(sources):
    sample, synced = sources
    for result in (sample.search_papers(year=2023), service.search_synced(synced, keyword=None, month="2023-01")):
        paper = next(item for item in result["items"] if item["work_id"].endswith("W2"))
        assert paper["title"] is None and paper["primary_topic_id"] is None
        assert paper["cited_by_count"] == 0 and isinstance(paper["publication_year"], int)


def test_one_filtered_result_serves_the_count_and_the_page(sources):
    matches = matching_papers(sources[1], keyword="mri")
    assert len(matches) == 3 and page_count(len(matches), 2) == 2 and page_count(0) == 1
    assert page_of(matches, scope="x", page=2, page_size=2)["total"] == 3
