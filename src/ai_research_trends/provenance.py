"""Where a new run came from: source commit, environment and input runs.

Add ``run_provenance(...)`` to the manifest of every *new* run. Manifests that
are already published are never rewritten: their recorded SHA-256 values stay
the reference for the artifacts they describe (see ``src/README.md``).
"""

from __future__ import annotations

import platform
import subprocess
from importlib import metadata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
# Packages whose version can change a run's numbers or bytes.
PACKAGES = ("requests", "PyYAML", "numpy", "pandas", "pyarrow", "scipy", "scikit-learn", "joblib")


def _git(*arguments: str) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(ROOT), *arguments], capture_output=True, text=True,
                                check=False, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def package_versions(packages: tuple[str, ...] = PACKAGES) -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in packages:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def run_provenance(source_runs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Commit, uncommitted-change flag, Python, dependency versions and source runs.

    ``git_commit`` is ``None`` outside a Git checkout. ``git_dirty`` is true when
    a tracked file differed from that commit, so the commit alone would not
    reproduce the run.
    """
    commit = _git("rev-parse", "HEAD")
    changes = _git("status", "--porcelain", "--untracked-files=no") if commit else None
    return {"git_commit": commit, "git_dirty": None if changes is None else bool(changes),
            "python": platform.python_version(), "packages": package_versions(),
            "source_runs": dict(source_runs or {})}
