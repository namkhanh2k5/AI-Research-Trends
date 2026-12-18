"""Search-quality measures computed against a stand-in search function."""

import pandas as pd
import pytest

from ai_research_trends.web.search_evaluation import evaluate, reciprocal_rank, topic_precision, usable


def test_reciprocal_rank_and_topic_precision():
    assert reciprocal_rank(["a", "b", "c"], "a") == 1
    assert reciprocal_rank(["a", "b", "c"], "c") == pytest.approx(1 / 3)
    assert reciprocal_rank(["a", "b"], "z") == 0
    assert topic_precision(["T1", "T2", "T1", None], "T1") == 0.5
    assert topic_precision([], "T1") is None


def test_usable_matches_the_search_minimum():
    abstract = "We study segmentation of brain tumours in magnetic resonance images with networks."
    assert usable("Deep learning for brain tumour segmentation", abstract)
    assert not usable("Short title here", abstract)
    assert not usable("Deep learning for brain tumour segmentation", "Too short.")
    assert not usable("Deep learning for brain tumour segmentation", None)


def test_evaluate_scores_known_item_and_same_topic_against_random():
    topics = {"W1": "T1", "W2": "T1", "W3": "T2", "W4": "T2"}

    def search(title, abstract="", *, top_k=10, exclude_work_id=None):
        own = title.split()[0]
        if not abstract:  # known item: W1 is found first, W3 second
            order = [own, "W2"] if own == "W1" else ["W4", own]
        else:  # similar papers: one result from the same topic, one from the other
            same = next(w for w, t in topics.items() if t == topics[own] and w != own)
            order = [same, "W2" if topics[own] == "T2" else "W3"]
        items = [{"work_id": w, "primary_topic_id": topics[w]} for w in order if w != exclude_work_id]
        return {"items": items[:top_k], "latency_ms": 5.0}

    queries = pd.DataFrame({"work_id": ["W1", "W3"], "title": ["W1 title", "W3 title"],
                            "abstract": ["text", "text"], "primary_topic_id": ["T1", "T2"]})
    result = evaluate(search, queries, pd.Series({"T1": 2, "T2": 2}), searchable=4)
    assert result["known_item"] == {"hit_at_1": 0.5, "hit_at_10": 1.0, "mrr_at_20": 0.75}
    assert result["same_topic"]["precision_at_10"] == 0.5
    assert result["same_topic"]["random_baseline"] == pytest.approx(1 / 3)
    assert result["same_topic"]["lift"] == pytest.approx(1.5)
    assert result["same_topic"]["share_above_baseline"] == 1.0
    assert result["median_latency_ms"] == 5.0
