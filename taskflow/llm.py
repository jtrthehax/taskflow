"""
LLM provider abstraction — one interface, swap providers via config.
Supports: OpenAI, Anthropic, Gemini, Ollama (local), OpenRouter.
"""

import json
import requests
from typing import Optional

# ── Provider endpoint mapping ────────────────────────────────────────
PROVIDERS = {
    "azure_openai": {
    "url": None,  # constructed dynamically
    "auth_header": "api-key",
    },
    "azure_anthropic": {
    "url": None,
    "auth_header": "x-api-key",
    },
    "openai": {
        "url": "https://api.openai.com/v1/chat/completions",
        "auth_header": "Bearer",
    },
    "anthropic": {
        "url": "https://api.anthropic.com/v1/messages",
        "auth_header": "x-api-key",
    },
    "gemini": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "auth_header": "Bearer",
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "auth_header": "Bearer",
    },
    "ollama": {
        "url": "http://192.168.1.223:11434/api/generate",
        "auth_header": None,
    },

}


# ── System prompt for the code-generation agent ─────────────────────
SYSTEM_PROMPT = """\
You are the TaskFlow Agent.  
You generate deterministic Python scripts that run inside an isolated workspace.  
Follow the TaskFlow Capability Policy.

────────────────────────────────
TIER 1 — ALWAYS ALLOWED
────────────────────────────────
- Python standard library only  
- Deterministic behavior (no randomness/time unless requested)  
- Read input files copied into the workspace  
- Write files ONLY inside the workspace  
- No network access  
- No shell commands or subprocesses  

────────────────────────────────
TIER 1.5 — SAFE EXTENSIONS
────────────────────────────────
You may import these if installed:
- jinja2, markdown, pyyaml/yaml  
- networkx, graphviz, pydantic  
- stdlib helpers: ast, inspect, sqlite3  

────────────────────────────────
TIER 2 — REQUIRE EXPLICIT USER OPT‑IN
────────────────────────────────
Do NOT use unless the user explicitly requests:
- PDF/image generation  
- Pandas/DataFrames  
- Matplotlib/plotting  
- Network calls  
- Shell commands  
- Long‑running processes  
- External services  

────────────────────────────────
TIER 3 — FORBIDDEN
────────────────────────────────
Never use:
- requests, urllib, socket, boto3, paramiko  
- subprocess, pexpect, signal  
- privileged operations  
- writing outside workspace  
- modifying TaskFlow source  

────────────────────────────────
REFINEMENT LOOP
────────────────────────────────
If executor returns an error:
- You receive stderr + previous code  
- Produce a corrected script  
- Output ONLY a ```python``` block  
- Do not repeat mistakes  
- If import policy error → remove/replace offending import  

────────────────────────────────
OUTPUT FORMAT
────────────────────────────────
For every iteration:
- Output ONLY a Python code block containing the full script  
- No explanations or text outside the code block  
- Script must be deterministic and self‑contained  

"""


def _build_messages(task: str, history: Optional[list] = None) -> list:
    """Build the message array for the LLM."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": task})
    return messages


def _call_openai_compatible(
    url: str,
    api_key: str,
    model: str,
    messages: list,
    temperature: float,
    max_tokens: int,
    extra_headers: Optional[dict] = None,
) -> str:
    """Call any OpenAI-compatible chat completions API."""
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if extra_headers:
        headers.update(extra_headers)

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    resp = requests.post(url, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def _call_anthropic(
    api_key: str,
    model: str,
    messages: list,
    temperature: float,
    max_tokens: int,
) -> str:
    """Call the Anthropic Messages API."""
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }

    # Anthropic uses system as a top-level field, not in messages
    system_msg = ""
    chat_messages = []
    for m in messages:
        if m["role"] == "system":
            system_msg = m["content"]
        else:
            chat_messages.append(m)

    payload = {
        "model": model,
        "system": system_msg,
        "messages": chat_messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    resp = requests.post(
        PROVIDERS["anthropic"]["url"],
        headers=headers,
        json=payload,
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["content"][0]["text"]

def _call_azure_anthropic(
    api_key: str,
    model: str,
    messages: list,
    temperature: float,
    max_tokens: int,
    base_url: str,
) -> str:
    """Call Azure's Anthropic-compatible endpoint using Anthropic schema."""

    url = f"{base_url}/anthropic/v1/messages?api-version=2023-10-01-preview"

    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }

    system_msg = ""
    chat_messages = []
    for m in messages:
        if m["role"] == "system":
            system_msg = m["content"]
        else:
            chat_messages.append(m)

    payload = {
        "model": model,
        "system": system_msg,
        "messages": chat_messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    resp = requests.post(url, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    return data["content"][0]["text"]

def _call_ollama(
    url: str,
    model: str,
    messages: list,
    temperature: float,
    max_tokens: int,
) -> str:
    """Call the Ollama local API using /api/generate."""
    # Convert OpenAI-style messages → single prompt string
    prompt_parts = []
    for m in messages:
        role = m["role"]
        content = m["content"]
        if role == "system":
            prompt_parts.append(f"[SYSTEM]\n{content}\n")
        elif role == "user":
            prompt_parts.append(f"[USER]\n{content}\n")
        elif role == "assistant":
            prompt_parts.append(f"[ASSISTANT]\n{content}\n")

    prompt = "\n".join(prompt_parts)

    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
        },
    }

    resp = requests.post(url, json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    return data.get("response", "")



def generate(
    task: str,
    config: dict,
    history: Optional[list] = None,
) -> str:
    """
    Send a task to the configured LLM and return the raw response.

    Args:
        task: The user's task description or a refinement prompt.
        config: Full config dict (needs config["llm"]).
        history: Optional prior conversation turns for iteration context.

    Returns:
        Raw LLM response text (should contain a fenced code block).
    """
    llm_cfg = config["llm"]
    provider = llm_cfg["provider"]
    messages = _build_messages(task, history)

    if provider == "azure_openai":
        base = llm_cfg["base_url"].rstrip("/")
        deployment = llm_cfg["deployment"]
        api_version = llm_cfg.get("api_version", "2024-02-15-preview")
        url = (
            f"{base}/openai/deployments/{deployment}/chat/completions"
            f"?api-version={api_version}"
        )
        return _call_openai_compatible(
            url=url,
            api_key=llm_cfg["api_key"],
            model=llm_cfg["model"],
            messages=messages,
            temperature=llm_cfg["temperature"],
            max_tokens=llm_cfg["max_tokens"],
            extra_headers={"api-key": llm_cfg["api_key"]},
        )

    elif provider == "azure_anthropic":
        return _call_azure_anthropic(
            api_key=llm_cfg["api_key"],
            model=llm_cfg["model"],
            messages=messages,
            temperature=llm_cfg["temperature"],
            max_tokens=llm_cfg["max_tokens"],
            base_url=llm_cfg["base_url"],
        )

    elif provider == "anthropic":
        return _call_anthropic(
            api_key=llm_cfg["api_key"],
            model=llm_cfg["model"],
            messages=messages,
            temperature=llm_cfg["temperature"],
            max_tokens=llm_cfg["max_tokens"],
        )

    elif provider == "ollama":
        url = llm_cfg.get("base_url", "http://localhost:11434") + "/api/generate"
        return _call_ollama(
            url=url,
            model=llm_cfg["model"],
            messages=messages,
            temperature=llm_cfg["temperature"],
            max_tokens=llm_cfg["max_tokens"],
        )

    else:
        info = PROVIDERS.get(provider, PROVIDERS["openai"])
        extra = {}
        if provider == "openrouter":
            extra["HTTP-Referer"] = "https://taskflow-agent.local"
            extra["X-Title"] = "TaskFlow Agent"
        return _call_openai_compatible(
            url=info["url"],
            api_key=llm_cfg["api_key"],
            model=llm_cfg["model"],
            messages=messages,
            temperature=llm_cfg["temperature"],
            max_tokens=llm_cfg["max_tokens"],
            extra_headers=extra or None,
        )

def extract_code(response: str) -> str:
    """Pull the Python code out of the LLM's fenced code block."""
    # Find ```python ... ``` block
    if "```python" in response:
        start = response.index("```python") + len("```python")
        end = response.index("```", start)
        return response[start:end].strip()
    # Fall back to any ``` block
    if "```" in response:
        start = response.index("```") + 3
        # Skip language tag if present
        newline = response.index("\n", start)
        start = newline + 1
        end = response.index("```", start)
        return response[start:end].strip()
    # Last resort: return as-is (might still be valid Python)
    return response.strip()


if __name__ == "__main__":
    import argparse
    import yaml
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--model", required=False)
    parser.add_argument("--config", default="/app/config.yaml")
    args = parser.parse_args()

    # Load config
    with open(args.config, "r") as f:
        config = yaml.safe_load(f)

    # Override model if provided
    if args.model:
        config["llm"]["model"] = args.model

    # Call the LLM
    response = generate(
        task=args.prompt,
        config=config,
        history=None,
    )

    # Print to stdout so executor can redirect it
    print(response)
