"""Interception manager.

Coordinates the transparent proxy that reroutes Ollama traffic so
token counts can be captured. On Linux this means:

1. Stop the existing Ollama service.
2. Reconfigure Ollama to listen on the intercept port (11435).
3. Start Ollama on the new port.
4. Start the proxy on the privileged port (11434).

All privileged actions go through the enumerated sudo commands in
``/etc/sudoers.d/llmstats``. The manager is idempotent and fully
reversible.
"""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from typing import Any

from ..common.config import LLMStatsConfig
from ..common.logging import get_logger
from ..common.platform import is_linux
from ..proxy.server import ProxyServer

_log = get_logger("daemon.intercept")


@dataclass
class InterceptionState:
    """Persisted state of the interception setup."""

    enabled: bool = False
    original_ollama_host: str = "0.0.0.0"
    original_ollama_port: int = 11434
    intercept_port: int = 11435
    proxy_port: int = 11434
    proxy_host: str = "127.0.0.1"
    notes: str = ""


class InterceptionManager:
    """Manages the Ollama reroute and proxy lifecycle."""

    def __init__(self, config: LLMStatsConfig) -> None:
        self._config = config
        self._state_path = config.interception_state_path
        self._state = self._load_state()
        self._proxy: ProxyServer | None = None

    @property
    def state(self) -> InterceptionState:
        return self._state

    def _load_state(self) -> InterceptionState:
        if not self._state_path.exists():
            return InterceptionState(
                intercept_port=self._config.intercept_port,
                proxy_port=self._config.ollama_port,
            )
        try:
            data = json.loads(self._state_path.read_text())
            return InterceptionState(
                enabled=bool(data.get("enabled", False)),
                original_ollama_host=str(data.get("original_ollama_host", "0.0.0.0")),
                original_ollama_port=int(data.get("original_ollama_port", 11434)),
                intercept_port=int(data.get("intercept_port", self._config.intercept_port)),
                proxy_port=int(data.get("proxy_port", self._config.ollama_port)),
                proxy_host=str(data.get("proxy_host", "127.0.0.1")),
                notes=str(data.get("notes", "")),
            )
        except Exception as exc:  # noqa: BLE001
            _log.warning("failed to load interception state", error=str(exc))
            return InterceptionState(
                intercept_port=self._config.intercept_port,
                proxy_port=self._config.ollama_port,
            )

    def _save_state(self) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "enabled": self._state.enabled,
            "original_ollama_host": self._state.original_ollama_host,
            "original_ollama_port": self._state.original_ollama_port,
            "intercept_port": self._state.intercept_port,
            "proxy_port": self._state.proxy_port,
            "proxy_host": self._state.proxy_host,
            "notes": self._state.notes,
        }
        self._state_path.write_text(json.dumps(data, indent=2))

    def is_enabled(self) -> bool:
        return self._state.enabled

    def status(self) -> dict[str, Any]:
        """Return a human-readable status dict."""
        return {
            "enabled": self._state.enabled,
            "ollama_port": self._config.ollama_port,
            "intercept_port": self._state.intercept_port,
            "proxy_port": self._state.proxy_port,
            "proxy_running": self._proxy is not None,
        }

    def enable(self) -> None:
        """Enable interception: reroute Ollama and start the proxy."""
        if not is_linux():
            raise RuntimeError("interception is only supported on Linux")
        if self._state.enabled:
            _log.info("interception already enabled")
            return

        _log.info("enabling interception")
        self._stop_ollama()
        self._set_ollama_host(self._state.intercept_port)
        self._start_ollama()
        self._wait_for_ollama(self._state.intercept_port)
        self._start_proxy()
        self._state.enabled = True
        self._state.notes = ""
        self._save_state()

    def disable(self) -> None:
        """Disable interception: stop the proxy and restore Ollama."""
        if not self._state.enabled:
            _log.info("interception already disabled")
            return

        _log.info("disabling interception")
        self._stop_proxy()
        self._stop_ollama()
        self._set_ollama_host(self._state.original_ollama_port)
        self._start_ollama()
        self._wait_for_ollama(self._state.original_ollama_port)
        self._state.enabled = False
        self._save_state()

    # --- low-level helpers (require sudo via enumerated commands) ---

    def _sudo(self, *args: str) -> int:
        """Run a sudo command using the enumerated sudoers rules."""
        cmd = ["sudo", "-n", *args]
        _log.debug("sudo command", command=" ".join(cmd))
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(
                f"sudo command failed: {' '.join(cmd)}\n{proc.stderr.strip()}"
            )
        return proc.returncode

    def _systemctl(self, *args: str) -> int:
        return self._sudo("systemctl", *args)

    def _stop_ollama(self) -> None:
        self._systemctl("stop", "ollama.service")
        self._systemctl("stop", "ollama-preload.service")

    def _start_ollama(self) -> None:
        self._systemctl("start", "ollama.service")

    def _set_ollama_host(self, port: int) -> None:
        self._systemctl("set-environment", f"OLLAMA_HOST=0.0.0.0:{port}")

    def _unset_ollama_host(self) -> None:
        self._systemctl("unset-environment", "OLLAMA_HOST")

    def _wait_for_ollama(self, port: int, timeout: float = 60.0) -> None:
        import httpx

        deadline = time.time() + timeout
        url = f"http://127.0.0.1:{port}/api/version"
        last_exc: Exception | None = None
        while time.time() < deadline:
            try:
                resp = httpx.get(url, timeout=2.0)
                if resp.status_code == 200:
                    return
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
            time.sleep(1.0)
        raise RuntimeError(f"Ollama did not come up on port {port}: {last_exc}")

    def _start_proxy(self) -> None:
        if self._proxy is not None:
            return
        self._proxy = ProxyServer(
            bind_host=self._state.proxy_host,
            bind_port=self._state.proxy_port,
            upstream_base=f"http://127.0.0.1:{self._state.intercept_port}",
        )
        self._proxy.start()

    def _stop_proxy(self) -> None:
        if self._proxy is None:
            return
        self._proxy.stop()
        self._proxy = None


# Late import to avoid a circular dependency at module load time.


__all__ = ["InterceptionManager", "InterceptionState"]