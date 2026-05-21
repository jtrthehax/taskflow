"""
Task queue — batch-process multiple tasks from a file or directory.

Supports:
  - YAML task files (tasks.yaml)
  - A watched directory (drop .txt files to auto-process)
  - Inline task lists
"""

import os
import yaml
import json
import time
from pathlib import Path
from datetime import datetime
from typing import List, Optional

from .agent import TaskFlowAgent, TaskResult


def load_tasks_from_yaml(yaml_path: str) -> List[dict]:
    """
    Load tasks from a YAML file.

    Expected format:
    ```yaml
    tasks:
      - name: "Build a REST API"
        description: "Create a Flask REST API with CRUD for a todo list"
        context: ""  # optional
      - name: "Data dashboard"
        description: "Build an HTML dashboard showing sample sales data"
    ```
    """
    with open(yaml_path) as f:
        data = yaml.safe_load(f)

    tasks = data.get("tasks", [])
    if not tasks:
        raise ValueError(f"No tasks found in {yaml_path}")

    normalized = []
    for t in tasks:
        if isinstance(t, str):
            normalized.append({"name": t, "description": t, "context": ""})
        elif isinstance(t, dict):
            normalized.append({
                "name": t.get("name", t.get("description", "unnamed")[:50]),
                "description": t.get("description", t.get("name", "")),
                "context": t.get("context", ""),
            })
    return normalized


def load_tasks_from_directory(dir_path: str) -> List[dict]:
    """Load tasks from .txt files in a directory (one task per file)."""
    tasks = []
    dir_path = Path(dir_path)

    for f in sorted(dir_path.glob("*.txt")):
        content = f.read_text(encoding="utf-8").strip()
        if content:
            tasks.append({
                "name": f.stem,
                "description": content,
                "context": "",
            })
    return tasks


class TaskQueue:
    """Process multiple tasks sequentially with reporting."""

    def __init__(self, agent: Optional[TaskFlowAgent] = None, config_dir: str = "."):
        self.agent = agent or TaskFlowAgent(config_dir=config_dir)
        self.results: List[TaskResult] = []

    def add_and_run(self, tasks: List[dict]) -> List[TaskResult]:
        """
        Run a list of tasks sequentially.

        Args:
            tasks: List of dicts with 'name', 'description', 'context' keys.

        Returns:
            List of TaskResult objects.
        """
        total = len(tasks)
        print(f"\n{'='*60}")
        print(f"📦 TaskFlow Queue — {total} task(s)")
        print(f"{'='*60}\n")

        for i, task in enumerate(tasks, 1):
            print(f"\n┌─ Task {i}/{total}: {task['name']}")
            print(f"└─ {task['description'][:80]}")

            try:
                result = self.agent.run(
                    task=task["description"],
                    context=task.get("context", ""),
                )
                self.results.append(result)
            except Exception as e:
                print(f"  💥 Task crashed: {e}")
                self.results.append(TaskResult(
                    task=task["description"],
                    success=False,
                    iterations=0,
                    total_seconds=0,
                    output_dir="",
                    final_stderr=str(e),
                ))

        self._print_summary()
        return self.results

    def run_from_yaml(self, yaml_path: str) -> List[TaskResult]:
        """Load and run tasks from a YAML file."""
        tasks = load_tasks_from_yaml(yaml_path)
        return self.add_and_run(tasks)

    def run_from_directory(self, dir_path: str) -> List[TaskResult]:
        """Load and run tasks from .txt files in a directory."""
        tasks = load_tasks_from_directory(dir_path)
        return self.add_and_run(tasks)

    def _print_summary(self):
        """Print a summary of all task results."""
        print(f"\n{'='*60}")
        print(f"📊 QUEUE SUMMARY")
        print(f"{'='*60}")

        succeeded = sum(1 for r in self.results if r.success)
        failed = len(self.results) - succeeded

        for i, r in enumerate(self.results, 1):
            status = "✅" if r.success else "❌"
            print(f"  {status} Task {i}: {r.task[:60]}  ({r.iterations} iter, {r.total_seconds}s)")

        print(f"\n  Total: {succeeded} succeeded, {failed} failed")
        print(f"{'='*60}\n")


def watch_directory(
    watch_dir: str,
    agent: Optional[TaskFlowAgent] = None,
    poll_interval: int = 5,
    config_dir: str = ".",
):
    """
    Watch a directory for new .txt task files and process them automatically.
    Processed files are moved to a 'done/' subfolder.

    Args:
        watch_dir: Directory to watch for new .txt files.
        agent: Optional pre-configured agent.
        poll_interval: Seconds between directory checks.
        config_dir: Config directory path.
    """
    agent = agent or TaskFlowAgent(config_dir=config_dir)
    watch_path = Path(watch_dir)
    done_path = watch_path / "done"
    watch_path.mkdir(parents=True, exist_ok=True)
    done_path.mkdir(exist_ok=True)

    print(f"\n👁️  Watching {watch_path} for new tasks...")
    print(f"   Drop .txt files here to auto-process them.")
    print(f"   Press Ctrl+C to stop.\n")

    seen = set()
    try:
        while True:
            for f in sorted(watch_path.glob("*.txt")):
                if f.name in seen:
                    continue

                content = f.read_text(encoding="utf-8").strip()
                if not content:
                    continue

                seen.add(f.name)
                print(f"\n📥 New task detected: {f.name}")

                try:
                    result = agent.run(task=content)

                    # Move processed file
                    dest = done_path / f.name
                    f.rename(dest)
                    print(f"  📂 Moved to done/")

                except Exception as e:
                    print(f"  💥 Task failed: {e}")

            time.sleep(poll_interval)

    except KeyboardInterrupt:
        print(f"\n\n👋 Watcher stopped.")
