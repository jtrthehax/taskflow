"""
CLI entry point — run with: python -m taskflow
"""

import sys
import argparse

from .config import load_config
from .agent import TaskFlowAgent
from .taskqueue import TaskQueue, watch_directory


def main():
    parser = argparse.ArgumentParser(
        prog="taskflow",
        description="TaskFlow — autonomous build-and-execute agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Examples:
  # Run a single task
  taskflow run "Build a Python web scraper for HN front page"

  # Run with pasted context (e.g., from Copilot)
  taskflow run "Build this app" --context design_spec.txt

  # Process a batch of tasks from YAML
  taskflow batch tasks.yaml

  # Watch a folder for new tasks (drop .txt files)
  taskflow watch ./inbox

  # Pipe Copilot output directly
  echo "Build a todo API with Flask" | taskflow run -

  # Use a specific provider/model
  TASKFLOW_PROVIDER=anthropic TASKFLOW_MODEL=claude-sonnet-4-20250514 taskflow run "..."
""",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # ── run ──────────────────────────────────────────────────
    run_parser = subparsers.add_parser("run", help="Run a single task")
    run_parser.add_argument(
        "task",
        help="Task description (or '-' to read from stdin)",
    )
    run_parser.add_argument(
        "--context", "-c",
        help="File containing extra context (paste from Copilot, etc.)",
        default=None,
    )
    run_parser.add_argument(
        "--config-dir",
        help="Directory containing config.yaml",
        default=".",
    )
    run_parser.add_argument(
        "--max-iter", "-n",
        help="Override max iterations",
        type=int,
        default=None,
    )

    # ── batch ────────────────────────────────────────────────
    batch_parser = subparsers.add_parser("batch", help="Run tasks from YAML file")
    batch_parser.add_argument("file", help="Path to tasks.yaml")
    batch_parser.add_argument("--config-dir", default=".")

    # ── watch ────────────────────────────────────────────────
    watch_parser = subparsers.add_parser("watch", help="Watch a folder for task files")
    watch_parser.add_argument("directory", help="Folder to watch")
    watch_parser.add_argument("--interval", type=int, default=5, help="Poll interval (seconds)")
    watch_parser.add_argument("--config-dir", default=".")

    # ── Parse ────────────────────────────────────────────────
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    if args.command == "run":
        # Read task from stdin if "-"
        task = args.task
        if task == "-":
            task = sys.stdin.read().strip()
            if not task:
                print("❌ No task provided via stdin.")
                sys.exit(1)

        # Load context file if provided
        context = ""
        if args.context:
            with open(args.context) as f:
                context = f.read()

        # Build config with overrides
        config = load_config(args.config_dir)
        if args.max_iter:
            config["agent"]["max_iterations"] = args.max_iter

        agent = TaskFlowAgent(config=config)
        result = agent.run(task=task, context=context)
        sys.exit(0 if result.success else 1)

    elif args.command == "batch":
        queue = TaskQueue(config_dir=args.config_dir)
        results = queue.run_from_yaml(args.file)
        failed = sum(1 for r in results if not r.success)
        sys.exit(failed)

    elif args.command == "watch":
        watch_directory(
            watch_dir=args.directory,
            poll_interval=args.interval,
            config_dir=args.config_dir,
        )


if __name__ == "__main__":
    main()
