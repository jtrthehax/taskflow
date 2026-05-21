"""Configuration loader — reads YAML config with local override support."""

import os
import yaml
from pathlib import Path

DEFAULT_CONFIG = {
    "llm": {
        "provider": "openai",
        "api_key": "",
        "model": "gpt-4o",
        "temperature": 0.3,
        "max_tokens": 4096,
    },
    "agent": {
        "max_iterations": 5,
        "timeout_seconds": 60,
        "auto_refine": True,
        "pause_on_success": False,
        "language": "python",
    },
    "output": {
        "local_dir": "./outputs",
        "workspace_dir": "./workspace",
        "keep_iterations": True,
    },
    "google_drive": {
        "enabled": False,
        "credentials_file": "./credentials.json",
        "folder_name": "TaskFlow",
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override into base."""
    merged = base.copy()
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(config_dir: str = ".") -> dict:
    """Load config.yaml, then overlay config.local.yaml if it exists."""
    config_dir = Path(config_dir)
    cfg = DEFAULT_CONFIG.copy()

    # Load base config
    base_path = config_dir / "config.yaml"
    if base_path.exists():
        with open(base_path) as f:
            file_cfg = yaml.safe_load(f) or {}
        cfg = _deep_merge(cfg, file_cfg)

    # Overlay local config (gitignored, holds real API keys)
    local_path = config_dir / "config.local.yaml"
    if local_path.exists():
        with open(local_path) as f:
            local_cfg = yaml.safe_load(f) or {}
        cfg = _deep_merge(cfg, local_cfg)

    # Environment variable overrides (highest priority)
    env_key = os.environ.get("TASKFLOW_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if env_key:
        cfg["llm"]["api_key"] = env_key

    env_model = os.environ.get("TASKFLOW_MODEL")
    if env_model:
        cfg["llm"]["model"] = env_model

    env_provider = os.environ.get("TASKFLOW_PROVIDER")
    if env_provider:
        cfg["llm"]["provider"] = env_provider

    return cfg
