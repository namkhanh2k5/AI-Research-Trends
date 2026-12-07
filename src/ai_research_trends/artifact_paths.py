"""Resolve recorded research inputs inside the current repository checkout.

Older immutable manifests may contain absolute paths from the machine that
created them. Remapping changes only where bytes are read; callers must still
verify each manifest's recorded SHA-256 before using an input.
"""

from __future__ import annotations

from pathlib import Path

import yaml


_PROJECT_ROOTS = frozenset({"data", "config", "docs", "models"})
_APPLICATION_CONFIG = Path(__file__).resolve().parents[2] / "config/application.yaml"
_APPLICATION_KEYS = frozenset({"web_data", "model_bundle", "paper_discovery"})


def application_artifacts(config_path: Path = _APPLICATION_CONFIG) -> dict[str, Path]:
    """Resolve the three active application artifacts from one checked config.

    Return absolute paths so the Streamlit app is independent of the launch
    directory. Historical manifests are not rewritten or used as settings.
    """
    root = config_path.resolve().parent.parent
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or config.get("schema_version") != 1:
        raise ValueError("Unsupported application configuration")
    entries = config.get("artifacts")
    if not isinstance(entries, dict) or set(entries) != _APPLICATION_KEYS:
        raise ValueError("Incomplete application artifact configuration")
    resolved: dict[str, Path] = {}
    for name, value in entries.items():
        if not isinstance(value, str) or not value:
            raise ValueError(f"Invalid application artifact path: {name}")
        relative = Path(value)
        expected_root = "models" if name == "model_bundle" else "data"
        if (not relative.parts or relative.is_absolute() or ".." in relative.parts
                or relative.parts[0] != expected_root):
            raise ValueError(f"Unsafe application artifact path: {name}")
        target = (root / relative).resolve()
        if not target.is_relative_to(root):
            raise ValueError(f"Application artifact escapes the project: {name}")
        resolved[name] = target
    return resolved


def application_sync_stale_hours(config_path: Path = _APPLICATION_CONFIG) -> float:
    """Hours after the last successful sync before the app warns (default 48).

    Kept in the checked config so it matches the documented sync schedule
    without depending on a shell profile; ``AI_TRENDS_SYNC_STALE_HOURS`` still
    overrides it for one process.
    """
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    value = config.get("sync_stale_hours", 48) if isinstance(config, dict) else 48
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 1 <= value <= 8760:
        raise ValueError("sync_stale_hours must be a number from 1 to 8760")
    return float(value)


def repository_root(run_dir: Path) -> Path:
    """Find the checkout owning a versioned run, never a different local clone."""
    directory = run_dir.resolve()
    for candidate in (directory, *directory.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    raise ValueError(f"Run is not inside a project checkout: {run_dir}")


# Files moved byte-for-byte in the 2026-12 reader-facing reorganization of
# docs/ and reports/. Manifests keep the paths they were written with; this
# table maps them (or their parent folders) to the current locations. The
# full list of moves is in docs/history/relocations.md.
RELOCATED = {
    "docs/FINALIZATION_P2_INTEGRATION_PROTOCOL.md": "docs/history/protocols/FINALIZATION_P2_INTEGRATION_PROTOCOL.md",
    "docs/PHASE4_STATISTICAL_ANALYSIS_PLAN.md": "docs/06_statistical_analysis_plan.md",
    "reports/finalization_p1": "reports/topic_model/training_data/tables",
    "reports/finalization_p2": "reports/research/4_rq6_topic_labels/label_audit",
    "reports/phase6": "reports/research/4_rq6_topic_labels",
    "reports/research/phase5": "reports/research/3_rq5_references",
    "reports/figures/finalization_p3": "reports/figures/topic_model",
}


def relocated(relative: Path) -> Path:
    """Current repository-relative location of a path recorded before a move."""
    for before, after in RELOCATED.items():
        if relative == Path(before) or Path(before) in relative.parents:
            return Path(after) / relative.relative_to(before)
    return relative


def resolve_manifest_input(recorded_path: str, run_dir: Path) -> Path:
    """Map a project input from a manifest to the current checkout safely.

    Only the project's known top-level artifact directories are accepted.
    Ambiguous absolute paths, traversal and symlinks escaping the checkout are
    rejected rather than reading arbitrary files from another machine.
    """
    if not isinstance(recorded_path, str) or not recorded_path:
        raise ValueError("Manifest input path is empty")
    recorded = Path(recorded_path.replace("\\", "/"))
    if ".." in recorded.parts:
        raise ValueError(f"Manifest input path traverses outside project: {recorded_path}")
    if recorded.is_absolute():
        anchors = [i for i, part in enumerate(recorded.parts) if part in _PROJECT_ROOTS]
        if len(anchors) != 1:
            raise ValueError(f"Ambiguous manifest input path: {recorded_path}")
        relative = Path(*recorded.parts[anchors[0]:])
    else:
        relative = recorded
    if not relative.parts or relative.parts[0] not in _PROJECT_ROOTS:
        raise ValueError(f"Manifest input is not a project artifact: {recorded_path}")
    root = repository_root(run_dir)
    candidate = root / relative
    if not candidate.exists():
        candidate = root / relocated(relative)
    if not candidate.resolve().is_relative_to(root):
        raise ValueError(f"Manifest input escapes project checkout: {recorded_path}")
    return candidate
