"""
Core agent loop — the brain of TaskFlow.

Flow:
  1. Accept a task description
  2. Ask the LLM to generate code
  3. Execute the code in a sandboxed subprocess
  4. If it fails → feed error back to LLM → iterate
  5. If it succeeds → collect outputs → optionally upload to Drive
"""

import os
import json
import shutil
import ast
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional, List

from .config import load_config
from .llm import generate, extract_code
from .executor import execute_code, ExecutionResult
from .drive_sync import DriveSync


# ------------------------------------------------------------
# Standalone helper: copy input files into the task workspace
# ------------------------------------------------------------
def copy_inputs(input_paths, workspace):
    for path in input_paths:
        src = Path(path)
        dest = workspace / src
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)


@dataclass
class TaskResult:
    """Final result of a task run."""
    task: str
    success: bool
    iterations: int
    total_seconds: float
    output_dir: str
    files_produced: List[str] = field(default_factory=list)
    drive_links: List[dict] = field(default_factory=list)
    history: List[dict] = field(default_factory=list)
    final_stdout: str = ""
    final_stderr: str = ""

    def to_dict(self) -> dict:
        return {
            "task": self.task,
            "success": self.success,
            "iterations": self.iterations,
            "total_seconds": self.total_seconds,
            "files_produced": self.files_produced,
            "drive_links": self.drive_links,
            "final_stdout": self.final_stdout[:2000],
            "final_stderr": self.final_stderr[:2000],
        }


class TaskFlowAgent:
    """The autonomous build-execute-iterate agent."""

    def __init__(self, config: Optional[dict] = None, config_dir: str = "."):
        self.config = config or load_config(config_dir)
        self._validate_config()

    def _validate_config(self):
        """Ensure minimum viable config."""
        key = self.config["llm"].get("api_key", "")
        provider = self.config["llm"]["provider"]
        if provider != "ollama" and (not key or key == "YOUR_API_KEY_HERE"):
            raise ValueError(
                f"No API key configured for '{provider}'.\n"
                f"Set it in config.local.yaml or env var TASKFLOW_API_KEY."
            )

    def run(self, task: str, context: str = "") -> TaskResult:
        """
        Execute a task end-to-end with automatic iteration.
        """
        cfg = self.config
        agent_cfg = cfg["agent"]
        max_iter = agent_cfg["max_iterations"]
        timeout = agent_cfg["timeout_seconds"]
        auto_refine = agent_cfg["auto_refine"]

        # ------------------------------------------------------------
        # Create per-task workspace
        # ------------------------------------------------------------
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        task_slug = _slugify(task)[:40]
        task_dir_name = f"{timestamp}_{task_slug}"

        workspace = Path(cfg["output"]["workspace_dir"]) / task_dir_name
        output_dir = Path(cfg["output"]["local_dir"]) / task_dir_name
        workspace.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)

        # ------------------------------------------------------------
        # Copy input files into the workspace (NEW)
        # ------------------------------------------------------------
        copy_inputs(cfg["task"].get("inputs", []), workspace)

        # ------------------------------------------------------------
        # Build initial prompt
        # ------------------------------------------------------------
        full_prompt = task
        if context:
            full_prompt = (
                f"TASK: {task}\n\n"
                f"CONTEXT / REFERENCE MATERIAL:\n{context}"
            )

        print(f"\n{'='*60}")
        print(f"🚀 TaskFlow Agent — Starting")
        print(f"{'='*60}")
        print(f"📋 Task: {task[:100]}")
        print(f"📁 Workspace: {workspace}")
        print(f"🔄 Max iterations: {max_iter}")
        print(f"{'='*60}\n")

        conversation_history = []
        all_results: List[ExecutionResult] = []
        import time
        total_start = time.time()
        last_code = None

        # ------------------------------------------------------------
        # Iterative refinement loop
        # ------------------------------------------------------------
        for iteration in range(1, max_iter + 1):
            print(f"\n── Iteration {iteration}/{max_iter} {'─'*40}")

            # Step 1: Generate code
            print("  🤖 Generating code...")
            try:
                if iteration == 1 or last_code is None:
                    # No previous code to refine — restart from the original task
                    prompt = full_prompt
                else:
                    prompt = (
                        "The previous attempt FAILED.\n\n"
                        f"ORIGINAL TASK:\n{task}\n\n"
                        "PREVIOUS CODE:\n```python\n"
                        f"{last_code}\n"
                        "```\n\n"
                        f"ERROR OUTPUT:\n{result.stderr}\n\n"
                        f"STDOUT:\n{result.stdout}\n\n"
                        "Fix the script so it complies with:\n"
                        "- TaskFlow capability policy\n"
                        "- workspace rules (read inputs only, write inside workspace only)\n"
                        "- deterministic execution\n"
                        "- allowed imports only (Tier 1 + Tier 1.5)\n\n"
                        "If the error is due to a forbidden import, remove or replace it.\n\n"
                        "Output ONLY a ```python``` block containing the full corrected script."
                    )

                response = generate(prompt, cfg, conversation_history)
                print("\n----- RAW LLM RESPONSE START -----")
                print(response)
                print("----- RAW LLM RESPONSE END -----\n")

                code = extract_code(response)
                if not code or not code.strip():
                    code = (
                        "raise RuntimeError("
                        "'LLM did not return a valid Python code block.')"
                    )

                
                try:
                    ast.parse(code)
                except SyntaxError as e:
                    result = ExecutionResult(
                        success=False,
                        stderr=f"SyntaxError before execution: {e}",
                        iteration=iteration
                    )
                    all_results.append(result)
                    continue

                
                last_code = code

                conversation_history.append({"role": "user", "content": prompt})
                conversation_history.append({"role": "assistant", "content": response})
                # Keep only the last N turns to prevent context bloat
                max_history_turns = 2
                conversation_history = conversation_history[-(max_history_turns * 2):]

            except Exception as e:
                print(f"  ❌ LLM call failed: {e}")
                break

           # Save iteration code into the workspace (NOT output_dir)
            iter_file = workspace / f"iteration_{iteration}.py"
            iter_file.write_text(code, encoding="utf-8")

            # Optionally also save a copy to output_dir if you want history
            if cfg["output"]["keep_iterations"]:
                history_file = output_dir / f"iteration_{iteration}.py"
                history_file.write_text(code, encoding="utf-8")


            # Step 2: Submit job to executor
            print("  ⚡ Submitting job to executor...")
            job_file = workspace / "executor_job.json"
            job = {
                "script": f"iteration_{iteration}.py",
                "workspace": str(workspace),
                "iteration": iteration,
            }
            job_file.write_text(json.dumps(job), encoding="utf-8")

            # Step 3: Wait for executor
            print("  ⏳ Waiting for executor...")
            status_file = workspace / "executor_status.json"

            while True:
                if status_file.exists():
                    status = json.loads(status_file.read_text())
                    if status.get("state") in ("done", "error") and status.get("iteration") == iteration:
                        break
                time.sleep(0.5)

            # Step 4: Load executor result
            result = ExecutionResult(
                success=status.get("state") == "done",
                stdout=status.get("stdout", ""),
                stderr=status.get("stderr", ""),
                iteration=iteration,
            )
            all_results.append(result)

            print(f"  Executor finished with state: {status.get('state')}")

            if result.success:
                print(f"\n  ✅ Task completed successfully on iteration {iteration}!")
                break
            elif not auto_refine:
                print(f"\n  ❌ Failed. Auto-refine is disabled.")
                break
            else:
                print(f"  🔄 Auto-refining...")

        # ------------------------------------------------------------
        # Finalization
        # ------------------------------------------------------------
        total_time = round(time.time() - total_start, 2)
        final = all_results[-1] if all_results else None

        produced_files = []
        if final and final.success:
            for f in workspace.rglob("*"):
                if f.is_file() and not f.name.startswith("_taskflow_run_"):
                    dest = output_dir / f.relative_to(workspace)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dest)
                    produced_files.append(str(f.relative_to(workspace)))

        manifest = {
            "task": task,
            "context": context[:500] if context else "",
            "success": bool(final and final.success),
            "iterations": len(all_results),
            "total_seconds": total_time,
            "files": produced_files,
            "timestamp": timestamp,
            "config": {
                "provider": cfg["llm"]["provider"],
                "model": cfg["llm"]["model"],
            },
        }
        (output_dir / "_taskflow_manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )

        drive_links = []
        if cfg["google_drive"]["enabled"] and final and final.success:
            print(f"\n  ☁️  Uploading to Google Drive...")
            try:
                drive = DriveSync(
                    credentials_file=cfg["google_drive"]["credentials_file"],
                    folder_name=cfg["google_drive"]["folder_name"],
                )
                drive_links = drive.upload_directory(
                    str(output_dir),
                    allowed_outputs=["docs/TASKFLOW_DESIGN.md"]
                )

            except Exception as e:
                print(f"  ⚠️  Drive upload failed: {e}")

        task_result = TaskResult(
            task=task,
            success=bool(final and final.success),
            iterations=len(all_results),
            total_seconds=total_time,
            output_dir=str(output_dir),
            files_produced=produced_files,
            drive_links=drive_links,
            final_stdout=final.stdout if final else "",
            final_stderr=final.stderr if final else "",
        )

        print(f"\n{'='*60}")
        print(f"📊 FINAL REPORT")
        print(f"{'='*60}")
        print(f"  Status:     {'✅ SUCCESS' if task_result.success else '❌ FAILED'}")
        print(f"  Iterations: {task_result.iterations}")
        print(f"  Time:       {task_result.total_seconds}s")
        print(f"  Output:     {task_result.output_dir}")
        if task_result.files_produced:
            print(f"  Files:      {', '.join(task_result.files_produced)}")
        if task_result.drive_links:
            print(f"  Drive:      {len(task_result.drive_links)} files uploaded")
        print(f"{'='*60}\n")

        return task_result


def _slugify(text: str) -> str:
    """Convert text to a safe directory name."""
    import re
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[\s_]+', '_', text)
    return text.strip('_')
