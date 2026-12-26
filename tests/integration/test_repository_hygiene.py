"""The repository never tracks credentials or local environments."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_no_credentials_or_environment_files_tracked():
    import subprocess

    files = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    assert not any(
        name in {".env", ".env.save"}
        or name.startswith((".venv/", "venv/", "node_modules/", "site-packages/"))
        or name.endswith(".pyc")
        for name in files
    )
