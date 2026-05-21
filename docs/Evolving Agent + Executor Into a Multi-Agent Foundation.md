## Evolving Agent + Executor Into a Multi-Agent Foundation

Yes — and this is actually the right move. The existing `agent.py` and `executor.py` are already doing the right jobs, they just aren't **role-aware** yet. The goal here is to make them composable without rewriting them.

---

### What You Have Today

Looking at the project structure:

```
taskflow/
├── agent.py        ← the "brain" — talks to LLM, runs the loop
├── executor.py     ← the "hands" — runs code in the sandbox
├── queue.py        ← already handles batch/watch modes
├── llm.py          ← provider abstraction
```

The core loop today is essentially:

```
agent.py → calls llm.py → passes code to executor.py → loops on failure
```

That's **one role doing everything**. To scale up, you split the *identity* of who's calling that loop.

---

### The Refactor — Make Roles Explicit

The idea is to wrap the existing agent in a **role layer** without changing its internals:

```python
# New: taskflow/roles/base_agent.py
class BaseAgent:
    def __init__(self, role: str, llm, executor):
        self.role = role
        self.llm = llm
        self.executor = executor

    def run(self, task: dict) -> dict:
        raise NotImplementedError
```

Then each role is just a subclass with a different system prompt and output contract:

```python
# taskflow/roles/planner.py
class PlannerAgent(BaseAgent):
    """Receives intent + constraints, emits subtask manifest (JSON)"""
    role = "planner"

    def run(self, task: dict) -> dict:
        # Calls LLM with a planning-specific system prompt
        # Returns: { "subtasks": [...] }

# taskflow/roles/worker.py
class WorkerAgent(BaseAgent):
    """Receives one subtask, runs existing generate→execute→refine loop"""
    role = "worker"

    def run(self, task: dict) -> dict:
        # This IS the existing agent.py loop — barely changed
        # Returns: { "outputs": [...], "workspace": "..." }

# taskflow/roles/aggregator.py
class AggregatorAgent(BaseAgent):
    """Reads worker outputs, synthesizes final deliverable"""
    role = "aggregator"

    def run(self, task: dict) -> dict:
        # Calls LLM with all worker outputs as context
        # Returns: final output path
```

The **worker role is nearly free** — it's just the existing agent loop wrapped in a class. [^1]

---

### New Directory Structure

Minimal additions, nothing deleted:

```
taskflow/
├── agent.py              ← keep as-is (or becomes WorkerAgent internally)
├── executor.py           ← untouched
├── queue.py              ← untouched
├── llm.py                ← untouched
├── roles/                ← NEW
│   ├── __init__.py
│   ├── base_agent.py     ← shared interface
│   ├── planner.py        ← decompose intent → subtask manifest
│   ├── worker.py         ← wraps existing agent loop
│   └── aggregator.py     ← merge outputs → final result
├── orchestrator.py       ← NEW — wires roles together
└── schemas/              ← NEW
    ├── task_manifest.py  ← pydantic model for subtask schema
    └── intent.py         ← pydantic model for input intent
```

`pydantic` is already in the allowed library list, so the schema validation is free to use. [^1]

---

### The Orchestrator (The Glue)

This is the only genuinely new logic:

```python
# taskflow/orchestrator.py
class Orchestrator:
    def run(self, intent: IntentSchema):
        # 1. Planner decomposes intent
        manifest = PlannerAgent().run(intent)

        # 2. Workers execute each subtask (sequential first)
        results = []
        for subtask in manifest["subtasks"]:
            result = WorkerAgent().run(subtask)
            results.append(result)

        # 3. Aggregator synthesizes
        final = AggregatorAgent().run(results)
        return final
```

Sequential first — parallel comes in Phase 4 of the roadmap. [^2] This means you can test the whole pipeline end-to-end before adding `asyncio` complexity.

---

### What This Buys You Immediately

| Before | After |
| --- | --- |
| One agent does everything | Roles are separable and testable |
| Hard to add a planner | Planner is just another `BaseAgent` subclass |
| Batch mode runs same agent N times | Orchestrator routes different roles per phase |
| No schema on inputs | `pydantic` validates intent + manifest |

---

### Suggested First PR / Work Unit

Keep it tight — one thing at a time:

1. Create `roles/base_agent.py` with the interface
2. Move existing `agent.py` logic into `roles/worker.py` as a thin wrapper
3. Write `roles/planner.py` with a decomposition prompt (returns JSON manifest)
4. Write a minimal `orchestrator.py` that chains planner → single worker → print output
5. Confirm it runs end-to-end on a simple intent before touching aggregator or parallelism

That's a **shippable, testable unit** that doesn't break anything existing and directly advances Phase 1 and Phase 2 of the roadmap. [^2]

---

#### Sources
[^1]: [[TaskFlow — Next Phase Roadmap]]
[^2]: [[TaskFlow — Next Phase Roadmap]]