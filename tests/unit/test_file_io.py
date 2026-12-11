"""Shared checksum, atomic replacement and lock behaviour."""

import ast
import hashlib
from pathlib import Path

import pytest

from ai_research_trends import file_io
from ai_research_trends.file_io import atomic_write_bytes, exclusive_lock, file_sha256

SOURCE = Path(__file__).resolve().parents[2] / "src/ai_research_trends"


def test_checksum_matches_hashlib_beyond_one_chunk(tmp_path):
    path = tmp_path / "data.bin"
    for content in (b"", b"x", b"ab" * (1024 * 1024)):
        path.write_bytes(content)
        assert file_sha256(path) == hashlib.sha256(content).hexdigest()


@pytest.mark.parametrize("step", ["os.fsync", "os.replace"])
def test_failed_write_keeps_the_old_file_and_leaves_nothing_behind(tmp_path, monkeypatch, step):
    path = tmp_path / "new folder" / "state.json"
    atomic_write_bytes(path, b"old")

    def fail(*_args):
        raise OSError("disk problem")
    monkeypatch.setattr(f"ai_research_trends.file_io.{step}", fail)
    with pytest.raises(OSError, match="disk problem"):
        atomic_write_bytes(path, b"new")
    monkeypatch.undo()
    assert path.read_bytes() == b"old" and list(path.parent.iterdir()) == [path]
    atomic_write_bytes(path, "mới\n".encode())
    assert path.read_text(encoding="utf-8") == "mới\n" and list(path.parent.iterdir()) == [path]


def test_lock_refuses_a_second_holder_and_is_reusable(tmp_path):
    lock = tmp_path / "folder" / ".lock"
    with exclusive_lock(lock, "busy"):
        with pytest.raises(RuntimeError, match="busy"):
            with exclusive_lock(lock, "busy"):
                pytest.fail("the lock was held twice")
    with pytest.raises(KeyError):
        with exclusive_lock(lock, "busy"):
            raise KeyError("an error inside releases the lock too")
    with exclusive_lock(lock, "busy"):
        pass


def test_streamed_checksum_is_defined_once():
    """The old import path must stay, because hash-locked scripts use it."""
    from ai_research_trends.preprocessing import validate_tables

    assert validate_tables.file_sha256 is file_io.file_sha256
    defined = [path.relative_to(SOURCE).as_posix() for path in SOURCE.rglob("*.py")
               for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
               if isinstance(node, ast.FunctionDef) and node.name.strip("_") in {"file_sha256", "sha256_file"}]
    assert defined == ["file_io.py"]
