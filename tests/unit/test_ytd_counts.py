"""Exploratory year-to-date counts: same population scope, verified snapshots."""

import json
from datetime import date

import pytest

from ai_research_trends.web.ytd_counts import change_percent, collect, load_latest, period_filter, periods

TOPICS = [f"T{10000 + i}" for i in range(14)]


class FakeResponse:
    def __init__(self, payload):
        self.content = json.dumps(payload).encode()


class FakeClient:
    def __init__(self):
        self.calls = []

    def request(self, path, params):
        self.calls.append(params)
        current = "2026-01-01" in params["filter"]
        if "group_by" in params:
            return FakeResponse({"meta": {"count": 50}, "group_by": [
                {"key": f"https://openalex.org/{TOPICS[0]}", "count": 30 if current else 20},
                {"key": f"https://openalex.org/{TOPICS[1]}", "count": 20 if current else 0}]})
        full_year = "to_publication_date:2025-12-31" in params["filter"]
        return FakeResponse({"meta": {"count": 900 if full_year else 600 if current else 400}, "results": []})


def test_periods_use_the_same_calendar_span_and_population_scope():
    assert periods(date(2026, 12, 7)) == {"current": (date(2026, 1, 1), date(2026, 12, 7)),
                                          "previous": (date(2025, 1, 1), date(2025, 12, 7))}
    assert periods(date(2028, 2, 29))["previous"] == (date(2027, 1, 1), date(2027, 2, 28))
    scope = period_filter(date(2026, 1, 1), date(2026, 12, 7))
    assert "primary_topic.subfield.id:1702|1707" in scope and "type:article|review|preprint" in scope
    assert scope.endswith("is_retracted:false")


def test_collect_verifies_and_loads_the_latest_snapshot(tmp_path):
    client = FakeClient()
    summary = collect(tmp_path, as_of=date(2026, 12, 7), client=client, topic_ids=TOPICS)
    assert len(client.calls) == 5
    assert summary["current"]["works"] == 600 and summary["previous"]["works"] == 400
    assert summary["previous_full_year"] == {"year": 2025, "works": 900}
    assert summary["current"]["topic_works"][TOPICS[1]] == 20 and summary["previous"]["topic_works"][TOPICS[1]] == 0
    assert summary["current"]["topic_works"][TOPICS[5]] == 0
    assert load_latest(tmp_path) == summary
    assert change_percent(summary) == pytest.approx(50.0)
    assert change_percent(summary, TOPICS[0]) == pytest.approx(50.0)
    assert change_percent(summary, TOPICS[1]) is None  # no 2025 baseline to compare with
    run = tmp_path / json.loads((tmp_path / "latest.json").read_text())["run"]
    (run / "raw" / "current_total.json").write_text("{}")
    assert load_latest(tmp_path) is None


def test_collect_rejects_bad_inputs_and_missing_snapshot(tmp_path):
    assert load_latest(tmp_path) is None
    with pytest.raises(ValueError, match="14 catalogue topics"):
        collect(tmp_path, as_of=date(2026, 12, 7), client=FakeClient(), topic_ids=TOPICS[:3])
    with pytest.raises(ValueError, match="as_of"):
        collect(tmp_path, as_of=date(2025, 12, 7), client=FakeClient(), topic_ids=TOPICS)
