"""Reader-facing artifact and documentation navigation contracts."""

import hashlib
from pathlib import Path

import pytest

from ai_research_trends.analysis.phase6_artifacts import resolve_historical_path, verify_phase6


ROOT = Path(__file__).resolve().parents[2]


def test_pilot_and_reproduction_have_identical_outputs_but_distinct_manifests(require_lfs):
    # verify_phase6 hashes every migrated artifact, including this Git LFS model.
    require_lfs("data/analysis/phase6/validation/catalogue_b_linear_svm.joblib")
    result = verify_phase6(ROOT)
    assert result["status"] == "PASS"
    assert result["historical_runs"] == 6
    assert result["identical_pilot_outputs_physically_deduplicated"] == 16
    assert result["stages"]["rq6_publication_v2"]["outputs_verified"] == 13
    assert not (ROOT / "data/analysis/phase6a_reproduction_20261028_phase6b").exists()
    pilot = ROOT / "data/analysis/phase6/pilot"
    repeat_manifest = ROOT / "data/analysis/phase6/provenance/pilot_reproduction_manifest.json"
    assert hashlib.sha256((pilot / "manifest.json").read_bytes()).digest() != hashlib.sha256(repeat_manifest.read_bytes()).digest()


def test_historical_phase6_path_resolution():
    old = "data/analysis/phase6a_reproduction_20261028_phase6b/topic_summary.csv"
    target = resolve_historical_path(old, ROOT)
    assert target == ROOT / "data/analysis/phase6/pilot/topic_summary.csv"
    assert resolve_historical_path("data/analysis/phase6a_reproduction_20261028_phase6b/manifest.json", ROOT).name == "pilot_reproduction_manifest.json"
    assert hashlib.sha256(target.read_bytes()).hexdigest() == "239447fc2f925b19dbcc16e516bdc9e5a37016e21d0adae1a57d8bd72fc3d3c6"
    with pytest.raises(ValueError, match="traversal"):
        resolve_historical_path("data/analysis/phase6a_reproduction_20261028_phase6b/../other.csv", ROOT)


def test_phase6_migration_rejects_corrupted_manifest(tmp_path):
    import shutil
    shutil.copytree(ROOT / "data/analysis/phase6", tmp_path / "data/analysis/phase6")
    path = tmp_path / "data/analysis/phase6/provenance/pilot_reproduction_manifest.json"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Historical manifest mismatch"):
        verify_phase6(tmp_path)


def test_phase6_migration_rejects_changed_output(tmp_path):
    import shutil
    shutil.copytree(ROOT / "data/analysis/phase6", tmp_path / "data/analysis/phase6")
    path = tmp_path / "data/analysis/phase6/pilot/topic_summary.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Migrated artifact mismatch"):
        verify_phase6(tmp_path)
