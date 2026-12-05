"""Platform detection and abstractions.

Keeps all platform-specific code isolated here so the rest of the
application can call ``platform`` functions without branching on
``sys.platform``.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class OSType(Enum):
    """Supported operating systems."""

    LINUX = "linux"
    MACOS = "darwin"
    WINDOWS = "win32"


def current_os() -> OSType:
    """Return the current operating system."""
    system = sys.platform
    if system.startswith("linux"):
        return OSType.LINUX
    if system == "darwin":
        return OSType.MACOS
    if system in ("win32", "cygwin"):
        return OSType.WINDOWS
    return OSType.LINUX


@dataclass(frozen=True)
class PlatformConfig:
    """Platform-specific paths and capabilities."""

    os_type: OSType
    supports_systemd: bool
    supports_journald: bool
    supports_file_capabilities: bool
    default_ollama_port: int
    default_intercept_port: int

    @property
    def name(self) -> str:
        return self.os_type.value


def get_platform_config() -> PlatformConfig:
    """Return the platform configuration for the current OS."""
    os_type = current_os()
    if os_type == OSType.LINUX:
        return PlatformConfig(
            os_type=os_type,
            supports_systemd=True,
            supports_journald=True,
            supports_file_capabilities=True,
            default_ollama_port=11434,
            default_intercept_port=11435,
        )
    if os_type == OSType.MACOS:
        return PlatformConfig(
            os_type=os_type,
            supports_systemd=False,
            supports_journald=False,
            supports_file_capabilities=False,
            default_ollama_port=11434,
            default_intercept_port=11435,
        )
    if os_type == OSType.WINDOWS:
        return PlatformConfig(
            os_type=os_type,
            supports_systemd=False,
            supports_journald=False,
            supports_file_capabilities=False,
            default_ollama_port=11434,
            default_intercept_port=11435,
        )
    # Unknown — assume Linux defaults.
    return PlatformConfig(
        os_type=os_type,
        supports_systemd=True,
        supports_journald=True,
        supports_file_capabilities=True,
        default_ollama_port=11434,
        default_intercept_port=11435,
    )


def is_linux() -> bool:
    """Return True if running on Linux."""
    return current_os() == OSType.LINUX


def is_macos() -> bool:
    """Return True if running on macOS."""
    return current_os() == OSType.MACOS


def is_windows() -> bool:
    """Return True if running on Windows."""
    return current_os() == OSType.WINDOWS


def _writable(path: Path) -> bool:
    """Return True if ``path`` exists and is writable by the current user."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        return os.access(path, os.W_OK)
    except OSError:
        return False


def default_data_dir() -> Path:
    """Return the default data directory for the current platform.

    Defaults to ``/var/lib/llmstats`` on Linux (systemd-managed), but
    falls back to a user-writable directory when the system path is
    not accessible (e.g. running outside the installed service).
    """
    if is_macos():
        return Path.home() / "Library" / "Application Support" / "llmstats"
    if is_windows():
        return Path.home() / ".llmstats"
    system_path = Path("/var/lib/llmstats")
    if _writable(system_path):
        return system_path
    return Path.home() / ".llmstats"


def default_log_dir() -> Path:
    """Return the default log directory for the current platform."""
    if is_macos():
        return Path.home() / "Library" / "Logs" / "llmstats"
    if is_windows():
        return Path.home() / ".llmstats" / "logs"
    system_path = Path("/var/log/llmstats")
    if _writable(system_path):
        return system_path
    return Path.home() / ".llmstats" / "logs"


def default_config_dir() -> Path:
    """Return the default configuration directory for the current platform."""
    if is_macos():
        return Path.home() / "Library" / "Application Support" / "llmstats"
    if is_windows():
        return Path.home() / ".llmstats"
    return Path("/etc/llmstats")


def ollama_api_base_url(port: int = 11434, host: str = "127.0.0.1") -> str:
    """Return the Ollama API base URL for the given port and host."""
    return f"http://{host}:{port}"


__all__ = [
    "OSType",
    "PlatformConfig",
    "current_os",
    "get_platform_config",
    "is_linux",
    "is_macos",
    "is_windows",
    "default_data_dir",
    "default_log_dir",
    "default_config_dir",
    "ollama_api_base_url",
]