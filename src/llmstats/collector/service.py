"""Collector service.

Polls Ollama's ``/api/ps`` and reads the systemd journal, then writes
the results to the SQLite database. Runs as a long-lived service.
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime

from ..common.config import LLMStatsConfig
from ..common.logging import get_logger
from ..common.models import OllamaProcess
from .api_client import OllamaApiClient
from .db import StatsDB
from .journal import JournalReader

_log = get_logger("collector")


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _process_info(pid: int) -> tuple[float | None, float | None, str | None, float | None]:
    """Return (cpu_percent, mem_mb, gpu_name, gpu_utilization) for a PID.

    Reads from ``/proc`` on Linux. Returns Nones on any error.
    """
    try:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().split()
        # utime is field 14, stime is 15 (0-indexed from 1: 13, 14)
        utime = int(fields[13])
        stime = int(fields[14])
        cpu_percent = (utime + stime) / float(os.sysconf("SC_CLK_TCK"))
        # Memory in pages -> MB
        rss_pages = int(fields[23])
        page_size = os.sysconf("SC_PAGE_SIZE")
        mem_mb = (rss_pages * page_size) / (1024 * 1024)
    except Exception:
        cpu_percent = None
        mem_mb = None

    gpu_name: str | None = None
    gpu_util: float | None = None
    out = _run_cmd(
        ["nvidia-smi", "--query-gpu=name,utilization.gpu", "--format=csv,noheader"]
    )
    if out:
        parts = [p.strip() for p in out.split(",")]
        if len(parts) >= 2:
            gpu_name = parts[0]
            try:
                gpu_util = float(parts[1].rstrip("%"))
            except ValueError:
                gpu_util = None

    return cpu_percent, mem_mb, gpu_name, gpu_util


def _run_cmd(cmd: list[str]) -> str | None:
    """Run a command and return its stdout, or None on failure."""
    try:
        import subprocess

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode != 0:
            return None
        return proc.stdout
    except Exception:
        return None


def _get_ollama_pids() -> list[int]:
    """Return PIDs of running Ollama processes."""
    pids: list[int] = []
    try:
        import subprocess

        proc = subprocess.run(
            ["pgrep", "-x", "ollama"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        for line in proc.stdout.splitlines():
            line = line.strip()
            if line.isdigit():
                pids.append(int(line))
    except Exception:
        pass
    return pids


class Collector:
    """Periodically polls Ollama and writes statistics to SQLite."""

    def __init__(self, config: LLMStatsConfig, db: StatsDB) -> None:
        self._config = config
        self._db = db
        self._running = False
        self._journal = JournalReader(since=config.journal_since)

    async def run(self) -> None:
        """Run the collector loop until cancelled."""
        self._running = True
        _log.info("collector started", poll_interval=self._config.poll_interval_seconds)
        while self._running:
            try:
                await self._collect_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                _log.warning("collect iteration failed", error=str(exc))
            await asyncio.sleep(self._config.poll_interval_seconds)

    def stop(self) -> None:
        self._running = False

    async def _collect_once(self) -> None:
        """Perform a single collection pass."""
        # 1. Poll Ollama API for loaded models and process health.
        async with OllamaApiClient(self._config.ollama_api_base) as api:
            healthy = await api.is_healthy()
            ps = await api.ps() if healthy else None

        # 2. Discover Ollama processes from the OS.
        pids = await asyncio.to_thread(_get_ollama_pids)
        if not pids and healthy:
            # Fall back to the API-reported host/port.
            pids = [-1]  # sentinel for "API-only" observation

        observed_at = _utcnow()
        process_ids: dict[int, int] = {}  # pid -> row id

        for pid in pids:
            cpu_percent, mem_mb, gpu_name, gpu_util = await asyncio.to_thread(
                _process_info, pid
            )
            process = OllamaProcess(
                pid=pid,
                host=self._config.ollama_host,
                port=self._config.ollama_port,
                is_healthy=healthy,
                cpu_percent=cpu_percent,
                mem_mb=mem_mb,
                gpu_name=gpu_name,
                gpu_utilization=gpu_util,
                observed_at=observed_at,
            )
            row_id = self._db.write_process(process)
            process_ids[pid] = row_id

        # 3. Write models.
        # Use a stable process_id so the ON CONFLICT(name, process_id)
        # upsert actually deduplicates across poll cycles. The first
        # discovered process is the canonical one for this instance.
        canonical_pid = next(iter(process_ids), -1)
        canonical_process_id = process_ids.get(canonical_pid)
        if ps is not None:
            for model in ps.models:
                model.process_id = canonical_process_id
                model.observed_at = observed_at
                self._db.write_model(model)

        # 4. Read recent journal entries for request counts.
        await self._collect_journal(observed_at)

    async def _collect_journal(self, observed_at: datetime) -> None:
        """Read journal entries and record request counts."""
        try:
            entries = await asyncio.to_thread(list, self._journal.read())
        except Exception as exc:  # noqa: BLE001
            _log.warning("journal read failed", error=str(exc))
            return

        for entry in entries:
            gin = JournalReader.parse_gin(entry)
            if gin is None:
                continue
            _log.debug(
                "gin request",
                client=gin["client"],
                method=gin["method"],
                path=gin["path"],
            )


__all__ = ["Collector"]