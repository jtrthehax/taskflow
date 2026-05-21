"""
Persistent agent loop for the new TaskFlow architecture.

The agent watches /data/workspace for new task files created by the user
(or by docker exec), processes them using TaskFlowAgent, and writes results
back to /data/outputs.
"""

import time
from pathlib import Path
from .agent import TaskFlowAgent
from .config import load_config

WORKSPACE = Path("/data/workspace")

def run_agent_loop():
    cfg = load_config("/app")
    agent = TaskFlowAgent(config=cfg)

    print("🧠 Agent loop started — watching for tasks...")
    WORKSPACE.mkdir(parents=True, exist_ok=True)

    while True:
        for task_file in WORKSPACE.glob("*.txt"):
            task_text = task_file.read_text().strip()
            print(f"\n📥 New task detected: {task_file.name}")
            print(f"   → {task_text[:80]}")

            result = agent.run(task_text)

            # Move processed file
            done_dir = WORKSPACE / "done"
            done_dir.mkdir(exist_ok=True)
            task_file.rename(done_dir / task_file.name)

        time.sleep(2)

if __name__ == "__main__":

    run_agent_loop()
