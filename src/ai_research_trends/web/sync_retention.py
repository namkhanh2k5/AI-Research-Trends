"""Prune superseded application-sync snapshots; keep evidence and recovery state.

Every completed daily sync run stores a full cumulative Parquet snapshot and a
rebuilt TF-IDF index, so without pruning, storage grows with the square of the
collection size. This removes only those two derived artifacts from completed
runs that are not among the newest ``keep`` completed runs. It never removes:

- the snapshot or index that ``state.json`` (the active app state) points to;
- anything a protected run's manifest points to;
- raw API pages, manifests and checkpoints, i.e. the collection evidence;
- any incomplete run, which may still be resumed.

Dry run by default. The sync lock is held while deleting, so pruning never
races with a running sync.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from ai_research_trends.web.sync import DEFAULT_ROOT

PRUNABLE = ("application_works.parquet", "index")


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _overlaps(target: Path, protected: set[Path]) -> bool:
    return any(target == path or target in path.parents or path in target.parents
               for path in protected)


def plan(root: Path, keep: int = 2) -> list[Path]:
    """Return the derived artifacts that may be deleted, oldest runs first."""
    if keep < 2:
        raise ValueError("keep must be at least 2: the active run and one recovery state")
    state_path = root / "state.json"
    if not state_path.exists():
        return []  # Nothing is published yet, so there is nothing superseded.
    state = json.loads(state_path.read_text())
    if state.get("status") != "complete":
        raise ValueError("Active sync state is not complete; refusing to prune")
    complete = []
    for manifest_path in sorted((root / "runs").glob("sync_*/manifest.json")):
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("status") == "complete":
            complete.append((manifest_path.parent, manifest))
    if state.get("run_id") not in {run.name for run, _ in complete}:
        raise ValueError("Active sync run is missing or incomplete; refusing to prune")
    newest = complete[-keep:]
    protected = {Path(state["application_works"]).resolve(), Path(state["index"]).resolve()}
    for run, manifest in newest:
        protected.add((run / "application_works.parquet").resolve())
        if manifest.get("index"):
            protected.add(Path(manifest["index"]).resolve())
    keep_names = {run.name for run, _ in newest} | {state["run_id"]}
    targets = []
    for run, _ in complete:
        if run.name in keep_names:
            continue
        for name in PRUNABLE:
            path = run / name
            if path.exists() and not _overlaps(path.resolve(), protected):
                targets.append(path)
    return targets


def prune(root: Path, keep: int = 2, *, execute: bool = False) -> dict:
    root = root.resolve()
    if not root.exists():
        return {"execute": execute, "removed": 0, "bytes": 0}
    with (root / ".sync.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("A sync is running; retry pruning later") from exc
        targets = plan(root, keep)
        sizes = {path: _size(path) for path in targets}
        summary = {"execute": execute, "keep": keep, "removed": len(targets),
                   "bytes": sum(sizes.values()),
                   "runs": sorted({path.parent.name for path in targets})}
        if not execute or not targets:
            return summary
        for path in targets:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        entry = {"pruned_at_utc": datetime.now(timezone.utc).isoformat(), "keep": keep,
                 "removed": [{"path": str(path.relative_to(root)), "bytes": sizes[path]}
                             for path in targets]}
        with (root / "retention_log.jsonl").open("a") as log:
            log.write(json.dumps(entry) + "\n")
        return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--keep", type=int, default=2,
                        help="Newest completed runs whose snapshot and index are kept (minimum 2)")
    parser.add_argument("--execute", action="store_true", help="Delete; default only reports")
    args = parser.parse_args(argv)
    print(json.dumps(prune(args.root, args.keep, execute=args.execute)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
