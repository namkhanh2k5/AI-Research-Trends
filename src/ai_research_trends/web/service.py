"""Application boundary: verified local data, optional verified model, no network calls."""

from __future__ import annotations

import functools
import hashlib
import os
import json
import warnings
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from ai_research_trends.analysis.paper_query import full_topic_id, matching_papers, page_of
from ai_research_trends.analysis.web_queries import ResearchData
from ai_research_trends.artifact_paths import application_artifacts, application_sync_stale_hours
from ai_research_trends.file_io import file_sha256
from ai_research_trends.web import sync_state
from ai_research_trends.web.sync_state import SyncSnapshot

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


_VERIFIED_SNAPSHOT: dict[tuple, SyncSnapshot] = {}  # one entry: the current files


def _file_key(path: Path) -> tuple:
    try:
        stat = path.stat()
    except OSError:
        return (str(path), None)
    return (str(path), stat.st_mtime_ns, stat.st_size)


def _verified_snapshot(root: Path) -> SyncSnapshot:
    """``read_snapshot``, re-run only when a file it checks changes on disk.

    Verification hashes the whole synced store and index (hundreds of MB once
    a year is backfilled); every page view would otherwise pay for it.
    """
    try:
        state = json.loads((root / sync_state.STATE_FILE).read_text())
        index = Path(state["index"])
        paths = [root / sync_state.STATE_FILE, Path(state["application_works"]),
                 root / "runs" / Path(str(state["run_id"])).name / "manifest.json",
                 *(index / name for name in ("manifest.json", *sorted(sync_state.INDEX_FILES)))]
    except (OSError, ValueError, KeyError, TypeError):
        return sync_state.read_snapshot(root)  # stops at the pointer, so it is cheap
    key = tuple(_file_key(path) for path in paths)
    if key not in _VERIFIED_SNAPSHOT:
        _VERIFIED_SNAPSHOT.clear()
        _VERIFIED_SNAPSHOT[key] = sync_state.read_snapshot(root)
    return _VERIFIED_SNAPSHOT[key]


def sync_snapshot() -> SyncSnapshot:
    """Whether a synced snapshot is missing, valid or invalid; a valid one includes its freshness."""
    snapshot = _verified_snapshot(
        Path(os.environ.get("AI_TRENDS_APPLICATION_SYNC_ROOT", sync_state.DEFAULT_ROOT)))
    if snapshot.status is None:
        return snapshot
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
    return replace(snapshot, status=with_freshness(snapshot.status, stale_after_hours=threshold))


def sync_status() -> dict | None:
    """The verified snapshot's status, or ``None`` when there is no usable one."""
    return sync_snapshot().status


_SHA256: dict[tuple, str] = {}


def _sha256_cached(path: Path) -> str:
    key = _file_key(path)
    if key not in _SHA256:
        if len(_SHA256) > 8:
            _SHA256.clear()
        _SHA256[key] = file_sha256(path)
    return _SHA256[key]


def discovery_abstracts(work_ids: list[str], source: dict) -> dict[str, str]:
    """Abstracts of a few search results, read from the files the index was built from.

    The index stores no abstracts. A source file is read only when its checksum
    is the one the index recorded (``source`` is the index manifest's
    ``source``), so a result never shows another snapshot's text.
    """
    from ai_research_trends.web.paper_discovery import DEFAULT_WORKS

    files = []
    original = Path(__file__).resolve().parents[3] / DEFAULT_WORKS
    if original.is_file() and _sha256_cached(original) == source.get("source_works_sha256"):
        files.append(original)
    status = sync_status()
    if status and source.get("application_works_sha256") == status["application_sha256"]:
        files.append(Path(status["application_works"]))  # its checksum was verified with the snapshot
    return read_abstracts(work_ids, files)


@functools.lru_cache(maxsize=1)
def sample_topic_names() -> dict[str, str]:
    """OpenAlex names of every topic in the 2020–2025 sample, keyed by short ID (``T10028``).

    Labels topics outside the fourteen. The table is read only when its checksum
    is the one in the processed sample's manifest; otherwise this is empty.
    """
    import pyarrow.parquet as pq

    from ai_research_trends.web.paper_discovery import DEFAULT_WORKS

    folder = Path(__file__).resolve().parents[3] / DEFAULT_WORKS.parent
    try:
        expected = json.loads((folder / "manifest.json").read_text())["tables"]["work_topics"]["sha256"]
        if file_sha256(folder / "work_topics.parquet") != expected:
            return {}
        table = pq.read_table(folder / "work_topics.parquet", columns=["topic_id", "topic_name"])
    except (OSError, KeyError, TypeError, ValueError):
        return {}
    return {str(topic).rsplit("/", 1)[-1]: str(name)
            for topic, name in zip(table.column("topic_id").to_pylist(), table.column("topic_name").to_pylist())
            if topic and name}


def read_abstracts(work_ids: list[str], files: list[Path]) -> dict[str, str]:
    """``{Work ID: abstract}`` for the IDs found in ``files``; a missing or empty abstract is left out.

    The synced store is sorted by Work ID and written in small row groups, so
    reading a few IDs skips most of the file.
    """
    import pyarrow.parquet as pq

    found: dict[str, str] = {}
    for path in files:
        wanted = [work_id for work_id in work_ids if work_id not in found]
        if not wanted:
            break
        table = pq.read_table(path, columns=["work_id", "abstract"], filters=[("work_id", "in", wanted)])
        for work_id, text in zip(table.column("work_id").to_pylist(), table.column("abstract").to_pylist()):
            text = " ".join(str(text).split()) if text else ""
            if text:
                found[work_id] = text
    return found


def abstract_snippet(text: str, limit: int = 300) -> tuple[str, bool]:
    """The first ``limit`` characters, cut at a word boundary, and whether anything was cut."""
    if len(text) <= limit:
        return text, False
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…", True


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
SYNCED_SCOPE = "synced_application_works_2026_onward_not_research_sample"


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


def match_synced(frame, *, keyword: str | None = None, topic_id: str | None = None,
                 work_type: str | None = None, month: str | None = None, sort: str = "publication_date_desc"):
    """Every matching synced work in display order; a topic matches only the primary topic."""
    return matching_papers(frame, keyword=keyword, sort=sort, equal={
        "primary_topic_id": full_topic_id(topic_id) if topic_id else None, "work_type": work_type, "month": month})


def search_synced(frame, *, page: int = 1, page_size: int = 20, **filters) -> dict:
    """One page of ``match_synced``; same contract as ``ResearchData.search_papers``."""
    return page_of(match_synced(frame, **filters), scope=SYNCED_SCOPE, page=page, page_size=page_size)
