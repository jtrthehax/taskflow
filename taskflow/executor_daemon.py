#!/usr/bin/env python3
import json
import time
import subprocess
import re
from pathlib import Path

ROOT = Path("/data/workspace")

# ---------------------------------------------------------------------------
# Allowed and forbidden imports based on CAPABILITIES.md
# ---------------------------------------------------------------------------

ALLOWED_STDLIB = set([
    # Python standard library modules (partial list; Python will enforce the rest)
    "os", "sys", "json", "csv", "math", "re", "pathlib", "datetime",
    "itertools", "functools", "collections", "typing", "shutil", "tempfile",
    "subprocess", "threading", "time", "hashlib", "base64", "hmac", "uuid",
    "inspect", "ast", "sqlite3"
])

ALLOWED_EXT_LIBS = set([
    # Tier 1.5 — Safe extensions
    "jinja2",
    "markdown",
    "pyyaml",
    "yaml",
    "networkx",
    "graphviz",
    "pydantic",
])

FORBIDDEN_IMPORTS = set([
    # Never allowed
    "requests", "urllib", "socket", "boto3", "paramiko",
    "subprocess", "pexpect", "pty", "signal",
    "multiprocessing", "thread", "asyncio",
    "torch", "tensorflow", "sklearn",
    "pip", "setuptools",
])


def scan_imports(code: str):
    """
    Extract import statements and validate them against allowed/forbidden lists.
    Returns None if valid, or an error string if invalid.
    """
    imports = re.findall(r"^\s*(?:import|from)\s+([a-zA-Z0-9_\.]+)", code, re.MULTILINE)

    for module in imports:
        root = module.split(".")[0]

        if root in FORBIDDEN_IMPORTS:
            return f"Forbidden import detected: '{root}' is not allowed by TaskFlow policy."

        if root in ALLOWED_STDLIB:
            continue

        if root in ALLOWED_EXT_LIBS:
            continue

        # Anything else is disallowed unless explicitly opted-in
        return f"Import '{root}' is not allowed. Only standard library and Tier 1.5 libraries may be used."

    return None



def run_executor_loop():
    print("[executor] Watching for jobs...")

    while True:
        # Look for any executor_job.json in any task workspace
        for job_file in ROOT.rglob("executor_job.json"):
            try:
                job = json.loads(job_file.read_text())
                workspace = Path(job["workspace"])
                script = workspace / job["script"]

                print(f"[executor] Running {script}")

                # ------------------------------------------------------------------
                # Validate imports before execution
                # ------------------------------------------------------------------
                import_error = scan_imports(script.read_text())
                if import_error:
                    status = {
                        "state": "error",
                        "stdout": "",
                        "stderr": import_error,
                        "returncode": 1,
                        "iteration": job.get("iteration"),
                    }
                    status_file = workspace / "executor_status.json"
                    status_file.write_text(json.dumps(status, indent=2))
                    print(f"[executor] Rejected script due to import policy: {import_error}")
                    job_file.unlink()
                    continue

                # ------------------------------------------------------------------
                # Run the script and capture output
                # ------------------------------------------------------------------
                proc = subprocess.Popen(
                    ["python3", str(script)],
                    cwd=str(workspace),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                stdout, stderr = proc.communicate()

                # Determine success
                state = "done" if proc.returncode == 0 else "error"

                # Write executor_status.json
                status_file = workspace / "executor_status.json"
                status = {
                    "state": state,
                    "stdout": stdout,
                    "stderr": stderr,
                    "returncode": proc.returncode,
                    "iteration": job.get("iteration"),
                }
                status_file.write_text(json.dumps(status, indent=2))

                print(f"[executor] Wrote status: {state}")

                # Remove job file so it doesn't re-run
                job_file.unlink()

            except Exception as e:
                print(f"[executor] Error processing job: {e}")

        time.sleep(0.5)


def main():
    run_executor_loop()

if __name__ == "__main__":
    main()

