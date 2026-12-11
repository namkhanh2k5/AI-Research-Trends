"""The run, figure and report indexes must name things that exist and can be run."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INDEXES = ("README.md", "data/README.md", "src/README.md", "models/README.md", "config/README.md",
           "reports/README.md", "reports/figures/README.md", "reports/research/README.md",
           "reports/topic_model/README.md", "deliverables/README.md", "docs/README.md",
           "docs/08_reproducibility.md", "docs/09_web_application.md", "docs/10_scheduled_updates.md",
           "docs/11_deployment_guide.md")


def _anchor(heading: str) -> str:
    """The id GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def _run_rows() -> list[tuple[str, str]]:
    text = (ROOT / "data/README.md").read_text(encoding="utf-8")
    table = text[text.index("## Main runs"):text.index("## Known issues")]
    rows = re.findall(r"(?m)^\| \[[^\]]+\]\(([^)]+)\) \|.*\| `([^`]+)`[^|]*\|$", table)
    assert len(rows) == sum(line.startswith("| [") for line in table.splitlines()) >= 12
    return rows


@pytest.mark.parametrize("index", INDEXES)
def test_every_local_link_in_the_indexes_resolves(index):
    path = ROOT / index
    for link in re.findall(r"\]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
        if "://" in link or link.startswith("mailto:"):
            continue
        target, _, anchor = link.partition("#")
        resolved = (path.parent / target).resolve() if target else path
        assert resolved.exists(), f"{index}: {link}"
        if anchor and resolved.suffix == ".md":
            headings = re.findall(r"(?m)^#{1,6} (.+)$", resolved.read_text(encoding="utf-8"))
            assert anchor in {_anchor(heading) for heading in headings}, f"{index}: {link}"


def test_every_main_run_has_a_check_that_exists():
    commands = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]
    for run, command in _run_rows():
        directory = (ROOT / "data" / run).resolve()
        assert directory.is_dir(), run
        program, *arguments = command.split()
        assert program == "python" or program in commands, command
        for argument in arguments:
            if "/" in argument:
                assert (ROOT / argument).exists(), command


def test_figure_index_states_the_formats_that_are_there():
    figures = ROOT / "reports/figures"
    text = (figures / "README.md").read_text(encoding="utf-8")
    png, svg = ({path.stem for path in (figures / "phase4").glob(f"*.{kind}")} for kind in ("png", "svg"))
    assert png == svg and f"{len(png)} figures, each as PNG and SVG" in text
    for folder, published in (("phase5", figures / "phase5"), ("topic_model", figures / "topic_model"),
                              ("4_rq6_topic_labels", ROOT / "reports/research/4_rq6_topic_labels")):
        row = next(line for line in text.splitlines() if line.startswith("| [") and f"{folder}/]" in line)
        assert f"| {len(list(published.rglob('*.png')))} PNG |" in row
        assert not list(published.rglob("*.svg"))
