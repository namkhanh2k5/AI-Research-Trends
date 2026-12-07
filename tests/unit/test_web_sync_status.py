"""Current disclosure and sync freshness are honest and configurable."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from ai_research_trends.web import service


def test_web_freshness_and_current_test_disclosure():
    now = datetime(2026, 11, 5, 12, tzinfo=timezone.utc)
    recent = {"last_success_at_utc": (now - timedelta(hours=12)).isoformat()}
    old = {"last_success_at_utc": (now - timedelta(hours=72)).isoformat()}
    assert service.with_freshness(recent, now=now)["stale"] is False
    assert service.with_freshness(old, now=now)["stale"] is True
    assert service.with_freshness(old, now=now, stale_after_hours=96)["stale"] is False
    notice = service.current_2025_test_notice().lower()
    assert "evaluated once" in notice and "frozen before" in notice
    sources = [*Path("dashboard").rglob("*.py"), Path("src/ai_research_trends/web/ui.py")]
    active_app = "\n".join(path.read_text(encoding="utf-8").lower() for path in sources)
    assert "views/classify.py" in {path.relative_to("dashboard").as_posix() for path in sources[:-1]}
    for stale in ("remains sealed", "validation is pending", "has not been completed"):
        assert stale not in active_app


def test_sync_status_reads_configurable_freshness(monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr("ai_research_trends.web.sync.read_sync_status",
                        lambda *_: {"last_success_at_utc": (now - timedelta(hours=3)).isoformat()})
    monkeypatch.setenv("AI_TRENDS_SYNC_STALE_HOURS", "2")
    assert service.sync_status()["stale"] is True
    monkeypatch.setenv("AI_TRENDS_SYNC_STALE_HOURS", "not-a-number")
    assert service.sync_status()["stale"] is False
    with pytest.raises(ValueError, match="timezone-aware"):
        service.with_freshness({"last_success_at_utc": "2026-11-05T12:00:00"})
