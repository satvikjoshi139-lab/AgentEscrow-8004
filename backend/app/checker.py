"""Deterministic sandboxed code-bounty test runner (J = 1 verification path)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    from eth_hash.auto import keccak as _keccak256
except ImportError:  # pragma: no cover
    import hashlib

    def _keccak256(data: bytes) -> bytes:
        return hashlib.sha3_256(data).digest()


class CheckerError(Exception):
    """Raised on sandbox violation, empty test suite, or invalid configuration."""


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_TIMING_LINE_RE = re.compile(r"^\s*(Finished in|Completed in|took|elapsed).*$", re.IGNORECASE)
_INLINE_TIMING_RE = re.compile(r"\s+in\s+\d+(?:\.\d+)?s\b")
_TMP_PATH_RE = re.compile(r"(/tmp/[a-zA-Z0-9_]+|/var/folders/[^\s]+)")

_SENSITIVE_PREFIXES = ("GROQ_", "PRIVATE_", "RPC_")


def _minimal_env() -> dict[str, str]:
    """Build a minimal environment with no secret or operator keys."""
    env: dict[str, str] = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", os.environ.get("USERPROFILE", "")),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
    }
    # On Windows, Python/git subprocesses may require SYSTEMROOT/TEMP/TMP/APPDATA/USERPROFILE to start and find user site-packages.
    for win_key in ("SYSTEMROOT", "TEMP", "TMP", "APPDATA", "USERPROFILE"):
        if win_key in os.environ:
            env[win_key] = os.environ[win_key]
    return {
        k: v
        for k, v in env.items()
        if not any(k.startswith(prefix) for prefix in _SENSITIVE_PREFIXES)
    }


def normalize_transcript(stdout: str, stderr: str) -> str:
    """Normalize stdout + stderr for deterministic keccak256 hashing."""
    combined = f"--- STDOUT ---\n{stdout}\n--- STDERR ---\n{stderr}"
    combined = _ANSI_RE.sub("", combined)
    combined = combined.replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    for raw_line in combined.split("\n"):
        line = raw_line.rstrip()
        if _TIMING_LINE_RE.match(line):
            continue
        line = _INLINE_TIMING_RE.sub("", line)
        line = _TMP_PATH_RE.sub("<TMP>", line)
        lines.append(line)
    return "\n".join(lines).strip()


def hash_transcript(transcript: str) -> str:
    """Return 0x-prefixed keccak256 hash of normalized transcript."""
    return "0x" + _keccak256(transcript.encode("utf-8")).hex()


def run_tests(repo_path: str, test_cmd: list[str], timeout: int = 300) -> dict[str, Any]:
    """Run test_cmd in a sandboxed temp copy of repo_path with minimal env and timeout.

    Network isolation note:
    - Linux/macOS: test runner executes with no network calls; CI can wrap with unshare -n.
    - Windows: subprocess.run cannot enforce OS-level network namespaces without elevated
      containers/AppContainer; this limitation is documented in PROGRESS.md.
    """
    if not test_cmd or not isinstance(test_cmd, list):
        raise CheckerError("test_cmd must be a non-empty list")

    src = Path(repo_path)
    if not src.exists():
        raise CheckerError(f"repo_path does not exist: {repo_path}")

    tmpdir = tempfile.mkdtemp(prefix="checker_")
    start = time.monotonic()
    try:
        workdir = Path(tmpdir) / "repo"
        shutil.copytree(src, workdir, dirs_exist_ok=True)
        try:
            proc = subprocess.run(
                test_cmd,
                cwd=str(workdir),
                env=_minimal_env(),
                shell=False,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            duration_ms = int((time.monotonic() - start) * 1000)
            transcript = normalize_transcript(proc.stdout or "", proc.stderr or "")
            return {
                "passed": proc.returncode == 0,
                "transcript": transcript,
                "transcript_hash": hash_transcript(transcript),
                "exit_code": proc.returncode,
                "duration_ms": duration_ms,
                "error": None if proc.returncode == 0 else "tests_failed",
            }
        except subprocess.TimeoutExpired as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            transcript = normalize_transcript(out, err)
            return {
                "passed": False,
                "transcript": transcript,
                "transcript_hash": hash_transcript(transcript),
                "exit_code": -1,
                "duration_ms": duration_ms,
                "error": "timeout",
            }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def verify_patch(
    patch_file: str,
    test_suite_file: str,
    base_repo: str | None = None,
    test_cmd: list[str] | None = None,
    timeout: int = 300,
) -> dict[str, Any]:
    """Apply patch_file to a fresh temp copy, copy test_suite_file, and run tests."""
    suite_path = Path(test_suite_file)
    if not suite_path.exists() or suite_path.stat().st_size == 0:
        raise CheckerError("empty test suite")

    patch_path = Path(patch_file)
    if not patch_path.exists():
        raise CheckerError(f"patch_file does not exist: {patch_file}")

    tmpdir = tempfile.mkdtemp(prefix="checker_patch_")
    start = time.monotonic()
    try:
        workdir = Path(tmpdir) / "repo"
        if base_repo:
            shutil.copytree(base_repo, workdir, dirs_exist_ok=True)
        else:
            workdir.mkdir(parents=True, exist_ok=True)

        shutil.copy2(suite_path, workdir / suite_path.name)

        apply_proc = subprocess.run(
            ["git", "apply", str(patch_path.resolve())],
            cwd=str(workdir),
            env=_minimal_env(),
            shell=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if apply_proc.returncode != 0:
            duration_ms = int((time.monotonic() - start) * 1000)
            transcript = normalize_transcript(apply_proc.stdout or "", apply_proc.stderr or "")
            return {
                "passed": False,
                "transcript": transcript,
                "transcript_hash": hash_transcript(transcript),
                "exit_code": apply_proc.returncode,
                "duration_ms": duration_ms,
                "error": "setup_failed",
            }

        cmd = test_cmd or ["python", "-m", "pytest", suite_path.name, "-q"]
        return run_tests(str(workdir), cmd, timeout=timeout)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
