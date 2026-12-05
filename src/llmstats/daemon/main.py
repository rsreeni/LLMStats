"""Daemon entry point.

Coordinates the collector, proxy, and UI server. Runs as a
long-lived service managed by systemd.
"""

from __future__ import annotations

import asyncio
import signal

from ..collector.db import StatsDB
from ..collector.service import Collector
from ..common.config import LLMStatsConfig, load_config
from ..common.logging import get_logger, setup_logging
from .intercept import InterceptionManager

_log = get_logger("daemon")


class LLMDaemon:
    """Main daemon coordinating all components."""

    def __init__(self, config: LLMStatsConfig | None = None) -> None:
        self._config = config or load_config()
        self._db = StatsDB(self._config.db_path)
        self._collector = Collector(self._config, self._db)
        self._intercept = InterceptionManager(self._config)
        self._running = False

    @property
    def config(self) -> LLMStatsConfig:
        return self._config

    @property
    def db(self) -> StatsDB:
        return self._db

    @property
    def intercept(self) -> InterceptionManager:
        return self._intercept

    async def run(self) -> None:
        """Run the daemon until interrupted."""
        setup_logging(log_file=self._config.log_file)
        self._running = True
        _log.info(
            "daemon starting",
            data_dir=str(self._config.data_dir),
            intercept_enabled=self._intercept.is_enabled(),
        )

        loop = asyncio.get_running_loop()
        stop_event = asyncio.Event()

        def _signal_handler() -> None:
            _log.info("received signal, shutting down")
            stop_event.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _signal_handler)
            except NotImplementedError:
                pass  # signal handlers unsupported on this platform

        # Start the collector.
        collector_task = asyncio.create_task(self._collector.run())

        # If interception is enabled, start the proxy.
        if self._intercept.is_enabled():
            self._intercept._start_proxy()  # noqa: SLF001

        await stop_event.wait()

        # Cancel the collector.
        collector_task.cancel()
        try:
            await collector_task
        except asyncio.CancelledError:
            pass

        # Stop the proxy if running.
        self._intercept._stop_proxy()  # noqa: SLF001
        self._db.close()
        self._running = False
        _log.info("daemon stopped")


def main() -> None:
    """Console entry point for the daemon."""
    config = load_config()
    daemon = LLMDaemon(config)
    try:
        asyncio.run(daemon.run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()