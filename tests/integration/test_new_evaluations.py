"""The published sample-representativeness and search-quality reports match their sources."""

import json
from pathlib import Path

import pandas as pd
import pytest

from ai_research_trends.analysis.sample_representativeness import analyse, load_inputs

ROOT = Path(__file__).resolve().parents[2]
COLLECTION = ROOT / "reports/research/1_data_collection"
WEB = ROOT / "reports/web_app"


def test_representativeness_report_matches_a_fresh_run(require_lfs):
    require_lfs("data/processed/openalex_stratified/stratified_20261019T155909Z/*.parquet")
    fresh = analyse(load_inputs(ROOT))
    published = pd.read_csv(COLLECTION / "sample_representativeness.csv")
    assert len(fresh) == len(published) == 19
    assert fresh.group.tolist() == published.group.tolist()
    for column in ("population_share", "sample_share", "ci_low", "ci_high"):
        assert fresh[column].to_numpy() == pytest.approx(published[column].to_numpy(), abs=1e-6)
    assert fresh.within_interval.tolist() == published.within_interval.tolist()
    text = (COLLECTION / "sample_representativeness.md").read_text()
    assert f"for {int(fresh.within_interval.sum())} of 19 topics" in text
    assert (COLLECTION / "figures/sample_representativeness.png").stat().st_size > 10_000


def test_search_quality_report_agrees_with_its_json():
    result = json.loads((WEB / "search_quality_evaluation.json").read_text())
    text = (WEB / "search_quality_evaluation.md").read_text()
    assert result["queries"] == 500 and result["seed"] == 20251019
    assert f"Hit@1 | {100 * result['known_item']['hit_at_1']:.1f}%" in text
    assert f"Precision@10 | {100 * result['same_topic']['precision_at_10']:.1f}%" in text
    assert result["same_topic"]["precision_at_10"] > 10 * result["same_topic"]["random_baseline"]
    assert "not measured" in text
