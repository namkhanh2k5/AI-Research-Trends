"""Offline retrieval tests; no human relevance labels are inferred."""

import json
from pathlib import Path

import pandas as pd
import pytest

from ai_research_trends.preprocessing.validate_tables import file_sha256
from ai_research_trends.web.paper_discovery import (PaperDiscovery, _vocabulary_rows, build_index, prepare_papers,
                                                    verify_index)
from ai_research_trends.web import service
from ai_research_trends.web.service import abstract_snippet, discovery_abstracts, read_abstracts, suggestion_message


def _works() -> pd.DataFrame:
    text = [
        ("W1", "Neural machine translation with attention models", "We study neural machine translation with attention and multilingual language modelling for scientific communication.", "T10028", 2020, "article", "10.1/a"),
        ("W2", "Neural language translation with attention models", "We investigate neural language translation systems with attention and multilingual data for scientific communication.", "T10028", 2021, "article", "10.1/b"),
        ("W3", "Satellite image segmentation for forest monitoring", "We study satellite image segmentation for remote sensing and forest monitoring with convolutional vision networks.", "T10100", 2022, "review", "10.1/c"),
        ("W4", "Robotic reinforcement learning in simulated environments", None, "T10100", 2023, "preprint", None),
        ("W5", "Neural machine translation with attention models", "We study neural machine translation with attention and multilingual language modelling for scientific communication.", "T10028", 2020, "article", "10.1/e"),
        ("W6", None, None, "T10028", 2020, "article", None),
    ]
    return pd.DataFrame([{
        "work_id": f"https://openalex.org/{wid}", "title": title, "abstract": abstract,
        "publication_date": f"{year}-02-01", "publication_year": year,
        "work_type": kind, "doi": doi,
        "primary_topic_id": f"https://openalex.org/{topic}", "cited_by_count": 0,
    } for wid, title, abstract, topic, year, kind, doi in text])


@pytest.fixture
def tiny_index(tmp_path: Path, monkeypatch) -> Path:
    works = _works()
    source = tmp_path / "source" / "works.parquet"
    source.parent.mkdir()
    works.to_parquet(source, index=False)
    (source.parent / "manifest.json").write_text(json.dumps({
        "status": "complete", "tables": {"works": {"rows": len(works), "sha256": file_sha256(source)}}
    }))
    web = tmp_path / "web"
    web.mkdir()
    (web / "manifest.json").write_text("{}")
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.verify_web_data", lambda path: None)
    index = tmp_path / "index"
    build_index(source, web, index, min_df=1)
    return index


def test_preparation_preserves_missingness_and_deduplicates_exact_text():
    papers, stats = prepare_papers(_works())
    assert stats["source_works"] == 6
    assert stats["excluded_insufficient_title"] == 1
    assert stats["excluded_exact_text_duplicates"] == 1
    assert stats["indexed_works"] == 4
    assert papers.loc[papers.work_id.eq("https://openalex.org/W4"), "text_status"].item() == "title_only"
    assert papers.loc[papers.work_id.eq("https://openalex.org/W4"), "abstract"].item() == ""


def test_preparation_rejects_bad_ids_and_duplicate_ids():
    frame = _works()
    frame.loc[0, "work_id"] = "W1"
    with pytest.raises(ValueError, match="Noncanonical"):
        prepare_papers(frame)
    frame = _works()
    frame.loc[1, "work_id"] = frame.loc[0, "work_id"]
    with pytest.raises(ValueError, match="Duplicate"):
        prepare_papers(frame)


def test_identical_query_first_and_self_exclusion(tiny_index):
    index = PaperDiscovery(tiny_index)
    row = _works().iloc[0]
    result = index.search(row.title, row.abstract, top_k=5)
    assert result["items"][0]["work_id"] == row.work_id
    assert result["items"][0]["similarity"] > 0.99
    removed = index.search(row.title, row.abstract, top_k=5, exclude_work_id=row.work_id)
    assert all(x["work_id"] != row.work_id for x in removed["items"])
    assert removed["items"][0]["work_id"] == "https://openalex.org/W2"


def test_filters_ranking_and_empty_matches(tiny_index):
    index = PaperDiscovery(tiny_index)
    query = "Neural machine translation with attention models"
    first = index.search(query, top_k=2)
    assert first["items"] == index.search(query, top_k=2)["items"]
    assert [x["similarity"] for x in first["items"]] == sorted(
        [x["similarity"] for x in first["items"]], reverse=True)
    filtered = index.search(query, top_k=10, year_min=2021, year_max=2021,
                            topic_id="T10028", work_type="article")
    assert [x["work_id"] for x in filtered["items"]] == ["https://openalex.org/W2"]
    assert index.search(query, year_min=2023, work_type="review")["items"] == []
    assert index.search("Quasar supernova astronomy observation galaxy")["items"] == []


@pytest.mark.parametrize("kwargs", [{"top_k": 0}, {"top_k": 21}, {"top_k": True},
                                    {"year_min": 2025, "year_max": 2020},
                                    {"topic_id": "../bad"}, {"work_type": "book"},
                                    {"exclude_work_id": "bad"}])
def test_bad_search_parameters(tiny_index, kwargs):
    with pytest.raises(ValueError):
        PaperDiscovery(tiny_index).search("Neural machine translation with attention models", **kwargs)


@pytest.mark.parametrize("title,abstract", [("", ""), ("short", ""),
    ("Neural machine translation with attention models", "too short"),
    ("Neural machine translation with attention models\x00", "")])
def test_invalid_query_text(tiny_index, title, abstract):
    with pytest.raises(ValueError):
        PaperDiscovery(tiny_index).search(title, abstract)


def test_manifest_tampering_and_missing_files_fail(tiny_index):
    manifest = json.loads((tiny_index / "manifest.json").read_text())
    (tiny_index / "matrix.npz").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="checksum"):
        verify_index(tiny_index)
    manifest["files"].pop("vectorizer.json")
    (tiny_index / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Missing"):
        verify_index(tiny_index)


def test_missing_manifest_fails(tiny_index):
    (tiny_index / "manifest.json").unlink()
    with pytest.raises(FileNotFoundError):
        PaperDiscovery(tiny_index)


def test_source_hash_mismatch_fails_read_only_verification(tmp_path, tiny_index):
    works = tmp_path / "source" / "works.parquet"
    assert verify_index(tiny_index, works_path=works)["status"] == "complete"
    works.write_bytes(b"changed source")
    with pytest.raises(ValueError, match="Source works changed"):
        verify_index(tiny_index, works_path=works)


def test_build_is_immutable_and_deterministic(tmp_path, tiny_index, monkeypatch):
    source = tmp_path / "source" / "works.parquet"
    web = tmp_path / "web"
    with pytest.raises(FileExistsError):
        build_index(source, web, tiny_index, min_df=1)
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.verify_web_data", lambda path: None)
    second = tmp_path / "second"
    build_index(source, web, second, min_df=1)
    a, b = verify_index(tiny_index), verify_index(second)
    assert a["files"] == b["files"]
    assert a["matrix_shape"] == b["matrix_shape"]


@pytest.mark.parametrize("status", ["confident_suggestion", "needs_user_confirmation", "no_confident_match"])
def test_user_facing_abstention_states(status):
    text = suggestion_message(status).lower()
    assert "automatic" not in text
    assert "probability" not in text
    if status == "no_confident_match":
        assert "fourteen supported topics" in text
    with pytest.raises(ValueError):
        suggestion_message("invalid")


def test_vocabulary_subset_keeps_history_and_samples_synced_works_by_hash(monkeypatch):
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.VOCABULARY_FIT_LIMIT", 4)
    papers = pd.DataFrame({"work_id": [f"https://openalex.org/W{i}" for i in range(8)]})
    synced = {f"https://openalex.org/W{i}" for i in range(2, 8)}
    rows = _vocabulary_rows(papers, synced)
    assert len(rows) == 4 and {0, 1} <= set(rows)  # both historical papers, two synced ones
    assert list(rows) == sorted(rows)
    assert list(_vocabulary_rows(papers.iloc[::-1].reset_index(drop=True), synced)) == sorted(
        7 - i for i in rows)  # chosen by Work ID hash, not by row order
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.VOCABULARY_FIT_LIMIT", 8)
    assert _vocabulary_rows(papers, synced) is None


def test_batched_transform_matches_a_single_fit_transform(tmp_path, tiny_index, monkeypatch):
    """With every paper in the fit set, batching must not change a single byte."""
    source = tmp_path / "source" / "works.parquet"
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.verify_web_data", lambda path: None)
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.VOCABULARY_FIT_LIMIT", 2)
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.TRANSFORM_BATCH", 1)
    batched = tmp_path / "batched"
    build_index(source, tmp_path / "web", batched, min_df=1)
    a, b = verify_index(batched), verify_index(tiny_index)
    assert a["stats"]["vocabulary_fit_works"] == a["stats"]["indexed_works"] == b["stats"]["indexed_works"]
    assert a["files"] == b["files"]


def test_top_k_keeps_score_then_work_id_order_through_ties(tmp_path, monkeypatch):
    abstract = "We study neural translation with attention models across several multilingual benchmark corpora."
    titles = {"W30": "The neural translation attention model study", "W10": "A neural translation attention model study",
              "W20": "One neural translation attention model study",  # stop words only: identical vectors
              "W40": "Neural translation for satellite image segmentation"}
    works = pd.DataFrame([{"work_id": f"https://openalex.org/{wid}", "title": title, "abstract": abstract,
                           "publication_date": "2021-02-01", "publication_year": 2021, "work_type": "article",
                           "doi": None, "primary_topic_id": "https://openalex.org/T10028", "cited_by_count": 0}
                          for wid, title in titles.items()])
    source = tmp_path / "source" / "works.parquet"
    source.parent.mkdir()
    works.to_parquet(source, index=False)
    (source.parent / "manifest.json").write_text(json.dumps(
        {"status": "complete", "tables": {"works": {"rows": len(works), "sha256": file_sha256(source)}}}))
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "manifest.json").write_text("{}")
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.verify_web_data", lambda path: None)
    build_index(source, tmp_path / "web", tmp_path / "index", min_df=1)
    discovery = PaperDiscovery(tmp_path / "index")
    ranked = [item["work_id"].rsplit("/", 1)[1] for item in
              discovery.search(titles["W10"], abstract, top_k=4)["items"]]
    assert ranked == ["W10", "W20", "W30", "W40"]
    for k in (1, 2, 3):
        assert [item["work_id"].rsplit("/", 1)[1] for item in
                discovery.search(titles["W10"], abstract, top_k=k)["items"]] == ranked[:k]


def _abstract_file(path: Path, rows: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"work_id": f"https://openalex.org/{key}", "abstract": value} for key, value in sorted(rows.items())]
                 ).to_parquet(path, index=False, row_group_size=2)
    return path


def test_abstracts_are_read_by_work_id_from_the_first_file_that_has_them(tmp_path):
    first = _abstract_file(tmp_path / "a.parquet", {"W1": "  An abstract\nwith   spaces. ", "W2": None,
                                                     "W3": "", "W5": "Five"})
    second = _abstract_file(tmp_path / "b.parquet", {"W2": "Second file", "W4": "Four", "W5": "Not used"})
    ids = [f"https://openalex.org/W{n}" for n in (1, 2, 3, 4, 5, 9)]
    assert read_abstracts(ids, [first, second]) == {
        "https://openalex.org/W1": "An abstract with spaces.", "https://openalex.org/W2": "Second file",
        "https://openalex.org/W4": "Four", "https://openalex.org/W5": "Five"}
    assert read_abstracts(ids, []) == {}


def test_only_files_with_the_checksum_the_index_recorded_are_read(tmp_path, monkeypatch):
    original = _abstract_file(tmp_path / "original.parquet", {"W1": "Original sample abstract"})
    synced = _abstract_file(tmp_path / "synced.parquet", {"W2": "Synced abstract"})
    monkeypatch.setattr("ai_research_trends.web.paper_discovery.DEFAULT_WORKS", original)
    monkeypatch.setattr(service, "sync_status", lambda: {"application_works": str(synced),
                                                          "application_sha256": file_sha256(synced)})
    ids = ["https://openalex.org/W1", "https://openalex.org/W2"]
    both = {"source_works_sha256": file_sha256(original), "application_works_sha256": file_sha256(synced)}
    assert discovery_abstracts(ids, both) == {"https://openalex.org/W1": "Original sample abstract",
                                              "https://openalex.org/W2": "Synced abstract"}
    # An index built from other files gets no text from these.
    assert discovery_abstracts(ids, {**both, "source_works_sha256": "0" * 64}) == {
        "https://openalex.org/W2": "Synced abstract"}
    assert discovery_abstracts(ids, {"source_works_sha256": file_sha256(original)}) == {
        "https://openalex.org/W1": "Original sample abstract"}


def test_abstract_snippet_cuts_at_a_word_boundary():
    assert abstract_snippet("Short abstract.") == ("Short abstract.", False)
    text = "word " * 100
    snippet, cut = abstract_snippet(text.strip(), limit=22)
    assert cut and snippet == "word word word word…"
