"""Verified, atomic pointer to an immutable quarterly model bundle.

The frozen model is never changed. A corrupt pointer or bundle raises; the
website may explicitly fall back to the frozen bundle and display a warning.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import joblib

from ai_research_trends.analysis.web_queries import ResearchData
from ai_research_trends.ml.final_inference import TopicPlacementService
from ai_research_trends.preprocessing.validate_tables import file_sha256


def verify_candidate(directory: Path, web_dir: Path | None = None) -> dict:
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("bundle_kind") != "quarterly_refresh" or manifest.get("status") != "complete":
        raise ValueError("Not a completed quarterly model bundle")
    if not manifest.get("promotion_gate_passed") or manifest.get("uses_2025_final_test") is not False:
        raise ValueError("Model promotion gate or test isolation is invalid")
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


def promote(root: Path, candidate: Path, web_dir: Path) -> dict:
    """Verify first; atomically publish a pointer only after all gates pass."""
    root = root.resolve()
    candidate = candidate.resolve()
    if candidate.parent != root or not candidate.name.startswith("candidate_"):
        raise ValueError("Candidate must be an immutable direct child of model root")
    verify_candidate(candidate, web_dir)
    previous = active_model(root, web_dir)
    state = {"directory": candidate.name,
             "manifest_sha256": file_sha256(candidate / "manifest.json"),
             "previous_directory": previous.name if previous else None,
             "promoted_at_utc": datetime.now(timezone.utc).isoformat()}
    root.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".active_", suffix=".tmp", dir=root)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(state, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, root / "active.json")
        directory_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return state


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
