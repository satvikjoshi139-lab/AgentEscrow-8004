"""Tests for backend/app/checker.py (M2)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.checker import CheckerError, run_tests, verify_patch


@pytest.fixture
def sample_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    return repo


@pytest.fixture
def sample_test_suite(tmp_path: Path) -> Path:
    suite = tmp_path / "test_calc.py"
    suite.write_text(
        "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    return suite


def test_known_good_patch_passes(sample_repo: Path, sample_test_suite: Path, tmp_path: Path) -> None:
    patch = tmp_path / "good.patch"
    patch.write_text(
        "--- a/calc.py\n"
        "+++ b/calc.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n"
        "-    return a - b\n"
        "+    return a + b\n",
        encoding="utf-8",
    )
    res = verify_patch(
        str(patch),
        str(sample_test_suite),
        base_repo=str(sample_repo),
        test_cmd=[sys.executable, "-m", "pytest", "test_calc.py", "-q"],
    )
    assert res["passed"] is True
    assert res["error"] is None
    assert res["transcript_hash"].startswith("0x")


def test_known_bad_patch_fails(sample_repo: Path, sample_test_suite: Path, tmp_path: Path) -> None:
    patch = tmp_path / "bad.patch"
    patch.write_text(
        "--- a/calc.py\n"
        "+++ b/calc.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n"
        "-    return a - b\n"
        "+    return a * b\n",
        encoding="utf-8",
    )
    res = verify_patch(
        str(patch),
        str(sample_test_suite),
        base_repo=str(sample_repo),
        test_cmd=[sys.executable, "-m", "pytest", "test_calc.py", "-q"],
    )
    assert res["passed"] is False
    assert res["error"] == "tests_failed"


def test_empty_test_suite_raises(sample_repo: Path, tmp_path: Path) -> None:
    empty_suite = tmp_path / "test_empty.py"
    empty_suite.write_bytes(b"")
    patch = tmp_path / "noop.patch"
    patch.write_text("", encoding="utf-8")
    with pytest.raises(CheckerError, match="empty test suite"):
        verify_patch(str(patch), str(empty_suite), base_repo=str(sample_repo))


def test_timeout_raises(sample_repo: Path) -> None:
    res = run_tests(
        str(sample_repo),
        [sys.executable, "-c", "import time; time.sleep(5)"],
        timeout=1,
    )
    assert res["passed"] is False
    assert res["error"] == "timeout"


def test_reexecution_hash_stable(sample_repo: Path, sample_test_suite: Path, tmp_path: Path) -> None:
    patch = tmp_path / "good.patch"
    patch.write_text(
        "--- a/calc.py\n"
        "+++ b/calc.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n"
        "-    return a - b\n"
        "+    return a + b\n",
        encoding="utf-8",
    )
    r1 = verify_patch(
        str(patch),
        str(sample_test_suite),
        base_repo=str(sample_repo),
        test_cmd=[sys.executable, "-m", "pytest", "test_calc.py", "-q"],
    )
    r2 = verify_patch(
        str(patch),
        str(sample_test_suite),
        base_repo=str(sample_repo),
        test_cmd=[sys.executable, "-m", "pytest", "test_calc.py", "-q"],
    )
    assert r1["passed"] is True
    assert r1["transcript_hash"] == r2["transcript_hash"]


def test_no_env_leakage(sample_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "secret-groq-key-123")
    res = run_tests(
        str(sample_repo),
        [sys.executable, "-c", "import os, sys; sys.exit(1 if 'GROQ_API_KEY' in os.environ else 0)"],
    )
    assert res["passed"] is True


@pytest.mark.skipif(
    os.name == "nt",
    reason="Windows subprocess.run does not enforce OS-level network namespaces without AppContainer",
)
def test_no_network_in_sandbox(sample_repo: Path) -> None:
    res = run_tests(
        str(sample_repo),
        [
            sys.executable,
            "-c",
            "import socket; s=socket.socket(); s.settimeout(1); s.connect(('1.1.1.1', 53))",
        ],
    )
    assert res["passed"] is False


def test_patch_apply_failure_is_not_pass(sample_repo: Path, sample_test_suite: Path, tmp_path: Path) -> None:
    bad_patch = tmp_path / "corrupt.patch"
    bad_patch.write_text("not a valid git diff\n", encoding="utf-8")
    res = verify_patch(str(bad_patch), str(sample_test_suite), base_repo=str(sample_repo))
    assert res["passed"] is False
    assert res["error"] == "setup_failed"
