"""Repository-visible Phase 4 publication and scientific-message checks."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pandas as pd

from ai_research_trends.analysis.citation_impact import citation_tables
from ai_research_trends.analysis.load_data import load_verified_tables
from ai_research_trends.analysis.open_access_analysis import oa_models
from ai_research_trends.analysis.report import (
    citation_tables_note, model_tables_note,
)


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
