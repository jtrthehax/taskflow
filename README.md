# TaskFlow Agent 🚀

![Docker](https://img.shields.io/badge/docker-ready-blue)
![LLM](https://img.shields.io/badge/LLM-OpenAI%20%7C%20Anthropic%20%7C%20Ollama-purple)
![License](https://img.shields.io/badge/license-MIT-green)

**Autonomous build-and-execute agent — zero copy-paste.**

TaskFlow takes task descriptions and automatically generates code, executes it 
in an isolated sandbox, fixes errors, and iterates until it works. Then it saves 
the finished output locally or to Google Drive.

```
You describe it → TaskFlow builds it → TaskFlow runs it → TaskFlow fixes it → Done.
```

---


---

## Quick Start

### 1. Clone and configure

```bash
git clone https://github.com/yourname/taskflow.git
cd taskflow
cp .env.example .env
# Edit .env with your API key and preferred provider
### 2. Add your API key

```bash
# Option A: Environment variable (easiest)
export TASKFLOW_API_KEY="sk-your-key-here"

# Option B: Config file (persistent)
cp config.yaml config.local.yaml
# Edit config.local.yaml and set your API key
```

### 2. Build and run

```bash
docker-compose up -d --build
```

### 3. Send your first task

```bash
curl -X POST http://localhost:7749/task \
  -H "Content-Type: application/json" \
  -d '{"task": "Build a Python script that generates a QR code for https://example.com"}'
```

TaskFlow will generate the code, execute it in a sandboxed container, and if  
anything breaks, auto-fixes and retries up to 10 times. Finished output lands  
in your `outputs/` folder.

---

## How to Send Tasks

### Drop a file in the inbox

Save a `.txt` file containing your task description into the `inbox/` folder.  
TaskFlow picks it up automatically and moves it to `inbox/done/` when complete.

### HTTP webhook

```bash
# Submit a task
curl -X POST http://localhost:7749/task \
  -H "Content-Type: application/json" \
  -d '{"task": "Create an HTML portfolio page with a dark theme"}'

# Check status
curl http://localhost:7749/status
```

### With context

```bash
# Save a design spec to a file, then reference it:
curl -X POST http://localhost:7749/task \
  -H "Content-Type: application/json" \
  -d '{"task": "Build this app", "context_file": "/data/inbox/spec.txt"}'
```

---

## Configuration

Copy `.env.example` to `.env` and fill in your values:

```bash
# Required
TASKFLOW_API_KEY=your-api-key-here

# Provider settings
TASKFLOW_PROVIDER=openai        # openai | anthropic | gemini | openrouter | ollama
TASKFLOW_MODEL=gpt-4o
TASKFLOW_MODE=both              # inbox | webhook | both

# Port
HOST_PORT=7749

# Volume paths (defaults to local ./data — override for custom setups)
# TASKFLOW_DATA=/your/custom/path
```

For persistent config overrides (API base URLs, advanced agent settings),  
copy `config.yaml` to `config/config.local.yaml` — it's gitignored and takes  
precedence over defaults.

---

## Supported LLM Providers

|Provider|Model Examples|`TASKFLOW_PROVIDER`|
|---|---|---|
|OpenAI|gpt-4o, gpt-4o-mini|`openai`|
|Anthropic|claude-sonnet-4-20250514, claude-3-haiku|`anthropic`|
|Google Gemini|gemini-2.0-flash, gemini-pro|`gemini`|
|OpenRouter|any model|`openrouter`|
|Ollama (local)|llama3, codellama, phi4|`ollama`|

For Ollama, also set `base_url` in `config/config.local.yaml`:

```yaml
llm:
  provider: ollama
  model: phi4
  base_url: http://your-ollama-host:11434
```

---

## Google Drive Sync (Optional)

1. Go to [Google Cloud Console](https://console.cloud.google.com/apis/credentials)
2. Create a project → Enable Google Drive API
3. Create OAuth 2.0 Client ID (Desktop app)
4. Download JSON → save as `credentials.json` in your `config/` data folder
5. Enable in `config/config.local.yaml`:
    
    ```yaml
    google_drive:
      enabled: true
      folder_name: "TaskFlow"
    ```
    

Finished outputs will automatically upload to your Drive folder.

---

## Project Structure

```
taskflow/
├── Dockerfile.agent             # Agent container — LLM + task loop
├── Dockerfile.executor          # Executor container — sandboxed code runner
├── docker-compose.yml           # Production compose (generic)
├── docker-entrypoint-agent.sh
├── docker-entrypoint-executor.sh
├── .env.example                 # Copy to .env and fill in values
├── config.yaml                  # Default configuration (safe template)
├── requirements.txt             # Agent dependencies
├── requirements_executor.txt    # Executor dependencies
├── taskflow/                    # Python package
│   ├── __init__.py
│   ├── __main__.py
│   ├── config.py                # Config loader
│   ├── llm.py                   # LLM provider abstraction
│   ├── executor.py              # Sandboxed code execution
│   ├── executor_daemon.py       # Executor service daemon
│   ├── agent.py                 # Core agent loop
│   ├── queue.py                 # Batch & watch modes
│   ├── clipboard_bridge.py      # Webhook server & input methods
│   ├── drive_sync.py            # Google Drive upload
│   └── auth.py                  # OAuth helper
├── data/
│   ├── outputs/                 # Finished task outputs
│   ├── workspace/               # Agent scratch space (auto-cleaned)
│   ├── inbox/                   # Drop .txt files here → auto-processed
│   │   └── done/                # Processed files move here
│   └── config/                  # Your config.local.yaml and credentials
└── docs/
    ├── CAPABILITIES.md          # What the agent can and cannot do
    └── UNRAID_SETUP.md          # Running TaskFlow on Unraid
```

---

## How It Works

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Your Task  │────▶│  LLM Gen    │────▶│  Execute    │
│  (text)     │     │  (code)     │     │  (sandbox)  │
└─────────────┘     └─────────────┘     └──────┬──────┘
                          ▲                     │
                          │   ┌─────────────┐   │
                          └───│  Error?     │◀──┘
                              │  Auto-fix   │
                              └──────┬──────┘
                                     │ Success
                              ┌──────▼──────┐
                              │  Save &     │
                              │  Upload     │
                              └─────────────┘
```

1. **Parse** — Receive task via webhook or inbox file
2. **Generate** — LLM produces a complete, runnable script
3. **Execute** — Run in isolated executor container with timeout
4. **Evaluate** — Check exit code, stdout, stderr, new files
5. **Iterate** — On failure, feed error back to LLM for auto-fix (up to 10 times)
6. **Deliver** — Save outputs to `/data/outputs/` + optional Drive upload

---

## Updating

```bash
docker-compose down
git pull
docker-compose up -d --build
```

Your data in `/data/` is untouched — only the app containers rebuild.

---

## Running on Unraid

See the Unraid-specific steps below. Everything else (providers, config, 
Google Drive) is the same as the standard setup above.

### 1. Copy files to your server

```bash
scp -r taskflow/ root@UNRAID_IP:/mnt/user/appdata/taskflow-build/
````

Or use SMB: navigate to `\\UNRAID_IP\appdata\` and create a `taskflow-build` folder.

### 2. Create persistent data directories

```bash
ssh root@UNRAID_IP
mkdir -p /mnt/user/appdata/taskflow/{outputs,workspace,config,inbox}
```

### 3. Set your paths in `.env`

```bash
TASKFLOW_DATA=/mnt/user/appdata/taskflow
```

### 4. Ollama on the same server

Uncomment `extra_hosts` in `docker-compose.yml`:

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

Then set `base_url: http://host.docker.internal:11434` in `config/config.local.yaml`.

---

### Troubleshooting

|Issue|Fix|
|---|---|
|Container keeps restarting|Check `docker logs taskflow-agent` — probably missing API key|
|Tasks not picked up from inbox|Verify `TASKFLOW_DATA` path is correct|
|Ollama not connecting|Use `host.docker.internal` instead of `localhost`|

---
## Tips

- **Iterate on design**: TaskFlow saves each iteration so you can see how the  
    code evolved
- **Local models**: Use Ollama for free, offline operation — no API key needed
- **Cheap & fast**: Use `gpt-4o-mini` or `claude-3-haiku` for simple tasks to  
    save cost
- **Unraid users**: See [docs/UNRAID_SETUP.md](app://obsidian.md/docs/UNRAID_SETUP.md) for  
    Unraid-specific setup