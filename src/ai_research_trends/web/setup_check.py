"""Check a fresh checkout before starting the app: links, Git LFS files and the search index.

Run ``openalex-check-setup`` from the repository root. It reads files only and
prints one line per check, with the command that fixes a problem. It does not
replace the checksum verifiers (``openalex-build-web-data verify`` and others).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from ai_research_trends.artifact_paths import application_artifacts
from ai_research_trends.web.paper_discovery import DEFAULT_WORKS

ROOT = Path(__file__).resolve().parents[3]
LFS_POINTER = b"version https://git-lfs.github.com/spec/v1"
CLONE_IN_LINUX = ("clone again inside Linux or WSL with Linux git (in WSL, under your home folder such as ~/, "
                  "not under /mnt/c)")


def tracked_links(root: Path) -> list[str] | None:
    """Paths Git stores as symbolic links, or ``None`` outside a Git checkout."""
    try:
        listing = subprocess.run(["git", "-C", str(root), "ls-files", "-s"], capture_output=True, text=True,
                                 check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [line.split("\t", 1)[1] for line in listing.splitlines() if line.startswith("120000 ")]


def app_files(root: Path) -> list[Path]:
    """The Git LFS files the app reads: the model, the paper index and the sample the search index is built from."""
    artifacts = application_artifacts(root / "config/application.yaml")
    return [artifacts["model_bundle"] / "model.joblib", artifacts["web_data"] / "paper_index.parquet",
            root / DEFAULT_WORKS]


def check(root: Path = ROOT) -> list[tuple[bool, str]]:
    results: list[tuple[bool, str]] = []
    results.append((sys.version_info >= (3, 11), f"Python {sys.version.split()[0]} (3.11 or newer needed)"))

    links = tracked_links(root)
    if links is None:
        results.append((False, "Not a Git checkout, so links and Git LFS files are missing: "
                               "use git clone, not a ZIP download"))
    else:
        broken = [link for link in links if not (root / link).is_symlink() or not (root / link).exists()]
        results.append((not broken, f"{len(links) - len(broken)} of {len(links)} links work" + (
            f"; broken: {', '.join(broken[:3])}{' …' if len(broken) > 3 else ''}. Git made them plain files, "
            f"so {CLONE_IN_LINUX}" if broken else "")))

    for path in app_files(root):
        name = path.relative_to(root)
        if not path.is_file():
            results.append((False, f"{name} is missing: run git lfs pull (see the README's quick start)"))
        elif path.read_bytes()[:len(LFS_POINTER)] == LFS_POINTER:
            results.append((False, f"{name} is a Git LFS pointer, not the file: run "
                                   f'git lfs pull --include="{name}"'))
        else:
            results.append((True, f"{name} downloaded"))

    config = root / "config/application.yaml"
    unix = b"\r\n" not in config.read_bytes()
    results.append((unix, "Line endings unchanged" if unix else
                    f"Files have Windows line endings, so checksums will not match: {CLONE_IN_LINUX}"))

    index = application_artifacts(config)["paper_discovery"] / "manifest.json"
    results.append((index.is_file(), "Paper search index built" if index.is_file() else
                    "Paper search index not built yet: run openalex-paper-discovery build"))
    return results


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    results = check()
    for passed, message in results:
        print(f"{'OK     ' if passed else 'PROBLEM'}  {message}")
    failed = sum(not passed for passed, _ in results)
    print("Ready: start the app with streamlit run dashboard/app.py --server.address 127.0.0.1" if not failed
          else f"{failed} problem{'' if failed == 1 else 's'} to fix before starting the app.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
