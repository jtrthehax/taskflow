"""
Clipboard Bridge — the zero-friction interface between Copilot and TaskFlow.

Instead of copy-pasting code from Copilot into files manually, this module
provides multiple ways to pipe content straight into the agent:

  1. Clipboard mode:  taskflow paste  (grabs clipboard → runs it)
  2. Stdin pipe:      echo "task" | taskflow run -
  3. File drop:       Save .txt to inbox/ → auto-processed
  4. HTTP endpoint:   POST to localhost → triggers task (for webhooks/shortcuts)
"""

import sys
import json
import http.server
import threading
from pathlib import Path
from typing import Optional

from .agent import TaskFlowAgent
from .config import load_config


def from_clipboard(config_dir: str = ".") -> None:
    """
    Grab the clipboard contents and run them as a task.
    Works on macOS (pbpaste), Linux (xclip), Windows (powershell).
    """
    import subprocess
    import platform

    system = platform.system()
    try:
        if system == "Darwin":
            content = subprocess.check_output(["pbpaste"], text=True)
        elif system == "Linux":
            try:
                content = subprocess.check_output(
                    ["xclip", "-selection", "clipboard", "-o"], text=True
                )
            except FileNotFoundError:
                content = subprocess.check_output(
                    ["xsel", "--clipboard", "--output"], text=True
                )
        elif system == "Windows":
            content = subprocess.check_output(
                ["powershell", "-command", "Get-Clipboard"], text=True
            )
        else:
            print(f"❌ Unsupported platform: {system}")
            return
    except Exception as e:
        print(f"❌ Could not read clipboard: {e}")
        return

    content = content.strip()
    if not content:
        print("❌ Clipboard is empty.")
        return

    print(f"📋 Got {len(content)} chars from clipboard")

    # Detect if it's code or a task description
    if _looks_like_code(content):
        print("   Detected: Code snippet — will execute directly")
        _run_code_directly(content, config_dir)
    else:
        print("   Detected: Task description — sending to agent")
        agent = TaskFlowAgent(config_dir=config_dir)
        agent.run(task=content)


def _looks_like_code(text: str) -> bool:
    """Heuristic: does this look like Python code?"""
    code_indicators = [
        "import ", "from ", "def ", "class ", "print(",
        "if __name__", "#!/", "    ", "return ", "for ", "while ",
    ]
    lines = text.split("\n")[:20]
    score = sum(1 for line in lines for ind in code_indicators if ind in line)
    return score >= 3


def _run_code_directly(code: str, config_dir: str = "."):
    """Execute code directly without going through the LLM."""
    from .executor import execute_code
    from .config import load_config

    config = load_config(config_dir)
    work_dir = Path(config["output"]["workspace_dir"]) / "clipboard_runs"

    result = execute_code(code=code, work_dir=str(work_dir), timeout=60)
    print(result.summary)

    if not result.success:
        print("\n🔄 Code failed — sending to agent for auto-fix...")
        agent = TaskFlowAgent(config_dir=config_dir)
        agent.run(
            task=f"Fix and improve this code:\n\n```python\n{code}\n```\n\nError: {result.stderr}",
        )


class WebhookServer:
    """
    Simple HTTP server that accepts tasks via POST.
    Enables Shortcuts/Automations to trigger TaskFlow.

    POST /task  {"task": "Build a ...", "context": "optional"}
    GET  /status
    """

    def __init__(self, port: int = 7749, config_dir: str = "."):
        self.port = port
        self.config_dir = config_dir
        self.agent = TaskFlowAgent(config_dir=config_dir)
        self._results = []

    def start(self):
        """Start the webhook server."""
        agent = self.agent
        results = self._results

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                if self.path != "/task":
                    self.send_error(404)
                    return

                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length).decode("utf-8")

                try:
                    data = json.loads(body)
                except json.JSONDecodeError:
                    # Plain text body = task description
                    data = {"task": body}

                task = data.get("task", "").strip()
                context = data.get("context", "")

                if not task:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b'{"error": "No task provided"}')
                    return

                # Run in background thread so we can respond immediately
                def run_task():
                    result = agent.run(task=task, context=context)
                    results.append(result.to_dict())

                thread = threading.Thread(target=run_task, daemon=True)
                thread.start()

                self.send_response(202)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "accepted", "task": task[:100]}).encode())

            def do_GET(self):
                if self.path == "/status":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({
                        "tasks_completed": len(results),
                        "last_result": results[-1] if results else None,
                    }).encode())
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(
                        b"<h2>TaskFlow Agent</h2>"
                        b"<p>POST /task to submit a task</p>"
                        b"<p>GET /status to check results</p>"
                    )

            def log_message(self, format, *args):
                pass

        print(f"\n🌐 TaskFlow webhook server running on http://localhost:{self.port}")
        print(f"   POST http://localhost:{self.port}/task")
        print(f"   GET  http://localhost:{self.port}/status")
        print(f"   Press Ctrl+C to stop.\n")

        server = http.server.HTTPServer(("0.0.0.0", self.port), Handler)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n👋 Server stopped.")
