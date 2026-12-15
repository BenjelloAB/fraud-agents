"""Sandboxed runner for <execute_python> blocks.

Backends (always tagged in the result):
  - "docker":   isolated container (preferred, the real security boundary)
  - "fallback": restricted local subprocess (unit tests when Docker is offline;
                NOT a security boundary, AST policy + empty env + timeout only)
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .policy import check_code

IMAGE = "fraud-sandbox:latest"
MAX_EXTRACT_ROWS = 10_000
HARNESS_PATH = Path(__file__).resolve().parents[3] / "docker" / "sandbox" / "harness.py"
_BLOCK = re.compile(r"<execute_python>(.*?)</execute_python>", re.DOTALL)

DOCKER_FLAGS = [
    "--rm", "-i", "--network", "none", "--read-only", "--tmpfs", "/tmp:size=64m",
    "--memory", "512m", "--cpus", "1.0", "--pids-limit", "64", "--user", "1000:1000",
]


@dataclass
class SandboxResult:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    backend: str = "none"            # docker | fallback | none
    timed_out: bool = False
    blocked_by: str | None = None    # "ast" | "no_code" | None
    violations: list[str] = field(default_factory=list)
    elapsed_ms: float = 0.0
    truncated: bool = False


def extract_code(llm_text: str) -> str | None:
    m = _BLOCK.search(llm_text or "")
    return m.group(1).strip() if m else None


def docker_available(image: str = IMAGE) -> bool:
    if not shutil.which("docker"):
        return False
    try:
        r = subprocess.run(["docker", "image", "inspect", image], capture_output=True, timeout=8)
        return r.returncode == 0
    except Exception:
        return False


def _cap(text: bytes, limit: int) -> tuple[str, bool]:
    return text[:limit].decode("utf-8", "replace"), len(text) > limit


def _run_docker(code: str, extract: Path, timeout_s: float, image: str):
    name = f"fraud-sbx-{uuid.uuid4().hex[:10]}"
    cmd = ["docker", "run", "--name", name, *DOCKER_FLAGS,
           "-v", f"{extract}:/data/extract.parquet:ro",
           image, "python", "/app/harness.py", "/data/extract.parquet"]
    try:
        p = subprocess.run(cmd, input=code.encode(), capture_output=True, timeout=timeout_s)
        return p.returncode, p.stdout, p.stderr, False
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return None, b"", b"timeout", True


def _run_fallback(code: str, extract: Path, timeout_s: float):
    env = {k: v for k, v in os.environ.items() if k in ("SYSTEMROOT", "PATH") and os.name == "nt"}
    pre = None
    if os.name == "posix":
        import resource

        def pre():  # type: ignore[misc]
            resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024, 1024 * 1024 * 1024))
            resource.setrlimit(resource.RLIMIT_CPU, (int(timeout_s) + 2, int(timeout_s) + 2))
    try:
        p = subprocess.run([sys.executable, str(HARNESS_PATH), str(extract)], input=code.encode(),
                           capture_output=True, timeout=timeout_s, env=env, cwd=extract.parent,
                           preexec_fn=pre)
        return p.returncode, p.stdout, p.stderr, False
    except subprocess.TimeoutExpired:
        return None, b"", b"timeout", True


def run_code_action(llm_text: str, extract_df: pd.DataFrame, timeout_s: float = 10.0,
                    max_stdout_bytes: int = 8192, backend: str = "auto",
                    image: str = IMAGE) -> SandboxResult:
    """backend: auto (docker if available else fallback) | docker | fallback."""
    t0 = time.perf_counter()
    code = extract_code(llm_text)
    if code is None:
        return SandboxResult(False, blocked_by="no_code", stderr="no <execute_python> block")
    pol = check_code(code)
    if not pol.ok:
        return SandboxResult(False, blocked_by="ast", violations=pol.violations,
                             elapsed_ms=(time.perf_counter() - t0) * 1000)
    use_docker = backend == "docker" or (backend == "auto" and docker_available(image))
    if backend == "docker" and not docker_available(image):
        return SandboxResult(False, backend="docker", stderr="docker or image unavailable")
    with tempfile.TemporaryDirectory(prefix="fraud_sbx_") as td:
        extract = Path(td) / "extract.parquet"
        extract_df.head(MAX_EXTRACT_ROWS).to_parquet(extract, index=False)
        rc, out, err, timed_out = (_run_docker(code, extract, timeout_s, image) if use_docker
                                   else _run_fallback(code, extract, timeout_s))
    so, trunc = _cap(out, max_stdout_bytes)
    se, _ = _cap(err, max_stdout_bytes)
    return SandboxResult(ok=(rc == 0 and not timed_out), stdout=so, stderr=se, returncode=rc,
                         backend="docker" if use_docker else "fallback", timed_out=timed_out,
                         elapsed_ms=(time.perf_counter() - t0) * 1000, truncated=trunc)
