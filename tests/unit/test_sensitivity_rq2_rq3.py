import math

import numpy as np
import pandas as pd
import pytest

from ai_research_trends.analysis.sensitivity_rq2_rq3 import (
    MIN_GROUP,
    analyse,
    controls,
    direction,
    report,
    rq3,
)


def _works(seed: int = 7, n: int = 1500) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    kind = rng.choice(["article", "preprint"], size=n, p=[0.7, 0.3])
    status = np.where(kind == "preprint", rng.choice(["green", "closed"], size=n, p=[0.8, 0.2]),
                      rng.choice(["closed", "gold", "green", "diamond"], size=n))
    year = rng.integers(2020, 2026, size=n)
    log_citations = 0.3 * (2025 - year) + 0.5 * (status == "gold") + rng.normal(0, 0.5, size=n)
    cited = np.maximum(np.round(np.expm1(np.clip(log_citations, 0, None))), 0).astype(int)
    return pd.DataFrame({
        "work_id": [f"W{i}" for i in range(n)], "publication_year": year, "work_type": kind,
        "cited_by_count": cited, "log1p_citations": np.log1p(cited),
        "publication_age_years": 2025.8 - year + rng.uniform(0, 0.9, size=n),
        "is_oa": status != "closed", "oa_status": status,
        "primary_subfield_id": rng.choice(["1702", "1707"], size=n), "is_retracted": False,
    })


def test_direction_needs_the_interval_to_exclude_zero():
    assert direction(0.1, 0.3) == "positive"
    assert direction(-0.3, -0.1) == "negative"
    assert direction(-0.1, 0.3) == "unclear"
    assert direction(math.nan, math.nan) == "too few"


def test_a_single_work_type_gets_no_type_dummy():
    works = _works()
    assert "type_preprint" in controls(works)
    only_preprints = works[works.work_type.eq("preprint")]
    assert not any(name.startswith("type_") for name in controls(only_preprints))
    assert "subfield_1707" not in controls(works, subfield=False)


def test_rare_statuses_get_no_coefficient_and_leave_the_model():
    works = _works()
    works.loc[works.index[:10], "oa_status"] = "bronze"
    rows = pd.DataFrame(rq3(works, "all"))
    bronze = rows[rows.term.eq("oa_bronze")].iloc[0]
    assert bronze.n_exposed == 10 < MIN_GROUP and math.isnan(bronze.estimate)
    assert rows[rows.term.eq("oa_gold")].n.iloc[0] == len(works) - 10
    gold = rows[rows.term.eq("oa_gold")].iloc[0]
    assert gold.ci_low > 0  # the simulated Gold gap is found


def test_too_few_closed_works_is_an_error():
    works = _works()
    works.loc[works.oa_status.eq("closed"), "oa_status"] = "green"
    with pytest.raises(ValueError, match="no reference group"):
        rq3(works, "all")


def test_every_split_result_is_compared_with_the_pooled_one():
    works = _works()
    groups = pd.DataFrame({"work_id": works.work_id[:400], "analytical_layer": "openalex_native",
                           "category": "computer_vision"})
    table = analyse({"works": works, "categories": groups})
    assert set(table.scenario) == {"all", "article", "preprint"}
    split = table[table.scenario.ne("all") & table.direction.isin(["positive", "negative", "unclear"])]
    assert set(split.matches_all) <= {"yes", "no"}
    text = report(table, "figure.png")
    assert "Articles only" in text and "Preprints only" in text and "not a prespecified test" in text
