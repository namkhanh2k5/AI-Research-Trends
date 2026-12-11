"""Read-only view of the published application snapshot.

The dashboard, the scheduler, the sync worker and the quarterly model refresh
all read the snapshot here, so they agree on what "synchronized" means. Nothing
in this module writes; publishing stays in ``ai_research_trends.web.sync``.

``read_snapshot`` returns one of three states:

- ``missing``: nothing was ever published, so a first sync may start;
- ``valid``: ``state.json`` and every file it points to passed verification;
- ``invalid``: a snapshot was published but cannot be used, with the reason.
  Callers must report it and must not treat it as a first sync, which would
  publish a store holding only the last two weeks.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from ai_research_trends.artifact_paths import application_artifacts
from ai_research_trends.file_io import file_sha256

DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "data/application/openalex_sync"
RUN_ID = re.compile(r"sync_[0-9]{8}T[0-9]{6}Z_[0-9a-f]{8}\Z")
INDEX_FILES = frozenset({"papers.parquet", "matrix.npz", "vectorizer.json"})
STATE_FILE = "state.json"
PENDING_FILE = "pending_rescans.json"


class SnapshotError(ValueError):
    """The published snapshot exists but failed verification."""


@dataclass(frozen=True)
class SyncSnapshot:
    """``status`` is set only when ``state`` is ``valid``; ``reason`` only when it is ``invalid``."""

    state: Literal["missing", "valid", "invalid"]
    status: dict[str, Any] | None = None
    reason: str | None = None


def read_json_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def run_directory(root: Path, run_id: object) -> Path:
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        raise ValueError("Unsafe run identifier")
    return root / "runs" / run_id


def completed_runs(root: Path) -> dict[str, dict[str, Any]]:
    """Manifests of completed runs by run ID, in the order they completed."""
    complete = []
    for path in (root / "runs").glob("sync_*/manifest.json"):
        manifest = read_json_object(path)
        if manifest.get("status") == "complete":
            complete.append((str(manifest.get("completed_at_utc", "")), path.parent.name, manifest))
    return {name: manifest for _, name, manifest in sorted(complete, key=lambda item: item[:2])}


def published_runs(root: Path, run_id: str | None) -> dict[str, dict[str, Any]]:
    """Completed runs whose works are in the store that ``run_id`` published.

    Each run records the run it was built on (``base_run``), so this follows
    that chain. A run that completed but was never published, or that a manual
    republication replaced, is left out. Runs from before ``base_run`` was
    recorded were published one after another, so every one that completed up
    to the first such run in the chain belongs to it.
    """
    complete = completed_runs(root)
    if run_id is None or run_id not in complete:
        return complete
    chain: set[str] = set()
    current: str | None = run_id
    while current is not None and current in complete and current not in chain:
        chain.add(current)
        if "base_run" not in complete[current]:
            for name, manifest in complete.items():  # ordered by completion
                if "base_run" not in manifest:
                    chain.add(name)
                if name == current:
                    break
            break
        base = complete[current]["base_run"]
        current = base["run_id"] if base else None
    return {name: manifest for name, manifest in complete.items() if name in chain}


def contiguous_coverage_start(windows: list[tuple[date, date]]) -> date | None:
    """First date of the gap-free block of windows that ends at the latest date."""
    if not windows:
        return None
    ordered = sorted(windows)
    first, last = ordered[0]
    for start, end in ordered[1:]:
        if start > last + timedelta(days=1):
            first = start
        last = max(last, end)
    return first


def load_state(root: Path) -> dict[str, Any] | None:
    """The published pointer, or ``None`` only when nothing was ever published.

    Cheap: checks the pointer itself, not the files behind it. Raises
    ``SnapshotError`` for an unreadable pointer, and for a pointer that is gone
    while completed runs remain.
    """
    path = root / STATE_FILE
    if not path.exists():
        complete = list(completed_runs(root))
        if complete:
            raise SnapshotError(f"{STATE_FILE} is missing although {len(complete)} completed run(s) exist, "
                                f"the latest being {complete[-1]}")
        return None
    try:
        state = read_json_object(path)
    except (OSError, ValueError) as exc:
        raise SnapshotError(f"{STATE_FILE} is unreadable: {exc}") from exc
    if state.get("status") != "complete":
        raise SnapshotError(f"{STATE_FILE} does not describe a completed sync")
    return state


def verify_state(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    """Check every file a pointer names; return it with the counts the app displays."""
    run = run_directory(root, state["run_id"])
    for field in ("window_end", "last_success_at_utc"):
        datetime.fromisoformat(str(state[field]).replace("Z", "+00:00"))
    date.fromisoformat(state["window_end"])
    application, index = Path(state["application_works"]), Path(state["index"])
    if not application.resolve().is_relative_to(root.resolve()):
        raise SnapshotError("the application store is outside the sync folder")
    if not application.is_file():
        raise SnapshotError(f"the application store is missing: {application.name} of {run.name}")
    if not index.resolve().is_relative_to(root.resolve()) and index != application_artifacts()["paper_discovery"]:
        raise SnapshotError("the paper index is outside the sync folder")
    if not index.is_dir():
        raise SnapshotError(f"the paper index is missing: {index}")
    manifest = read_json_object(run / "manifest.json")
    if manifest.get("status") != "complete":
        raise SnapshotError(f"run {run.name} is not complete")
    index_manifest = read_json_object(index / "manifest.json")
    if index_manifest.get("status") != "complete" or set(index_manifest.get("files", {})) != INDEX_FILES:
        raise SnapshotError("the paper index manifest is incomplete")
    indexed_hash = index_manifest.get("source", {}).get("application_works_sha256")
    if indexed_hash is not None and indexed_hash != state["application_sha256"]:
        raise SnapshotError("the paper index was built from a different application store")
    if file_sha256(application) != state["application_sha256"]:
        raise SnapshotError("the application store does not match its recorded SHA-256")
    for name, evidence in index_manifest["files"].items():
        artifact = index / name
        if not artifact.is_file():
            raise SnapshotError(f"paper index file is missing: {name}")
        if artifact.stat().st_size != evidence["bytes"] or file_sha256(artifact) != evidence["sha256"]:
            raise SnapshotError(f"paper index file does not match its recorded SHA-256: {name}")
    indexed = index_manifest.get("stats", {}).get("indexed_application_works")
    if indexed is None:
        # Backward-compatible count for indexes built before it was recorded.
        # Both source files were checksum-verified above.
        app_ids = set(pd.read_parquet(application, columns=["work_id"]).work_id)
        papers = pd.read_parquet(index / "papers.parquet", columns=["work_id", "publication_year"])
        # Historical research works win ID collisions and are dated no later
        # than 2025; never count those rows as new application works.
        indexed = int((papers.work_id.isin(app_ids) & (papers.publication_year >= 2026)).sum()) if app_ids else 0
    if not isinstance(indexed, int) or indexed < 0:
        raise SnapshotError("the paper index records an invalid work count")
    return {**state, "application_rows": int(manifest["application_rows"]),
            "indexed_application_works": indexed, "index_scope": index_manifest["scope"]}


def read_snapshot(root: Path = DEFAULT_ROOT) -> SyncSnapshot:
    """Verify the published snapshot and say whether it is missing, valid or invalid."""
    try:
        state = load_state(root)
        if state is None:
            return SyncSnapshot("missing")
        return SyncSnapshot("valid", status=verify_state(root, state))
    except KeyError as exc:
        return SyncSnapshot("invalid", reason=f"a sync record has no field {exc}")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return SyncSnapshot("invalid", reason=str(exc))


def pending_rescans(root: Path) -> dict[date, dict[str, Any]]:
    """1 January dates still waiting to be re-observed, oldest first."""
    path = root / PENDING_FILE
    if not path.exists():
        return {}
    try:
        days = read_json_object(path)["days"]
        return {date.fromisoformat(day): dict(record) for day, record in sorted(days.items())}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SnapshotError(f"{PENDING_FILE} is unreadable: {exc}") from exc
