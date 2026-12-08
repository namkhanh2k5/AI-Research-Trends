"""Application boundary: verified local data, optional verified model, no network calls."""

from __future__ import annotations

import os
import hashlib
import json
import warnings
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from ai_research_trends.analysis.web_queries import ResearchData
from ai_research_trends.artifact_paths import application_artifacts

_APPLICATION = application_artifacts()
DEFAULT_WEB = _APPLICATION["web_data"]
DEFAULT_MODEL = _APPLICATION["model_bundle"]
DEFAULT_DISCOVERY = _APPLICATION["paper_discovery"]


def model_activation_status() -> dict:
    """A failed active bundle is visible and falls back to the frozen model."""
    from ai_research_trends.ml.model_activation import active_model
    from ai_research_trends.ml.quarterly_refresh import DEFAULT_OUTPUT

    if override := os.environ.get("AI_TRENDS_MODEL"):
        return {"active": False, "model": override, "warning": None, "override": True}
    web = Path(os.environ.get("AI_TRENDS_WEB_DATA", DEFAULT_WEB))
    root = Path(os.environ.get("AI_TRENDS_MODEL_REFRESH_ROOT", DEFAULT_OUTPUT))
    try:
        active = active_model(root, web)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        return {"active": False, "model": str(DEFAULT_MODEL), "warning": str(exc), "override": False}
    return {"active": active is not None, "model": str(active or DEFAULT_MODEL),
            "warning": None, "override": False}


def current_2025_test_notice() -> str:
    """Current 2025 test status, separate from the historical frozen protocol."""
    return ("The frozen model was evaluated once on the 2025 temporal hold-out; git history "
            "shows the model was frozen before the 2025 labels were published.")


def artifact_paths() -> tuple[Path, Path]:
    web = Path(os.environ.get("AI_TRENDS_WEB_DATA", DEFAULT_WEB))
    if override := os.environ.get("AI_TRENDS_MODEL"):
        return web, Path(override)
    status = model_activation_status()
    if status["warning"]:
        warnings.warn(f"Active quarterly model unavailable; using frozen model: {status['warning']}",
                      RuntimeWarning, stacklevel=2)
    return web, Path(status["model"])


def discovery_path() -> Path:
    if override := os.environ.get("AI_TRENDS_DISCOVERY_INDEX"):
        return Path(override)
    status = sync_status()
    return Path(status["index"]) if status else DEFAULT_DISCOVERY


_VERIFIED_SYNC: dict[tuple, dict | None] = {}  # one entry: the current files


def _verified_sync(root: Path) -> dict | None:
    """``read_sync_status``, re-run only when a file it checks changes on disk.

    Verification hashes the whole synced store and index (hundreds of MB once
    a year is backfilled); every page view would otherwise pay for it.
    """
    from ai_research_trends.web.sync import read_sync_status

    try:
        state = json.loads((root / "state.json").read_text())
        index = Path(state["index"])
        paths = [root / "state.json", Path(state["application_works"]),
                 root / "runs" / Path(str(state["run_id"])).name / "manifest.json",
                 *(index / name for name in ("manifest.json", "papers.parquet", "matrix.npz", "vectorizer.json"))]
        key = (read_sync_status, *((str(path), path.stat().st_mtime_ns, path.stat().st_size) for path in paths))
    except (OSError, ValueError, KeyError, TypeError):
        return read_sync_status(root)
    if key not in _VERIFIED_SYNC:
        _VERIFIED_SYNC.clear()
        _VERIFIED_SYNC[key] = read_sync_status(root)
    return _VERIFIED_SYNC[key]


def sync_status() -> dict | None:
    from ai_research_trends.web.sync import DEFAULT_ROOT
    status = _verified_sync(Path(os.environ.get("AI_TRENDS_APPLICATION_SYNC_ROOT", DEFAULT_ROOT)))
    if status is None:
        return None
    from ai_research_trends.artifact_paths import application_sync_stale_hours

    try:
        configured = application_sync_stale_hours()
    except (ValueError, OSError):
        configured = 48.0
    raw_threshold = os.environ.get("AI_TRENDS_SYNC_STALE_HOURS", str(configured))
    try:
        threshold = float(raw_threshold)
        if not 1 <= threshold <= 8760:
            raise ValueError("Out-of-range freshness threshold")
    except ValueError:
        threshold = configured
    return with_freshness(status, stale_after_hours=threshold)


def with_freshness(status: dict, *, stale_after_hours: float = 48,
                   now: datetime | None = None) -> dict:
    """Describe freshness without claiming complete OpenAlex change capture.

    Stale when either the last successful window or the end of the latest
    covered publication day is older than the threshold. A run that re-scans
    past days and then fails refreshes the first but not the second.
    """
    if not 1 <= stale_after_hours <= 8760:
        raise ValueError("Invalid freshness threshold")
    observed = datetime.fromisoformat(status["last_success_at_utc"].replace("Z", "+00:00"))
    if observed.tzinfo is None:
        raise ValueError("Sync timestamp must be timezone-aware")
    reference = now or datetime.now(timezone.utc)
    if reference.tzinfo is None:
        raise ValueError("Reference time must be timezone-aware")
    reference = reference.astimezone(timezone.utc)
    hours = max(0.0, (reference - observed.astimezone(timezone.utc)).total_seconds() / 3600)
    covered_until = datetime.combine(date.fromisoformat(status["window_end"]) + timedelta(days=1),
                                     time(), timezone.utc)
    coverage_hours = max(0.0, (reference - covered_until).total_seconds() / 3600)
    return {**status, "hours_since_success": hours, "hours_since_coverage": coverage_hours,
            "stale": max(hours, coverage_hours) > stale_after_hours,
            "stale_after_hours": stale_after_hours}


def load_discovery(path: Path | None = None):
    from ai_research_trends.web.paper_discovery import PaperDiscovery

    return PaperDiscovery(path or discovery_path())


def suggestion_message(status: str) -> str:
    """Three score-strength states; never assert an automatic topic assignment."""
    messages = {
        "confident_suggestion": "The model found a stronger candidate topic. Please review and confirm it yourself.",
        "needs_user_confirmation": "Possible topics were found, but the score is insufficient for a strong suggestion. Please review the alternatives.",
        "no_confident_match": "This idea may lie outside the fourteen supported topics. You can revise the description or browse topics manually.",
    }
    if status not in messages:
        raise ValueError(f"Unknown suggestion status: {status}")
    return messages[status]


def load_research(path: Path | None = None) -> ResearchData:
    web, _ = artifact_paths()
    return ResearchData(path or web)


def load_model(model_path: Path | None = None, web_path: Path | None = None):
    from ai_research_trends.ml.final_inference import TopicPlacementService
    from ai_research_trends.ml.model_activation import RefreshedTopicPlacementService

    web, model = artifact_paths()
    chosen = model_path or model
    manifest = json.loads((chosen / "manifest.json").read_text())
    if manifest.get("bundle_kind") == "quarterly_refresh":
        return RefreshedTopicPlacementService(chosen, web_path or web)
    return TopicPlacementService(chosen, web_path or web)


def validate_draft(title: str, abstract: str) -> tuple[str, str]:
    if not isinstance(title, str) or not isinstance(abstract, str):
        raise ValueError("Title and abstract must be text")
    title, abstract = title.strip(), abstract.strip()
    if not title or len(title) > 500:
        raise ValueError("Title must contain 1–500 characters")
    if len(abstract) < 50 or len(abstract.split()) < 8 or len(abstract) > 20000:
        raise ValueError("Abstract must contain 50–20,000 characters and at least 8 words")
    if "\x00" in title + abstract:
        raise ValueError("NUL characters are not allowed")
    return title, abstract


def draft_fingerprint(title: str, abstract: str) -> str:
    """Bind a suggestion to the normalized text actually supplied by the user."""
    if not isinstance(title, str) or not isinstance(abstract, str):
        raise ValueError("Title and abstract must be text")
    normalized = "\0".join(" ".join(value.split()) for value in (title, abstract))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def doi_url(value: str | None) -> str | None:
    """Return an HTTPS DOI resolver URL only for a plausible DOI."""
    if not isinstance(value, str) or not value.strip():
        return None
    doi = value.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix):]
            break
    if not doi.lower().startswith("10.") or "/" not in doi or any(c.isspace() for c in doi):
        return None
    return f"https://doi.org/{doi}"


def topic_brief(data: ResearchData, topic_id: str) -> dict:
    """Manual browsing intentionally never loads or runs the ML model."""
    return data.get_topic_brief(topic_id)


def classify(service, title: str, abstract: str) -> dict:
    title, abstract = validate_draft(title, abstract)
    result = service.place_research_draft(title, abstract, top_k=3)
    if result.get("automatic_placement") is not False or result.get("requires_user_confirmation") is not True:
        raise ValueError("Unsafe automatic-placement result")
    return result


SYNCED_COLUMNS = ("work_id", "title", "publication_date", "publication_year", "work_type", "doi",
                  "primary_topic_id", "cited_by_count")
SYNCED_SORTS = {"publication_date_desc": (["publication_date", "work_id"], [False, True]),
                "citations_desc": (["cited_by_count", "work_id"], [False, True])}


def load_synced_works(path: Path):
    """Display columns of the verified synced store (abstracts are not needed to browse).

    ``month`` is ``YYYY-MM``, except ``YYYY-01-01`` for works dated 1 January:
    OpenAlex gives that date to works that state only a year, so the day holds
    several times a normal month and is kept out of the January total.
    """
    import pandas as pd

    frame = pd.read_parquet(path, columns=list(SYNCED_COLUMNS))
    dates = frame["publication_date"].astype(str)
    frame["publication_date"] = dates
    frame["month"] = dates.str[:7].where(~dates.str.endswith("-01-01"), dates)
    return frame


def search_synced(frame, *, keyword: str | None = None, topic_id: str | None = None,
                  work_type: str | None = None, month: str | None = None,
                  sort: str = "publication_date_desc", page: int = 1, page_size: int = 20) -> dict:
    """Same contract as ``ResearchData.search_papers``, over synced works from 2026 onward."""
    import pandas as pd

    if page < 1 or not 1 <= page_size <= 100:
        raise ValueError("Invalid pagination")
    if sort not in SYNCED_SORTS:
        raise ValueError("Unsupported sort")
    if keyword:
        frame = frame.loc[frame.title.fillna("").str.contains(keyword, case=False, regex=False)]
    if topic_id:
        full = topic_id if topic_id.startswith("https://openalex.org/") else f"https://openalex.org/{topic_id}"
        frame = frame.loc[frame.primary_topic_id.eq(full)]
    if work_type:
        frame = frame.loc[frame.work_type.eq(work_type)]
    if month:
        frame = frame.loc[frame.month.eq(month)]
    columns, ascending = SYNCED_SORTS[sort]
    frame = frame.sort_values(columns, ascending=ascending, kind="stable")
    total = len(frame)
    frame = frame.iloc[(page - 1) * page_size:page * page_size]
    return {"scope": "synced_application_works_2026_onward_not_research_sample", "total": total, "page": page,
            "page_size": page_size, "items": frame.astype(object).where(pd.notna(frame), None).to_dict("records")}
