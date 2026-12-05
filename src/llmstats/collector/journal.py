"""Reader for the systemd journal.

Uses ``systemd.journal`` when available (Linux with the
``python-systemd`` package or the journal socket), and falls back to
the ``journalctl`` subprocess otherwise. The reader yields parsed
Ollama log entries.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..common.logging import get_logger
from ..common.platform import is_linux

_log = get_logger("collector.journal")


@dataclass
class JournalEntry:
    """A single parsed journal entry."""

    timestamp: datetime
    pid: int | None
    message: str
    raw: str


_GIN_RE = re.compile(
    r"^\[\w+\]\s+\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}\s+\|\s+\d+\s+\|\s+"
    r"(?P<duration>[\d.]+[a-z]+)\s+\|\s+(?P<client>\S+)\s+\|\s+"
    r"(?P<method>\w+)\s+(?P<path>\S+)\s*$"
)


class JournalReader:
    """Read Ollama log entries from the systemd journal."""

    def __init__(
        self,
        unit: str = "ollama.service",
        *,
        since: str = "1 hour ago",
    ) -> None:
        self._unit = unit
        self._since = since
        self._use_lib = is_linux() and _journal_lib_available()

    def read(self) -> Iterator[JournalEntry]:
        """Yield journal entries since the configured time window."""
        if self._use_lib:
            yield from self._read_lib()
        else:
            yield from self._read_subprocess()

    def _read_lib(self) -> Iterator[JournalEntry]:
        try:
            from systemd import journal
        except Exception:
            yield from self._read_subprocess()
            return

        j = journal.Reader()
        j.add_match(f"_SYSTEMD_UNIT={self._unit}")
        j.seek_tail()
        j.get_previous()
        for entry in j:
            ts = entry.get("__REALTIME_TIMESTAMP")
            dt = (
                datetime.fromtimestamp(ts / 1_000_000)
                if isinstance(ts, int)
                else datetime.utcnow()
            )
            yield JournalEntry(
                timestamp=dt,
                pid=entry.get("_PID"),
                message=entry.get("MESSAGE", ""),
                raw=str(entry),
            )

    def _read_subprocess(self) -> Iterator[JournalEntry]:
        cmd = [
            "journalctl",
            "-u",
            self._unit,
            "--since",
            self._since,
            "--no-pager",
            "-o",
            "json",
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except Exception as exc:  # noqa: BLE001
            _log.warning("journalctl failed", error=str(exc))
            return

        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = data.get("__REALTIME_TIMESTAMP")
            if isinstance(ts, (int, float)):
                dt = datetime.fromtimestamp(float(ts) / 1_000_000)
            else:
                dt = datetime.utcnow()
            yield JournalEntry(
                timestamp=dt,
                pid=data.get("_PID"),
                message=data.get("MESSAGE", ""),
                raw=line,
            )

    @staticmethod
    def parse_gin(entry: JournalEntry) -> dict[str, Any] | None:
        """Parse a GIN access-log line from a journal entry.

        Returns a dict with ``client``, ``method``, ``path``, ``duration``
        if the entry is a GIN access log, else ``None``.
        """
        m = _GIN_RE.match(entry.message)
        if not m:
            return None
        return {
            "client": m.group("client"),
            "method": m.group("method"),
            "path": m.group("path"),
            "duration": m.group("duration"),
        }


def _journal_lib_available() -> bool:
    """Return True if the systemd.journal library is importable."""
    try:
        import systemd.journal  # noqa: F401
        return True
    except Exception:
        return False


__all__ = ["JournalEntry", "JournalReader"]