"""Shared pytest helpers for the offline test suite.

Git LFS guard
-------------
Large data and model files are stored with Git LFS. The README quick start
clones with ``GIT_LFS_SKIP_SMUDGE=1`` and then downloads only the three files
the web app needs, so every other LFS-tracked file in that clone is a small
text *pointer* (``version https://git-lfs.github.com/spec/v1``, oid, size)
instead of the real bytes.

A test that reads such a file asks for the ``require_lfs`` fixture and calls
it, before using the files, with the paths it needs (absolute or relative to
the repository root; glob patterns such as ``*.parquet`` are expanded)::

    def test_verifies_phase4_run(require_lfs):
        require_lfs("data/processed/openalex_stratified/stratified_20261019T155909Z/*.parquet")
        ...

The test is skipped only when at least one of those files is an LFS pointer;
the skip reason names the files and the ``git lfs pull`` command that
downloads them. With every LFS object present (plain ``git lfs pull``) nothing
is skipped. A path that is not a file, or a pattern that matches no file,
fails the test instead, so a stale guard can neither hide a missing file nor
skip a test by accident.
"""

from __future__ import annotations

import os
import posixpath
from collections import Counter
from pathlib import Path
from typing import Callable

import pytest

ROOT = Path(__file__).resolve().parents[1]
LFS_POINTER_SIGNATURE = b"version https://git-lfs.github.com/spec/v1"
LFS_POINTER_MAX_BYTES = 1024  # The Git LFS specification keeps pointer files below 1024 bytes.


def is_lfs_pointer(path: Path) -> bool:
    """Return True if ``path`` holds a Git LFS pointer instead of the real object."""
    if not path.is_file() or path.stat().st_size >= LFS_POINTER_MAX_BYTES:
        return False
    with path.open("rb") as handle:
        return handle.read(len(LFS_POINTER_SIGNATURE)) == LFS_POINTER_SIGNATURE


def _expand(pattern: str | os.PathLike[str]) -> list[Path]:
    __tracebackhide__ = True
    text = os.fspath(pattern)
    path = Path(text)
    try:  # Glob characters count only below the repository root, never in ROOT itself.
        relative = path.relative_to(ROOT) if path.is_absolute() else path
    except ValueError:
        relative = None
    if relative is not None and any(char in str(relative) for char in "*?["):
        matches = sorted(match for match in ROOT.glob(str(relative)) if match.is_file())
        if not matches:
            pytest.fail(f"require_lfs: pattern {text!r} matches no file", pytrace=False)
        return matches
    path = path if path.is_absolute() else ROOT / path
    if not path.is_file():
        pytest.fail(f"require_lfs: {text!r} is not a file", pytrace=False)
    return [path]


def _display(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def lfs_pointers(*patterns: str | os.PathLike[str]) -> list[str]:
    """Repository-relative paths among ``patterns`` that are still LFS pointers."""
    __tracebackhide__ = True
    pointers: list[str] = []
    for pattern in patterns:
        for path in _expand(pattern):
            if is_lfs_pointer(path) and _display(path) not in pointers:
                pointers.append(_display(path))
    return pointers


def _skip_reason(pointers: list[str]) -> str:
    if len(pointers) == 1:
        return (f"Git LFS object not downloaded: {pointers[0]}; "
                f'run `git lfs pull --include="{pointers[0]}"`')
    if len(pointers) <= 3:
        return (f"Git LFS objects not downloaded: {', '.join(pointers)}; "
                f'run `git lfs pull --include="{",".join(pointers)}"`')
    folders = Counter(posixpath.dirname(pointer) for pointer in pointers)
    if len(folders) == 1:
        where = f"in {next(iter(folders))}/"
    else:
        counts = ", ".join(f"{count} in {folder}/" for folder, count in folders.items())
        where = f"({counts})"
    return (f"Git LFS objects not downloaded: {len(pointers)} pointer files {where}; "
            "run `git lfs pull`")


def skip_unless_lfs_downloaded(*patterns: str | os.PathLike[str]) -> None:
    """Skip the running test if any file it needs is an undownloaded LFS pointer."""
    __tracebackhide__ = True  # Report the skip at the test's own require_lfs(...) line.
    pointers = lfs_pointers(*patterns)
    if pointers:
        pytest.skip(_skip_reason(pointers))


@pytest.fixture
def require_lfs() -> Callable[..., None]:
    """Callable that skips the test unless the given Git LFS files are downloaded."""
    return skip_unless_lfs_downloaded


@pytest.fixture(autouse=True)
def _private_reading_list(tmp_path, monkeypatch):
    """Every test saves papers to its own file, never to the user's reading list."""
    monkeypatch.setenv("AI_TRENDS_READING_LIST", str(tmp_path / "reading_list.json"))
