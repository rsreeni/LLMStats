"""Application configuration.

Loads settings from environment variables and a config file, with
sensible defaults. All paths and ports are derived from the platform
configuration.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .platform import default_config_dir, default_data_dir, default_log_dir


@dataclass(frozen=True)
class LLMStatsConfig:
    """Runtime configuration for LLMStats."""

    data_dir: Path = field(default_factory=default_data_dir)
    log_dir: Path = field(default_factory=default_log_dir)
    config_dir: Path = field(default_factory=default_config_dir)
    ollama_host: str = "127.0.0.1"
    ollama_port: int = 11434
    intercept_port: int = 11435
    intercept_enabled: bool = False
    poll_interval_seconds: float = 5.0
    journal_since: str = "1 hour ago"
    ui_host: str = "127.0.0.1"
    ui_port: int = 8080
    service_user: str = "llmstats"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "ollama_stats.db"

    @property
    def interception_state_path(self) -> Path:
        return self.data_dir / "interception.json"

    @property
    def log_file(self) -> Path:
        return self.log_dir / "llmstats.log"

    @property
    def ollama_api_base(self) -> str:
        return f"http://{self.ollama_host}:{self.ollama_port}"

    @property
    def intercept_api_base(self) -> str:
        return f"http://{self.ollama_host}:{self.intercept_port}"


def _env_str(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value if value else default


def _env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value:
        try:
            return int(value)
        except ValueError:
            return default
    return default


def _env_float(name: str, default: float) -> float:
    value = os.environ.get(name)
    if value:
        try:
            return float(value)
        except ValueError:
            return default
    return default


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes", "on")


def load_config(**overrides: Any) -> LLMStatsConfig:
    """Build a configuration from environment variables and overrides.

    Environment variables (all optional):
        LLMSTATS_DATA_DIR, LLMSTATS_LOG_DIR, LLMSTATS_CONFIG_DIR
        LLMSTATS_OLLAMA_HOST, LLMSTATS_OLLAMA_PORT, LLMSTATS_INTERCEPT_PORT
        LLMSTATS_INTERCEPT_ENABLED
        LLMSTATS_POLL_INTERVAL, LLMSTATS_JOURNAL_SINCE
        LLMSTATS_UI_HOST, LLMSTATS_UI_PORT
    """
    data_dir = Path(
        overrides.get("data_dir")
        or _env_str("LLMSTATS_DATA_DIR", str(default_data_dir()))
    )
    log_dir = Path(
        overrides.get("log_dir")
        or _env_str("LLMSTATS_LOG_DIR", str(default_log_dir()))
    )
    config_dir = Path(
        overrides.get("config_dir")
        or _env_str("LLMSTATS_CONFIG_DIR", str(default_config_dir()))
    )

    def _get(name: str, default: str) -> str:
        value = overrides.get(name)
        if value is None:
            return default
        return str(value)

    def _get_int(name: str, default: int) -> int:
        value = overrides.get(name)
        if value is None:
            return default
        return int(value)

    def _get_float(name: str, default: float) -> float:
        value = overrides.get(name)
        if value is None:
            return default
        return float(value)

    def _get_bool(name: str, default: bool) -> bool:
        value = overrides.get(name)
        if value is None:
            return default
        return bool(value)

    return LLMStatsConfig(
        data_dir=data_dir,
        log_dir=log_dir,
        config_dir=config_dir,
        ollama_host=_get("ollama_host", _env_str("LLMSTATS_OLLAMA_HOST", "127.0.0.1")),
        ollama_port=_get_int("ollama_port", _env_int("LLMSTATS_OLLAMA_PORT", 11434)),
        intercept_port=_get_int(
            "intercept_port", _env_int("LLMSTATS_INTERCEPT_PORT", 11435)
        ),
        intercept_enabled=_get_bool(
            "intercept_enabled", _env_bool("LLMSTATS_INTERCEPT_ENABLED", False)
        ),
        poll_interval_seconds=_get_float(
            "poll_interval_seconds", _env_float("LLMSTATS_POLL_INTERVAL", 5.0)
        ),
        journal_since=_get(
            "journal_since", _env_str("LLMSTATS_JOURNAL_SINCE", "1 hour ago")
        ),
        ui_host=_get("ui_host", _env_str("LLMSTATS_UI_HOST", "127.0.0.1")),
        ui_port=_get_int("ui_port", _env_int("LLMSTATS_UI_PORT", 8080)),
        service_user=_get("service_user", "llmstats"),
    )


__all__ = ["LLMStatsConfig", "load_config"]