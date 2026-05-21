## Drafting Your Planning Note

Since the active note is empty, here's a suggested structure you could use for it. This becomes your **living roadmap** — something TaskFlow itself could eventually read as a task manifest.

---

Here's a draft you can paste directly into the note:

---

```markdown
# TaskFlow — Next Phase Roadmap

## North Star Goal
Be able to pass a high-level intent + constraints to TaskFlow and have it 
autonomously decompose, execute, and deliver a finished result — 
with no manual intervention beyond the initial prompt.

---

## Core Capabilities Needed

### 1. Planner / Project Manager Agent
- Accepts a raw intent string + optional constraints
- Decomposes into structured subtask manifest (JSON)
- Defines dependencies between subtasks (DAG)
- Assigns estimated scope/complexity per subtask

### 2. Worker Agent Pool
- Each worker receives one subtask from the manifest
- Runs existing generate → execute → refine loop
- Operates in isolated workspace
- Signals completion + emits output paths

### 3. Aggregator Agent
- Waits for all workers to complete
- Reads outputs from worker workspaces
- Synthesizes into final deliverable
- Writes to outputs/

### 4. Orchestration Layer
- Manages worker lifecycle
- Handles dependency ordering
- Retry logic for failed subtasks
- Replanning if subtask fails repeatedly

---

## Intent/Constraint Schema (Draft)

```yaml
task:
  intent: "Build a Python web scraper that extracts job listings"
  constraints:
    - "Use only standard library + requests"
    - "Output must be CSV"
    - "No login-required pages"
  output_format: "csv"
  max_subtasks: 4
  allow_replan: true
```

---

## Build Order (Sequential)

- [ ] Phase 1 — Planner: single agent that decomposes intent into subtask JSON
- [ ] Phase 2 — Sequential multi-agent: loop workers over subtasks (no parallelism yet)
- [ ] Phase 3 — Aggregator: merge prompt that synthesizes worker outputs
- [ ] Phase 4 — Parallelism: run workers concurrently via asyncio
- [ ] Phase 5 — Batch mode: accept a list of intents, queue and run all

---

## Batch Input Format (Target)

```yaml
batch:
  - intent: "Scrape job listings from Indeed"
    constraints: ["CSV output", "requests only"]
  - intent: "Summarize all CSV files in /data/input"
    constraints: ["Markdown output", "one summary per file"]
  - intent: "Generate a weekly report from task outputs"
    constraints: ["PDF-ready markdown", "executive summary at top"]
```

---

## Open Questions

- How does the planner handle ambiguous intent? (clarification loop vs. best guess)
- What's the retry/replan threshold before failing a task entirely?
- Should the aggregator be a fixed merge prompt or a dynamic synthesis agent?
- How do batched tasks share or isolate workspaces?

---

## Key Design Principles

- Intent should be human-writable, not technical
- Constraints are guardrails, not instructions
- The system should fail gracefully and explain why
- Each phase should be independently testable
```

---

### Why Structure It This Way

The **intent/constraints separation** is the key insight here. Intent is the *what*, constraints are the *how not to*. Keeping them separate means the planner has creative freedom within defined boundaries — which is exactly the kind of structured autonomy that makes batching reliable rather than chaotic.

The phased build order also means you can test and use each phase before the next one is built, so TaskFlow stays functional throughout development rather than being broken until everything is done.