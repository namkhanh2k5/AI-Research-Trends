"""The pre-start check names each problem of a broken clone and the fix."""

import shutil
import subprocess
from pathlib import Path

from ai_research_trends.web.paper_discovery import DEFAULT_WORKS
from ai_research_trends.web.setup_check import ROOT, check

CONFIG = (ROOT / "config/application.yaml").read_bytes()
POINTER = b"version https://git-lfs.github.com/spec/v1\noid sha256:0\nsize 1\n"


def checkout(root: Path) -> None:
    """A tiny Git checkout with one link and the three app files downloaded."""
    (root / "config").mkdir()
    (root / "config/application.yaml").write_bytes(CONFIG)
    (root / "config/target.yaml").write_text("x: 1\n")
    (root / "config/old_name.yaml").symlink_to("target.yaml")
    for path in ("models/topic_placement_v2/model.joblib", "data/artifacts/web/topic_explorer/paper_index.parquet",
                 str(DEFAULT_WORKS), "data/artifacts/web/paper_discovery/manifest.json"):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(b"real content")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)


def problems(root: Path) -> list[str]:
    return [message for passed, message in check(root) if not passed]


def test_a_good_checkout_is_ready(tmp_path):
    checkout(tmp_path)
    assert problems(tmp_path) == []


def test_broken_link_pointer_file_line_endings_and_missing_index_are_named(tmp_path):
    checkout(tmp_path)
    link = tmp_path / "config/old_name.yaml"
    link.unlink()
    link.write_text("target.yaml")  # what Windows Git writes when it cannot make links
    (tmp_path / "models/topic_placement_v2/model.joblib").write_bytes(POINTER)
    (tmp_path / "config/application.yaml").write_bytes(CONFIG.replace(b"\n", b"\r\n"))
    (tmp_path / "data/artifacts/web/paper_discovery/manifest.json").unlink()
    found = problems(tmp_path)
    assert len(found) == 4, found
    assert "broken: config/old_name.yaml" in found[0] and "not under /mnt/c" in found[0]
    assert 'git lfs pull --include="models/topic_placement_v2/model.joblib"' in found[1]
    assert "Windows line endings" in found[2]
    assert "openalex-paper-discovery build" in found[3]


def test_a_zip_download_is_reported(tmp_path):
    checkout(tmp_path)
    shutil.rmtree(tmp_path / ".git")
    assert any("ZIP download" in message for message in problems(tmp_path))
