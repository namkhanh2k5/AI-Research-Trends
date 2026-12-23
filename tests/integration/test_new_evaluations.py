"""The published representativeness, search-quality and RQ2–RQ3 sensitivity reports match their sources."""

import json
from pathlib import Path

import pandas as pd
import pytest

from ai_research_trends.analysis.sample_representativeness import analyse, analyse_by_year, load_inputs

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
    by_year = analyse_by_year(load_inputs(ROOT))
    published_by_year = pd.read_csv(COLLECTION / "sample_representativeness_by_year.csv")
    assert len(by_year) == len(published_by_year) == 19 * 6
    assert by_year.within_interval.tolist() == published_by_year.within_interval.tolist()
    assert f"{int(by_year.within_interval.sum())} of 114 population shares" in text


def test_search_quality_report_agrees_with_its_json():
    result = json.loads((WEB / "search_quality_evaluation.json").read_text())
    text = (WEB / "search_quality_evaluation.md").read_text()
    assert result["queries"] == 500 and result["seed"] == 20251019
    assert f"Hit@1 | {100 * result['known_item']['hit_at_1']:.1f}%" in text
    assert f"Precision@10 | {100 * result['same_topic']['precision_at_10']:.1f}%" in text
    assert result["same_topic"]["precision_at_10"] > 10 * result["same_topic"]["random_baseline"]
    assert "not measured" in text


LANDSCAPE = ROOT / "reports/research/2_rq1-rq4_landscape"
PHASE4_RUN = ROOT / "data/analysis/phase4_stratified_20261019T155909Z_v3"


def test_sensitivity_pooled_column_reproduces_the_published_rq2_rq3_results():
    table = pd.read_csv(LANDSCAPE / "sensitivity_rq2_rq3.csv")
    pooled = table[table.scenario.eq("all")].set_index(["measure", "term"])
    models = pd.read_csv(PHASE4_RUN / "oa_regression_results.csv").set_index(["model", "term"])
    for status in ("hybrid", "bronze", "diamond", "green", "gold"):
        published = models.loc[("adjusted_status_year", f"oa_{status}")]
        ours = pooled.loc[("status_vs_closed", f"oa_{status}")]
        assert ours.estimate == pytest.approx(published.estimate_log1p, abs=1e-5)
        assert ours.ci_low == pytest.approx(published.ci95_low, abs=1e-5)
        assert ours.n == published.n_complete_cases
    binary = models.loc[("unadjusted_binary", "oa_open")]
    assert pooled.loc[("open_vs_closed", "oa_open")].estimate == pytest.approx(binary.estimate_log1p, abs=1e-5)
    spearman = pd.read_csv(PHASE4_RUN / "statistical_test_results.csv").statistic.iloc[0]
    assert pooled.loc[("age_citation_spearman", "publication_age_years")].estimate == pytest.approx(spearman, abs=1e-5)


def test_sensitivity_report_matches_a_fresh_run(require_lfs):
    from ai_research_trends.analysis import sensitivity_rq2_rq3 as sensitivity

    require_lfs("data/processed/openalex_stratified/stratified_20261019T155909Z/*.parquet")
    fresh = sensitivity.analyse(sensitivity.load_inputs(ROOT))
    published = pd.read_csv(LANDSCAPE / "sensitivity_rq2_rq3.csv", keep_default_na=False, na_values=[""])
    assert fresh[["scenario", "measure", "term"]].values.tolist() == published[["scenario", "measure", "term"]].values.tolist()
    for column in ("estimate", "ci_low", "ci_high"):
        assert fresh[column].to_numpy() == pytest.approx(published[column].to_numpy(), rel=1e-5, abs=1e-9, nan_ok=True)
    assert fresh.direction.fillna("").tolist() == published.direction.fillna("").tolist()
    assert fresh.matches_all.fillna("").tolist() == published.matches_all.fillna("").tolist()
    text = (LANDSCAPE / "sensitivity_rq2_rq3.md").read_text()
    assert text == sensitivity.report(fresh, "figures/sensitivity_rq2_rq3.png")
    # The prose relies on these directions.
    direction = fresh[fresh.term.ne("citations")].set_index(["scenario", "term"]).direction
    assert direction[("all", "oa_open")] == "negative" and direction[("preprint", "oa_open")] == "positive"
    assert direction[("article", "natural_language_processing")] == "negative"
    assert direction[("preprint", "natural_language_processing")] == "positive"
    assert direction[("article", "oa_gold")] == direction[("article", "oa_green")] == "positive"
    assert direction[("preprint", "oa_gold")] == "unclear"
    for group in ("explainable_ai", "multimodal_machine_learning_applications", "reinforcement_learning"):
        assert direction[("article", group)] == direction[("preprint", group)] == "positive"
