"""Verified, atomic pointer to an immutable quarterly model bundle.

The frozen model is never changed. A corrupt pointer or bundle raises; the
website may explicitly fall back to the frozen bundle and display a warning.

Training a quarter, promoting and rolling back all read the pointer and then
replace it, so each holds one lock on the model folder for the whole operation
(``model_lock``). A second one that starts meanwhile stops with an error
instead of overwriting the pointer history.

A candidate's gates are judged against the model being served when it was
trained, recorded as ``scored_against``. It is activated only while that model
is still the one served; otherwise it is stale. Every pointer change is
appended to ``activation_log.jsonl``.
"""

from __future__ import annotations

import json
import math
import os
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path

import joblib

from ai_research_trends.analysis.web_queries import ResearchData
from ai_research_trends.file_io import atomic_write_bytes, exclusive_lock, file_sha256, fsync_directory
from ai_research_trends.ml.final_inference import TopicPlacementService


def model_lock(root: Path) -> AbstractContextManager[None]:
    """Held by a refresh, a promotion or a rollback; released when its process ends."""
    return exclusive_lock(root / ".refresh.lock",
                          "Another model refresh, promotion or rollback is active; nothing was changed")


def verify_candidate(directory: Path, web_dir: Path | None = None) -> dict:
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("bundle_kind") != "quarterly_refresh" or manifest.get("status") != "complete":
        raise ValueError("Not a completed quarterly model bundle")
    if not manifest.get("promotion_gate_passed"):
        raise ValueError("Model promotion gate did not pass")
    expected = {"model.joblib", "frozen_config.json", "topic_catalogue.json"}
    if set(manifest.get("files", {})) != expected:
        raise ValueError("Incomplete quarterly bundle")
    for name, entry in manifest["files"].items():
        path = directory / name
        if not path.is_file() or path.stat().st_size != entry["bytes"] or file_sha256(path) != entry["sha256"]:
            raise ValueError(f"Quarterly bundle checksum mismatch: {name}")
    config = json.loads((directory / "frozen_config.json").read_text())
    threshold, floor = config.get("threshold"), config.get("confirmation_floor")
    if (config.get("model_family") != "linear_svm" or config.get("score_method") != "svm_margin" or
            config.get("model_version") != directory.name or len(config.get("classes", [])) != 14 or
            len(set(config["classes"])) != 14 or
            not isinstance(threshold, (int, float)) or not isinstance(floor, (int, float)) or
            not math.isfinite(threshold) or not math.isfinite(floor) or floor >= threshold):
        raise ValueError("Quarterly model configuration is inconsistent")
    catalogue = json.loads((directory / "topic_catalogue.json").read_text())
    if set(catalogue) != {topic.rsplit("/", 1)[-1] for topic in config["classes"]}:
        raise ValueError("Quarterly catalogue differs from model classes")
    if web_dir is not None and file_sha256(web_dir / "manifest.json") != manifest.get("web_manifest_sha256"):
        raise ValueError("Quarterly model does not match the web data package")
    return manifest


def active_model(root: Path, web_dir: Path | None = None) -> Path | None:
    """Return the active verified bundle, or None if no promotion exists."""
    pointer = root / "active.json"
    if not pointer.exists():
        return None
    state = json.loads(pointer.read_text())
    name = state.get("directory")
    if not isinstance(name, str) or not name.startswith("candidate_") or Path(name).name != name:
        raise ValueError("Unsafe active model pointer")
    directory = root / name
    if not directory.resolve().is_relative_to(root.resolve()):
        raise ValueError("Active model escapes model root")
    if file_sha256(directory / "manifest.json") != state.get("manifest_sha256"):
        raise ValueError("Active model manifest checksum mismatch")
    verify_candidate(directory, web_dir)
    return directory


def _pointer_directory(root: Path) -> str | None:
    """The candidate name recorded in ``active.json``, without verifying the bundle."""
    try:
        name = json.loads((root / "active.json").read_text()).get("directory")
    except (OSError, ValueError, AttributeError):
        return None
    return name if isinstance(name, str) and name.startswith("candidate_") and Path(name).name == name else None


class StaleCandidate(ValueError):
    """The model a candidate was judged against is no longer the one being served."""


def pointer_identity(root: Path) -> dict:
    """The model being served: the pointer's candidate and manifest hash, or ``None`` for the frozen model."""
    pointer = root / "active.json"
    if not pointer.exists():
        return {"directory": None, "manifest_sha256": None}
    state = json.loads(pointer.read_text())
    return {"directory": state.get("directory"), "manifest_sha256": state.get("manifest_sha256")}


def _describe(identity: dict) -> str:
    return identity["directory"] or "the frozen original model"


def check_scored_against(root: Path, candidate: Path, manifest: dict) -> None:
    """Refuse a candidate whose gates were judged against a model that is no longer served."""
    recorded = manifest.get("scored_against")
    if not isinstance(recorded, dict):
        raise StaleCandidate(f"{candidate.name} does not record which model it was judged against")
    try:
        current = pointer_identity(root)
    except (OSError, ValueError, AttributeError) as exc:
        raise StaleCandidate(f"The active model pointer cannot be read: {exc}") from exc
    if current != recorded:
        raise StaleCandidate(f"{candidate.name} was judged against {_describe(recorded)}, "
                             f"but {_describe(current)} is served now; train a new candidate instead")


def _log_activation(root: Path, action: str, directory: str | None, previous: str | None) -> None:
    line = {"at_utc": datetime.now(timezone.utc).isoformat(), "action": action,
            "directory": directory, "previous_directory": previous}
    with (root / "activation_log.jsonl").open("a") as handle:
        handle.write(json.dumps(line) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def was_activated(root: Path, name: str) -> bool:
    """Whether ``name`` was ever served, according to the activation log."""
    try:
        lines = (root / "activation_log.jsonl").read_text().splitlines()
    except FileNotFoundError:
        return False
    entries = [json.loads(line) for line in lines if line.strip()]
    return any(name in (entry.get("directory"), entry.get("previous_directory")) for entry in entries)


def resume_requested_activation(root: Path, candidate: Path, web_dir: Path) -> dict:
    """Finish an automatic activation that stopped after the candidate was written.

    For a caller that holds ``model_lock(root)``. Only a candidate trained with
    ``--promote-on-pass`` whose gates passed, which is not served and was never
    served before (a rolled-back candidate stays rolled back), is activated, and
    only while the model it was judged against is still served. Otherwise it is
    recorded as stale once and left alone.
    """
    root, candidate = root.resolve(), candidate.resolve()
    manifest = json.loads((candidate / "manifest.json").read_text())
    if not (manifest.get("promotion_requested") and manifest.get("promotion_gate_passed")):
        return {}
    if _pointer_directory(root) == candidate.name:
        return {}
    if was_activated(root, candidate.name):
        return {"activation": "not resumed: this candidate was served before and was replaced or rolled back"}
    record = root / f"stale_{candidate.name}.json"
    if record.exists():
        return {"activation": "stale", "stale_record": str(record)}
    try:
        state = promote_locked(root, candidate, web_dir, action="resume")
    except StaleCandidate as exc:
        atomic_write_bytes(record, (json.dumps({
            "candidate": candidate.name, "status": "stale", "reason": str(exc),
            "detected_at_utc": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n").encode())
        return {"activation": "stale", "reason": str(exc), "stale_record": str(record)}
    return {"activation": "resumed", "deployed": True, "active_pointer": state}


def promote(root: Path, candidate: Path, web_dir: Path) -> dict:
    """Verify first; atomically publish a pointer only after all gates pass.

    A damaged current bundle does not block replacing it: that is exactly
    when a verified candidate (or a rollback) is needed.
    """
    with model_lock(root):
        return promote_locked(root, candidate, web_dir)


def promote_locked(root: Path, candidate: Path, web_dir: Path, *, action: str = "promote") -> dict:
    """``promote`` for a caller that already holds ``model_lock(root)``.

    A rollback returns to a model that was served before, so it skips the
    check that the candidate's judged-against model is still served.
    """
    root = root.resolve()
    candidate = candidate.resolve()
    if candidate.parent != root or not candidate.name.startswith("candidate_"):
        raise ValueError("Candidate must be an immutable direct child of model root")
    manifest = verify_candidate(candidate, web_dir)
    if action != "rollback":
        check_scored_against(root, candidate, manifest)
    previous_problem = None
    try:
        previous = active_model(root, web_dir)
        previous_name = previous.name if previous else None
    except (ValueError, KeyError, OSError, TypeError) as exc:
        previous_name, previous_problem = _pointer_directory(root), str(exc)
    state = {"directory": candidate.name,
             "manifest_sha256": file_sha256(candidate / "manifest.json"),
             "previous_directory": previous_name,
             "promoted_at_utc": datetime.now(timezone.utc).isoformat()}
    if previous_problem:
        state["previous_invalid_reason"] = previous_problem
    atomic_write_bytes(root / "active.json", (json.dumps(state, indent=2) + "\n").encode())
    _log_activation(root, action, candidate.name, previous_name)
    return state


def rollback(root: Path, web_dir: Path) -> dict:
    """Re-activate the previously active candidate, or the frozen model if there is none.

    The previous candidate is verified before the pointer moves. Without one,
    the pointer is moved aside (kept for the record) and the app serves the
    frozen bundle.
    """
    with model_lock(root):
        return _rollback_locked(root.resolve(), web_dir)


def _rollback_locked(root: Path, web_dir: Path) -> dict:
    pointer = root / "active.json"
    if not pointer.exists():
        raise ValueError("No active quarterly model to roll back; the frozen model is already in use")
    try:
        previous = json.loads(pointer.read_text()).get("previous_directory")
    except (OSError, ValueError, AttributeError):
        previous = None
    if isinstance(previous, str) and previous:
        if not previous.startswith("candidate_") or Path(previous).name != previous:
            raise ValueError("Unsafe previous model pointer")
        state = promote_locked(root, root / previous, web_dir, action="rollback")
        return {**state, "rolled_back": True}
    current = _pointer_directory(root)
    retired = root / f"inactive_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    os.replace(pointer, retired)
    fsync_directory(root)
    _log_activation(root, "rollback", None, current)
    return {"directory": None, "rolled_back": True, "active": "frozen original model",
            "retired_pointer": retired.name}


class RefreshedTopicPlacementService(TopicPlacementService):
    """Same user-confirmation policy as the frozen service, with a new verifier."""

    def __init__(self, model_dir: Path, web_dir: Path):
        verify_candidate(model_dir, web_dir)  # before deserializing joblib
        self.config = json.loads((model_dir / "frozen_config.json").read_text())
        self.catalogue = json.loads((model_dir / "topic_catalogue.json").read_text())
        self.model = joblib.load(model_dir / "model.joblib")
        if list(self.model.named_steps["model"].classes_) != self.config["classes"]:
            raise ValueError("Quarterly serialized model class order changed")
        self.research = ResearchData(web_dir)
