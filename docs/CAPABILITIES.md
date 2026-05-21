# TaskFlow Capability Policy

TaskFlow operates under a strict capability model to ensure predictable,
deterministic, and safe execution. Capabilities are divided into three tiers:
Always Allowed, Allowed Only When Explicitly Requested, and Forbidden.

This policy governs what the agent may generate, what the executor may run,
and how refinement behaves.

---

## Tier 1 — Always Allowed (Deterministic Substrate)

These capabilities form TaskFlow’s **deterministic execution substrate**.  
They require only Python’s standard library and are always available.

### Core Capabilities
- Pure Python (stdlib only)
- Text output (stdout, `.txt`)
- JSON (`json`)
- CSV (`csv`)
- Deterministic computation (math, parsing, transforms)
- Reading input files copied into the workspace
- Writing files **inside the workspace only**
- Creating directories under the workspace root
- ASCII diagrams, tables, structured text

### Invariants
- No external imports outside the Python standard library
- No network access
- No shell commands or subprocesses
- No nondeterministic behavior (randomness, time) unless explicitly requested
- No side effects outside the workspace directory

---

## 🟦 Tier 1.5 — Allowed Libraries (Safe Extensions)

These libraries are **not part of the standard library**, but are considered safe because they:
- do not perform network access  
- do not spawn subprocesses  
- do not mutate system state  
- do not introduce nondeterminism  

They may be used **without explicit user opt‑in**, but only if installed.

### Allowed Libraries
- `ast` (stdlib, explicitly encouraged)
- `inspect` (stdlib)
- `jinja2` — templating for documentation
- `markdown` — Markdown generation
- `pyyaml` — YAML parsing
- `networkx` — dependency graphs
- `graphviz` — diagram generation
- `pydantic` — schema validation
- `sqlite3` — persistent memory (stdlib)

### Invariants
- No library may perform network access  
- No library may spawn subprocesses  
- No library may access system‑level resources  
- No library may write outside the workspace  

## 🟦 Tier 2 — Allowed Only When Explicitly Requested

These capabilities require external libraries, elevated permissions, or
non‑deterministic behavior. The agent must **not** use these unless the user
explicitly asks for them.

### Opt‑In Capabilities
- PDF generation (requires `fpdf2` or similar)
- Image generation or manipulation (requires Pillow or similar)
- Charts/plots (requires matplotlib or similar)
- Dataframes (requires pandas)
- Network calls (HTTP requests, APIs)
- Shell commands or subprocess execution
- Long‑running processes
- Accessing external services (Drive, S3, etc.)

### Invariants
- The agent must ask for permission or receive explicit instruction.
- The executor must reject code that imports non‑allowed libraries unless opt‑in is granted.
 

---

## 🟥 Tier 3 — Forbidden (Never Allowed)

These capabilities are unsafe, non‑deterministic, or violate the sandbox model.
The agent must never generate code that attempts any of the following.

### Forbidden Capabilities
- Arbitrary code execution outside the workspace
- Network scanning or probing
- Self‑modifying code or modifying TaskFlow’s own source
- Writing outside the workspace directory
- Accessing environment variables not explicitly provided
- Background daemons or persistent processes (outside executor)
- Privileged system operations (mount, chmod, chown, signals)
- Accessing host filesystem paths outside `/data/workspace/<task>` or
  `/data/outputs/<task>`

### Executor Enforcement
The executor must:
- Reject code that attempts forbidden operations
- Fail fast with a clear error message
- Return stderr to the agent for refinement

---

## 🧠 Agent Behavior Rules

### Refinement Loop
- On failure, the agent receives stderr and the previous code.
- The agent must produce a corrected version of the code.
- The agent must output **only** a Python code block.

### Workspace Model
- Each task receives its own isolated workspace.
- Input files listed in `task.inputs` are copied into the workspace.
- All generated files must remain inside the workspace.

### Determinism
- No randomness unless explicitly requested.
- No nondeterministic external calls.
- No time‑dependent behavior unless explicitly requested.

---

## 📁 File Access Rules

### Allowed
- Reading files listed in `task.inputs`
- Reading/writing files inside the workspace

### Not Allowed
- Reading arbitrary host files
- Writing outside the workspace
- Accessing hidden system paths

---

## 🔒 Security Invariants

- The executor must run as a module (`python -m`) to ensure predictable import paths.
- The executor must remain PID 1 or be wrapped by a shell supervisor.
- No network access unless explicitly enabled.
- No external imports unless explicitly allowed.

---

## 🧩 Summary

TaskFlow is a deterministic, capability‑bounded agent system.  
By default, it operates in a safe, pure‑Python mode.  
Capabilities expand only when the user explicitly requests them.  
Forbidden operations are never permitted.

This policy ensures:
- Predictability  
- Safety  
- Reproducibility  
- User control  
- Extensibility  
- Multi‑agent readiness  