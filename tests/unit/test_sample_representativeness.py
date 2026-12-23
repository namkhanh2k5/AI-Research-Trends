"""Sample-versus-population topic shares: stratified estimate, interval and verdict."""

import math

import pandas as pd
import pytest

from ai_research_trends.analysis.sample_representativeness import compare, compare_by_year, stratified_share


def test_stratified_share_weights_each_year_by_population_size():
    sample = pd.DataFrame({"n": [100, 100], "hits": [10, 30]}, index=[2020, 2021])
    population_n = pd.Series([300, 100], index=[2020, 2021])
    share, se = stratified_share(sample, population_n)
    assert share == pytest.approx(0.75 * 0.10 + 0.25 * 0.30)
    assert se == pytest.approx(math.sqrt(0.75**2 * 0.1 * 0.9 / 100 + 0.25**2 * 0.3 * 0.7 / 100))


def test_compare_flags_a_population_share_outside_the_sample_interval():
    sample_n = pd.Series([1000, 1000], index=[2020, 2021])
    population_n = pd.Series([50_000, 50_000], index=[2020, 2021])
    hits = pd.DataFrame({"group": ["a", "a", "b", "b"], "year": [2020, 2021, 2020, 2021],
                         "hits": [50, 50, 50, 50]})
    population = pd.DataFrame({"group": ["a", "a", "b", "b"], "year": [2020, 2021, 2020, 2021],
                               "work_count": [2_500, 2_500, 5_000, 5_000]})
    table = compare(hits, population, sample_n, population_n, {"a": "Topic A"}, "primary topic").set_index("group")
    assert table.loc["a", "label"] == "Topic A"
    assert table.loc["a", "population_share"] == pytest.approx(0.05)
    assert table.loc["a", "within_interval"]
    assert table.loc["b", "population_share"] == pytest.approx(0.10)
    assert not table.loc["b", "within_interval"]
    assert table.loc["b", "difference_points"] == pytest.approx(-5.0)


def test_a_year_without_sampled_hits_counts_as_zero():
    sample_n = pd.Series([100, 100], index=[2020, 2021])
    population_n = pd.Series([1_000, 1_000], index=[2020, 2021])
    hits = pd.DataFrame({"group": ["a"], "year": [2021], "hits": [20]})
    population = pd.DataFrame({"group": ["a", "a"], "year": [2020, 2021], "work_count": [0, 200]})
    row = compare(hits, population, sample_n, population_n, {}, "any topic").iloc[0]
    assert row.sample_works == 20
    assert row.sample_share == pytest.approx(0.10)
    assert row.population_share == pytest.approx(0.10)


def test_compare_by_year_checks_each_year_on_its_own_draw():
    sample_n = pd.Series([400, 400], index=[2020, 2021])
    population_n = pd.Series([10_000, 10_000], index=[2020, 2021])
    hits = pd.DataFrame({"group": ["a", "a"], "year": [2020, 2021], "hits": [40, 40]})
    population = pd.DataFrame({"group": ["a", "a"], "year": [2020, 2021], "work_count": [1_000, 2_000]})
    table = compare_by_year(hits, population, sample_n, population_n, {}, "primary topic").set_index("year")
    assert table.loc[2020, "sample_share"] == pytest.approx(0.10)
    half_width = 1.959963984540054 * math.sqrt(0.1 * 0.9 / 400)
    assert table.loc[2020, "ci_high"] == pytest.approx(0.10 + half_width)
    assert table.loc[2020, "within_interval"]
    assert not table.loc[2021, "within_interval"]
    assert table.loc[2021, "difference_points"] == pytest.approx(-10.0)
