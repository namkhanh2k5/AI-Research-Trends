"""Retention of application-sync snapshots and the configured freshness threshold."""

import fcntl
import json
from pathlib import Path

import pytest

from ai_research_trends.artifact_paths import application_sync_stale_hours
from ai_research_trends.web.sync_retention import plan, prune


def _run(root: Path, name: str, status: str = "complete") -> Path:
    run = root / "runs" / name
    (run / "raw_pages").mkdir(parents=True)
    (run / "raw_pages" / "page_0001.json").write_text("{}")
    (run / "application_works.parquet").write_bytes(b"x" * 10)
    (run / "index").mkdir()
    (run / "index" / "matrix.npz").write_bytes(b"y" * 20)
    (run / "manifest.json").write_text(json.dumps({"status": status, "run_id": name,
                                                   "index": str((run / "index").resolve())}))
    return run


def _store(tmp_path: Path) -> tuple[Path, list[Path], Path]:
    root = tmp_path / "sync"
    runs = [_run(root, f"sync_20261201T00000{i}Z_aaaa") for i in range(1, 5)]
    incomplete = _run(root, "sync_20261202T000000Z_bbbb", status="incomplete")
    active = runs[-1]
    (root / "state.json").write_text(json.dumps({
        "status": "complete", "run_id": active.name,
        "application_works": str((active / "application_works.parquet").resolve()),
        "index": str((active / "index").resolve())}))
    return root, runs, incomplete


def test_prune_keeps_active_recovery_evidence_and_incomplete_runs(tmp_path):
    root, runs, incomplete = _store(tmp_path)
    expected = [runs[i] / name for i in (0, 1) for name in ("application_works.parquet", "index")]
    assert plan(root) == expected
    dry = prune(root)
    assert dry == {"execute": False, "keep": 2, "removed": 4, "bytes": 60,
                   "runs": sorted(r.name for r in runs[:2])}
    assert all(path.exists() for path in expected)  # dry run deletes nothing
    done = prune(root, execute=True)
    assert done["removed"] == 4 and not any(path.exists() for path in expected)
    for run in runs:  # evidence survives in every run
        assert (run / "manifest.json").is_file() and (run / "raw_pages" / "page_0001.json").is_file()
    for run in runs[2:]:  # active and previous snapshots survive
        assert (run / "application_works.parquet").is_file() and (run / "index").is_dir()
    assert (incomplete / "application_works.parquet").is_file()
    log = [json.loads(line) for line in (root / "retention_log.jsonl").read_text().splitlines()]
    assert len(log) == 1 and len(log[0]["removed"]) == 4
    assert prune(root, execute=True)["removed"] == 0  # idempotent


def test_prune_never_removes_an_index_the_active_state_points_to(tmp_path):
    root, runs, _ = _store(tmp_path)
    state = json.loads((root / "state.json").read_text())
    state["index"] = str((runs[0] / "index").resolve())  # an empty run reused an old index
    (root / "state.json").write_text(json.dumps(state))
    targets = plan(root)
    assert runs[0] / "index" not in targets and runs[0] / "application_works.parquet" in targets


def test_prune_refuses_unsafe_states_and_running_sync(tmp_path):
    root, runs, _ = _store(tmp_path)
    with pytest.raises(ValueError, match="at least 2"):
        plan(root, keep=1)
    with (root / ".sync.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(RuntimeError, match="sync is running"):
            prune(root, execute=True)
    state = json.loads((root / "state.json").read_text())
    state["run_id"] = "sync_missing"
    (root / "state.json").write_text(json.dumps(state))
    with pytest.raises(ValueError, match="missing or incomplete"):
        plan(root)
    assert all((run / "index").exists() for run in runs)
    assert plan(tmp_path / "empty") == [] and prune(tmp_path / "empty")["removed"] == 0


def test_stale_hours_come_from_checked_config(tmp_path):
    assert application_sync_stale_hours() == 360  # matches the 14-day sync schedule
    config = tmp_path / "application.yaml"
    config.write_text("schema_version: 1\n")
    assert application_sync_stale_hours(config) == 48
    for bad in ("0", "9000", "true", "'fast'"):
        config.write_text(f"schema_version: 1\nsync_stale_hours: {bad}\n")
        with pytest.raises(ValueError, match="sync_stale_hours"):
            application_sync_stale_hours(config)
