"""Small, published aggregate-only evidence contract for the research UI."""

from __future__ import annotations

import json
from pathlib import Path

from ai_research_trends.file_io import file_sha256

ROOT = Path(__file__).resolve().parents[3]
EVIDENCE = ROOT / "reports/web_app/research_evidence.json"
PHASE4_RUN = ROOT / "data/analysis/phase4_stratified_20261019T155909Z_v3"


def load_published_evidence(path: Path = EVIDENCE) -> dict:
    evidence = json.loads(path.read_text(encoding="utf-8"))
    expected = {"model_comparison", "open_set", "reference_context", "rq6", "final_test_2025"}
    if not expected.issubset(evidence):
        raise ValueError(f"Published evidence missing: {sorted(expected - set(evidence))}")
    final = evidence["final_test_2025"]
    if final.get("year") != 2025 or evidence["open_set"].get("final_2025_test") != "EVALUATED_ONCE":
        raise ValueError("Published evidence must record the single 2025 test run")
    if not final.get("authorization"):
        raise ValueError("Published 2025 result must name its protocol amendment")
    return evidence


def verify_available_sources(evidence: dict, root: Path = ROOT) -> dict[str, bool]:
    """Check local originals when present; aggregates only, never work-level rows."""
    results = {}
    for name in ("model_comparison", "open_set", "reference_context", "rq6", "final_test_2025"):
        item = evidence[name]
        source = root / item["source"]
        if source.is_file():
            actual = file_sha256(source)
            if actual != item["source_sha256"]:
                raise ValueError(f"Published evidence source checksum mismatch: {name}")
            results[name] = True
        else:
            results[name] = False
    return results


def native_topic_trends(run_dir: Path = PHASE4_RUN) -> list[dict] | None:
    """RQ1's overlapping topic series from the published Phase 4 run, or ``None``.

    The table is read only when its SHA-256 is the one the run's manifest
    records; otherwise the page shows the published figure instead.
    """
    import pandas as pd

    path = run_dir / "native_topic_trends.csv"
    try:
        record = json.loads((run_dir / "manifest.json").read_text())["outputs"][path.name]
        if file_sha256(path) != record["sha256"]:
            return None
        frame = pd.read_csv(path, usecols=["series", "year", "work_count"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return frame.to_dict("records")
