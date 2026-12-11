"""Repository-visible Phase 4 publication and scientific-message checks."""

from __future__ import annotations

import hashlib
import inspect
import json
import re
from pathlib import Path

import matplotlib.image as mpimg
import pandas as pd
import pytest

from ai_research_trends.analysis.citation_impact import citation_tables
from ai_research_trends.analysis.figure_publication import publish_figures
from ai_research_trends.analysis.load_data import load_verified_tables
from ai_research_trends.analysis.open_access_analysis import oa_models
from ai_research_trends.analysis.report import (
    citation_tables_note, model_tables_note, publish_verified_report, render_report, render_verified_report,
)
from ai_research_trends.analysis.validation import verify_run


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "data/analysis/phase4_stratified_20261019T155909Z_v3"
# The run manifest pins the SHA-256 of every Phase 3 table (Git LFS objects).
PHASE3_TABLES = "data/processed/openalex_stratified/stratified_20261019T155909Z/*.parquet"
PUBLISHED = ROOT / "reports/figures/phase4"
PUBLICATION = ROOT / "reports/figures/phase4_figure_publication.json"
REPORT = ROOT / "reports/research/2_rq1-rq4_landscape/analysis_report.md"
README = ROOT / "README.md"
BRIEF = ROOT / "docs/history/phase4_presentation_brief.md"
IMAGE_LINK = re.compile(r"!?(?:\[[^\]]*\])\(([^)]+\.png)\)")


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _links(path: Path) -> list[Path]:
    return [(path.parent / relative).resolve() for relative in IMAGE_LINK.findall(path.read_text(encoding="utf-8"))]


def test_published_figure_manifest_and_decodable_images() -> None:
    manifest = json.loads(PUBLICATION.read_text(encoding="utf-8"))
    files = manifest["files"]
    assert manifest["figure_count"] == len(files) == 22
    assert len({item["name"] for item in files}) == 22
    assert {path.name for path in PUBLISHED.glob("*.png")} == {item["name"] for item in files}
    assert manifest["total_published_bytes"] == sum(item["published_bytes"] for item in files)
    for item in files:
        path = PUBLISHED / item["name"]
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        pixels = mpimg.imread(path)
        assert pixels.ndim in (2, 3) and min(pixels.shape[:2]) >= 400
        assert path.stat().st_size == item["published_bytes"] > 1000
        assert _hash(path) == item["published_sha256"] == item["source_sha256"]
        assert item["source_bytes"] == item["published_bytes"]
        assert item["transformation"] == "byte-identical copy"


def test_report_readme_and_brief_figure_links() -> None:
    expected = {PUBLISHED / item["name"] for item in json.loads(PUBLICATION.read_text())["files"]}
    report_links = _links(REPORT)
    readme_links = [path for path in _links(README) if path.parent == PUBLISHED]
    brief_links = _links(BRIEF)
    assert len(report_links) == len(expected) == 22
    assert set(report_links) == expected
    assert len(readme_links) == 5
    assert len(set(readme_links)) == 5
    assert len(brief_links) == 8
    assert all(path.is_file() for path in report_links + _links(README) + brief_links)
    text = REPORT.read_text(encoding="utf-8")
    assert "*Figure RQ1. Annual publication counts from complete OpenAlex population aggregates" in text
    assert "*Figure RQ2. Descriptive log1p citation distribution for 12,000 sampled works" in text
    assert "*Figure RQ3b. Adjusted six-status OLS associations in the sampled works" in text
    assert "*Figure RQ4. Selected country co-affiliation links among sampled works" in text


def test_rq3_scientific_language_and_model_identity() -> None:
    report = REPORT.read_text(encoding="utf-8")
    brief = BRIEF.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    source = inspect.getsource(render_report)
    for text in (report, brief, source):
        assert "unadjusted_binary" in text
        assert "adjusted_status_year" in text
        assert "geometric mean" in text
    for text in (report, brief):
        assert "2,506" in text and "3,559" in text and "2,678" in text
        assert "not a causal sign reversal" in text
    for text in (report, brief, readme):
        lower = text.lower()
        for unsupported in (
            "open access increases citations", "gold oa causes papers to be cited more",
            "oa improves research quality", "all oa papers outperform closed papers",
            "results prove the open access advantage",
        ):
            assert unsupported not in lower


@pytest.mark.skipif(not (RUN / "manifest.json").is_file(), reason="local Phase 4 run is Git-ignored")
def test_verified_source_and_publication_correspondence(tmp_path: Path, require_lfs) -> None:
    require_lfs(PHASE3_TABLES)
    summary = verify_run(RUN)
    assert summary["output_files"] == 64
    manifest = json.loads((RUN / "manifest.json").read_text())
    publication = json.loads(PUBLICATION.read_text())
    assert _hash(RUN / "manifest.json") == publication["source_manifest_sha256"]
    assert {name for name in manifest["outputs"] if name.endswith(".png")} == {
        f"figures/{item['name']}" for item in publication["files"]
    }
    for item in publication["files"]:
        assert _hash(RUN / "figures" / item["name"]) == item["source_sha256"]
    result = publish_figures(RUN, tmp_path / "figures", tmp_path / "publication.json")
    assert result["files"] == publication["files"]
    with pytest.raises(ValueError, match="differs"):
        (tmp_path / "figures" / publication["files"][0]["name"]).write_bytes(b"bad PNG")
        publish_figures(RUN, tmp_path / "figures", tmp_path / "publication.json")


@pytest.mark.skipif(not (RUN / "manifest.json").is_file(), reason="local Phase 4 run is Git-ignored")
def test_run_copy_of_the_report_links_inside_the_run(require_lfs) -> None:
    # The stored v3 copy predates this and keeps its original bytes; a new run writes these links.
    require_lfs(PHASE3_TABLES)
    text = render_verified_report(RUN, location="run")
    links = [link for link in re.findall(r"\]\(([^)#]+)\)", text) if "://" not in link]
    figures = [link for link in links if link.endswith(".png")]
    assert len(figures) == 22 and all(link.startswith("figures/") for link in figures)
    assert "../../../docs/06_statistical_analysis_plan.md" in links
    assert all((RUN / link).resolve().is_file() for link in links), [
        link for link in links if not (RUN / link).resolve().is_file()]
    # The published copy differs only in its figure links and its notes about the run's tables.
    published = re.sub(r"\nTables: .*\n(?:\n> \*\*Correction to .*\n)?", "", REPORT.read_text(encoding="utf-8"))
    assert text.replace("](figures/", "](../../figures/phase4/") == published


def test_rq2_and_rq3_tables_are_linked_with_their_corrections() -> None:
    """A reader who downloads a table from the report sees its known error right there."""
    text = REPORT.read_text(encoding="utf-8")
    rq2 = text[text.index("## 4. RQ2"):text.index("## 5. RQ3")]
    rq3 = text[text.index("## 5. RQ3"):text.index("## 6. RQ4")]
    for section, name in ((rq2, "fwci_descriptives.csv"), (rq3, "oa_model_diagnostics.csv")):
        link = re.search(rf"\[{re.escape(name)}\]\(([^)]+)\)", section)
        assert link and (REPORT.parent / link.group(1)).resolve() == RUN / name
        assert f"**Correction to `{name}`.**" in section[link.end():]
        assert "data/README.md#known-issues-in-retained-runs" in section
    assert "## Known issues in retained runs" in (ROOT / "data/README.md").read_text(encoding="utf-8")
    works = pd.read_csv(RUN / "citation_descriptives.csv").query("metric == 'cited_by_count'")
    for group_by in ("publication_year", "primary_subfield_id"):
        for row in works.loc[works.group_by.eq(group_by)].itertuples(index=False):
            assert f"{row.group}: {row.n:,}" in rq2  # every sampled work has a citation count


def test_the_corrected_tables_can_be_produced_from_the_retained_data(require_lfs) -> None:
    """A new run needs no file that the repository dropped, and writes the corrected values."""
    require_lfs(PHASE3_TABLES, "data/raw/openalex_stratified/stratified_20261019T155909Z/works.jsonl")
    source, _, _ = load_verified_tables(
        (ROOT / PHASE3_TABLES).parent, ROOT / "data/metadata/phase2_sampling_plan.json",
        ROOT / "data/metadata/population_counts_pre_phase2.json", ROOT / "config/topics.yaml")
    fwci = citation_tables(source["works"], source["category_membership"])[1]
    stored = pd.read_csv(RUN / "fwci_descriptives.csv")
    audit = pd.read_csv(RUN / "analytical_subset_audit.csv")
    totals = audit.loc[audit.subset.eq("fwci_observed")].set_index(["group_by", "group"]).total_sample_works
    changed = fwci.denominator.to_numpy() != stored.denominator.to_numpy()
    assert changed.sum() == 8
    for row in fwci.loc[changed].itertuples(index=False):
        assert row.denominator == totals[row.group_by, str(row.group)]
    references = oa_models(source["works"])[1].set_index("model")
    assert set(references.loc["unadjusted_binary", ["reference_year", "reference_work_type",
                                                    "reference_subfield"]]) == {"not in model"}
    assert references.at["adjusted_status_age", "reference_year"] == "age continuous"


def test_a_run_with_correct_tables_gets_no_correction() -> None:
    tables = {name: pd.read_csv(RUN / f"{name}.csv")
              for name in ("fwci_descriptives", "analytical_subset_audit", "oa_model_diagnostics")}
    assert "Correction" in "".join(citation_tables_note(tables, "run/") + model_tables_note(tables, "run/"))
    fwci, audit = tables["fwci_descriptives"], tables["analytical_subset_audit"]
    totals = audit.loc[audit.subset.eq("fwci_observed")].set_index(["group_by", "group"]).total_sample_works
    for index, row in fwci.iterrows():
        if row.group_by in ("publication_year", "primary_subfield_id"):
            fwci.loc[index, "denominator"] = totals[row.group_by, row.group]
    models = tables["oa_model_diagnostics"]
    models["reference_year"] = models.reference_year.mask(models.model.eq("unadjusted_binary"), "not in model")
    assert "Correction" not in "".join(citation_tables_note(tables, "run/") + model_tables_note(tables, "run/"))


@pytest.mark.skipif(not (RUN / "manifest.json").is_file(), reason="local Phase 4 run is Git-ignored")
def test_report_generator_sync_and_verified_rq3_values(tmp_path: Path, require_lfs) -> None:
    require_lfs(PHASE3_TABLES)
    regenerated = tmp_path / "report.md"
    publish_verified_report(RUN, regenerated)
    assert regenerated.read_bytes() == REPORT.read_bytes()
    with pytest.raises(ValueError, match="completed Phase 4"):
        publish_verified_report(RUN, RUN / "PHASE4_ANALYSIS_REPORT.md")
    models = pd.read_csv(RUN / "oa_regression_results.csv")
    report = REPORT.read_text(encoding="utf-8")
    brief = BRIEF.read_text(encoding="utf-8").replace("−", "-")
    for model, term in (("unadjusted_binary", "oa_open"),
                        ("adjusted_status_year", "oa_gold"),
                        ("adjusted_status_year", "oa_green")):
        row = models.loc[(models.model == model) & (models.term == term)].iloc[0]
        coefficient = f"{row.estimate_log1p:+.3f}"
        assert coefficient in report and coefficient in brief
        if model == "adjusted_status_year":
            interval = f"[{row.ci95_low:+.3f}, {row.ci95_high:+.3f}]"
            assert interval in report and interval in brief
    composition = pd.read_csv(RUN / "oa_composition.csv")
    green_preprints = composition.loc[
        (composition.oa_status == "green") & (composition.group_by == "work_type") &
        (composition["group"] == "preprint"), "works"
    ].iloc[0]
    assert f"{int(green_preprints):,}" in report and f"{int(green_preprints):,}" in brief
