"""
Sandboxed code executor — runs generated scripts safely with timeout.
"""

import os
import sys
import subprocess
import tempfile
import shutil
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExecutionResult:
    """Captures everything about a single execution attempt."""
    success: bool
    stdout: str = ""
    stderr: str = ""
    exit_code: int = -1
    duration_seconds: float = 0.0
    files_created: list = field(default_factory=list)
    script_path: str = ""
    iteration: int = 0

    @property
    def summary(self) -> str:
        status = "✅ SUCCESS" if self.success else "❌ FAILED"
        lines = [
            f"{status} (iteration {self.iteration}, {self.duration_seconds:.1f}s)",
        ]
        if self.stdout.strip():
            lines.append(f"  Output: {self.stdout.strip()[:500]}")
        if self.stderr.strip():
            lines.append(f"  Errors: {self.stderr.strip()[:500]}")
        if self.files_created:
            lines.append(f"  Files:  {', '.join(self.files_created)}")
        return "\n".join(lines)


def execute_code(
    code: str,
    work_dir: str,
    timeout: int = 60,
    iteration: int = 0,
    venv_python: Optional[str] = None,
) -> ExecutionResult:
    """
    Write code to a temp script and execute it in a subprocess.

    Args:
        code: Python source code to run.
        work_dir: Directory to execute in (files written here are captured).
        timeout: Max seconds before kill.
        iteration: Which attempt number this is.
        venv_python: Path to a virtualenv python binary (optional).

    Returns:
        ExecutionResult with stdout, stderr, created files, etc.
    """
    work_path = Path(work_dir)
    work_path.mkdir(parents=True, exist_ok=True)

    # Snapshot existing files so we can detect new ones
    existing_files = set()
    for f in work_path.rglob("*"):
        if f.is_file():
            existing_files.add(str(f.relative_to(work_path)))

    # Write the script
    script_name = f"_taskflow_run_{iteration}.py"
    script_path = work_path / script_name
    script_path.write_text(code, encoding="utf-8")

    # Choose Python binary
    python_bin = venv_python or sys.executable

    # Execute
    import time
    start = time.time()
    try:
        result = subprocess.run(
            [python_bin, script_name],
            cwd=str(work_path),
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        duration = time.time() - start
        success = result.returncode == 0

        # Detect new files
        new_files = []
        for f in work_path.rglob("*"):
            if f.is_file():
                rel = str(f.relative_to(work_path))
                if rel not in existing_files and not rel.startswith("_taskflow_run_"):
                    new_files.append(rel)

        return ExecutionResult(
            success=success,
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.returncode,
            duration_seconds=round(duration, 2),
            files_created=sorted(new_files),
            script_path=str(script_path),
            iteration=iteration,
        )

    except subprocess.TimeoutExpired:
        duration = time.time() - start
        return ExecutionResult(
            success=False,
            stderr=f"⏰ Execution timed out after {timeout} seconds",
            duration_seconds=round(duration, 2),
            script_path=str(script_path),
            iteration=iteration,
        )
    except Exception as e:
        duration = time.time() - start
        return ExecutionResult(
            success=False,
            stderr=f"💥 Execution error: {str(e)}",
            duration_seconds=round(duration, 2),
            script_path=str(script_path),
            iteration=iteration,
        )
