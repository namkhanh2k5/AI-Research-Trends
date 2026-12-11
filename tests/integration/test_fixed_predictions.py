"""Known drafts must keep the same suggestions in every supported environment.

The expected values were produced by models/topic_placement_v2 with the
versions in constraints.txt. A difference means that the installed packages,
not the draft, changed the prediction.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest

from ai_research_trends.ml.final_inference import TopicPlacementService

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "models/topic_placement_v2"
WEB = ROOT / "data/artifacts/web/topic_explorer"

DRAFTS = {
    "in the catalogue": (
        "Deep learning for brain tumour segmentation on MRI",
        "We propose a convolutional network that segments brain tumours in magnetic resonance "
        "images. The model is trained on multi-modal MRI scans and compared with existing "
        "segmentation methods using the Dice score and boundary distance.",
        "confident_suggestion",
        [("T10052", 1.155511909585443), ("T10462", -0.9406374272237796),
         ("T10775", -0.9947413022371283)],
    ),
    "another catalogue topic": (
        "Sentiment in customer feedback",
        "We classify opinions in online product reviews with a small language model and compare "
        "the results with a lexicon of positive and negative words across several shops.",
        "confident_suggestion",
        [("T10664", 0.7543729158197211), ("T10181", -0.6838720990081006),
         ("T10028", -0.93853612648172)],
    ),
    "outside the catalogue": (
        "A quantum archaeological anthropology study",
        "This synthetic draft discusses archaeological pottery, ancient temple inscriptions, and "
        "chemical composition of historical artifacts in distant settlement layers.",
        "no_confident_match",
        [("T10181", -0.5545809500089094), ("T10775", -0.5565369056285294),
         ("T10100", -0.6440202330690357)],
    ),
}


def _pinned(package: str) -> str:
    return re.search(rf"(?m)^{package}==([\w.]+)", (ROOT / "constraints.txt").read_text()).group(1)


@pytest.mark.parametrize("name", DRAFTS)
def test_known_drafts_keep_their_suggestions(name, require_lfs):
    require_lfs(BUNDLE / "model.joblib", WEB / "paper_index.parquet")
    title, abstract, status, expected = DRAFTS[name]
    result = TopicPlacementService(BUNDLE, WEB).place_research_draft(title, abstract)
    assert result["status"] == status
    assert [item["topic_id"] for item in result["predictions"]] == [topic for topic, _ in expected]
    assert [item["score"] for item in result["predictions"]] == pytest.approx(
        [score for _, score in expected], abs=1e-6)


def test_pinned_scikit_learn_is_the_version_that_saved_the_model(require_lfs):
    """scikit-learn warns when a saved model comes from a different version."""
    import sklearn
    from sklearn.exceptions import InconsistentVersionWarning

    require_lfs(BUNDLE / "model.joblib", WEB / "paper_index.parquet")
    if sklearn.__version__ != _pinned("scikit-learn"):
        pytest.skip(f"scikit-learn {sklearn.__version__} installed without constraints.txt")
    with warnings.catch_warnings():
        warnings.simplefilter("error", InconsistentVersionWarning)
        TopicPlacementService(BUNDLE, WEB)
