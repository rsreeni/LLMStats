"""Database writer for Ollama statistics.

Wraps a SQLite connection with thread-safe writes and the schema
initialization. All writes go through ``write_stats`` which batches
records and flushes periodically.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

from ..common.models import (
    OllamaClient,
    OllamaModel,
    OllamaProcess,
    OllamaRequest,
    OllamaRequestSummary,
)
from ..common.schema import initialize_schema


class StatsDB:
    """Thread-safe SQLite writer for Ollama statistics."""

    def __init__(self, db_path: Path, *, check_same_thread: bool = False) -> None:
        self._db_path = Path(db_path)
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        self._check_same_thread = check_same_thread
        self._connect()
        initialize_schema(self._conn)

    def _connect(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            str(self._db_path),
            check_same_thread=self._check_same_thread,
            timeout=30.0,
        )
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.execute("PRAGMA foreign_keys=ON")

    @property
    def connection(self) -> sqlite3.Connection:
        """Return the underlying connection (caller must handle locking)."""
        if self._conn is None:
            self._connect()
        assert self._conn is not None
        return self._conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def __enter__(self) -> StatsDB:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def write_process(self, process: OllamaProcess) -> int:
        """Insert or update a process observation. Returns the row id."""
        with self._lock:
            cur = self.connection.cursor()
            cur.execute(
                """
                INSERT INTO ollama_processes
                    (observed_at, pid, host, port, is_healthy, cpu_percent, mem_mb,
                     gpu_name, gpu_utilization)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(pid, host, port) DO UPDATE SET
                    observed_at=excluded.observed_at,
                    is_healthy=excluded.is_healthy,
                    cpu_percent=excluded.cpu_percent,
                    mem_mb=excluded.mem_mb,
                    gpu_name=excluded.gpu_name,
                    gpu_utilization=excluded.gpu_utilization
                """,
                (
                    process.observed_at.isoformat(),
                    process.pid,
                    process.host,
                    process.port,
                    1 if process.is_healthy else 0,
                    process.cpu_percent,
                    process.mem_mb,
                    process.gpu_name,
                    process.gpu_utilization,
                ),
            )
            # lastrowid is 0 on UPDATE; resolve the actual row id.
            row_id = cur.lastrowid or 0
            if row_id == 0:
                row_id = self._lookup_process_id(process.pid, process.host, process.port)
            self.connection.commit()
            return row_id

    def _lookup_process_id(self, pid: int, host: str, port: int) -> int:
        """Return the row id for an existing process (after an upsert)."""
        cur = self.connection.cursor()
        cur.execute(
            "SELECT id FROM ollama_processes WHERE pid = ? AND host = ? AND port = ?",
            (pid, host, port),
        )
        row = cur.fetchone()
        return int(row[0]) if row else 0

    def write_model(self, model: OllamaModel) -> int:
        """Insert or update a model observation. Returns the row id."""
        with self._lock:
            cur = self.connection.cursor()
            cur.execute(
                """
                INSERT INTO ollama_models
                    (observed_at, process_id, name, digest, size_bytes, context_length,
                     family, parameter_size, quantization, runner, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name, process_id) DO UPDATE SET
                    observed_at=excluded.observed_at,
                    digest=excluded.digest,
                    size_bytes=excluded.size_bytes,
                    context_length=excluded.context_length,
                    family=excluded.family,
                    parameter_size=excluded.parameter_size,
                    quantization=excluded.quantization,
                    runner=excluded.runner,
                    expires_at=excluded.expires_at
                """,
                (
                    model.observed_at.isoformat(),
                    model.process_id,
                    model.name,
                    model.digest,
                    model.size_bytes,
                    model.context_length,
                    model.family,
                    model.parameter_size,
                    model.quantization,
                    model.runner,
                    model.expires_at,
                ),
            )
            self.connection.commit()
            return cur.lastrowid or 0

    def write_client(self, client: OllamaClient) -> int:
        """Insert or update a client observation. Returns the row id."""
        with self._lock:
            cur = self.connection.cursor()
            cur.execute(
                """
                INSERT INTO ollama_clients
                    (observed_at, model_id, client_ip, client_host, request_count)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(model_id, client_ip) DO UPDATE SET
                    observed_at=excluded.observed_at,
                    request_count=excluded.request_count
                """,
                (
                    client.observed_at.isoformat(),
                    client.model_id,
                    client.client_ip,
                    client.client_host,
                    client.request_count,
                ),
            )
            self.connection.commit()
            return cur.lastrowid or 0

    def write_request(self, request: OllamaRequest) -> int:
        """Insert a single request. Returns the row id."""
        with self._lock:
            cur = self.connection.cursor()
            cur.execute(
                """
                INSERT INTO ollama_requests
                    (observed_at, model_id, client_id, endpoint, request_type,
                     prompt_tokens, completion_tokens, total_tokens, duration_ms,
                     status_code, is_streaming)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request.observed_at.isoformat(),
                    request.model_id,
                    request.client_id,
                    request.endpoint,
                    request.request_type,
                    request.prompt_tokens,
                    request.completion_tokens,
                    request.total_tokens,
                    request.duration_ms,
                    request.status_code,
                    1 if request.is_streaming else 0,
                ),
            )
            self.connection.commit()
            return cur.lastrowid or 0

    def write_summary(self, summary: OllamaRequestSummary) -> int:
        """Insert or update a request summary. Returns the row id."""
        with self._lock:
            cur = self.connection.cursor()
            cur.execute(
                """
                INSERT INTO ollama_request_summaries
                    (observed_at, model_id, client_ip, endpoint, request_type,
                     request_count, prompt_tokens, completion_tokens, total_tokens)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(observed_at, model_id, client_ip, endpoint, request_type)
                DO UPDATE SET
                    request_count=request_count + excluded.request_count,
                    prompt_tokens=prompt_tokens + excluded.prompt_tokens,
                    completion_tokens=completion_tokens + excluded.completion_tokens,
                    total_tokens=total_tokens + excluded.total_tokens
                """,
                (
                    summary.observed_at.isoformat(),
                    summary.model_id,
                    summary.client_ip,
                    summary.endpoint,
                    summary.request_type,
                    summary.request_count,
                    summary.prompt_tokens,
                    summary.completion_tokens,
                    summary.total_tokens,
                ),
            )
            self.connection.commit()
            return cur.lastrowid or 0

    def fetchone(self, query: str, params: Any = ()) -> dict[str, Any] | None:
        """Fetch a single row as a dict."""
        with self._lock:
            cur = self.connection.cursor()
            cur.execute(query, params)
            row = cur.fetchone()
            if row is None:
                return None
            cols = [d[0] for d in cur.description]
            return dict(zip(cols, row, strict=False))

    def fetchall(self, query: str, params: Any = ()) -> list[dict[str, Any]]:
        """Fetch all rows as a list of dicts."""
        with self._lock:
            cur = self.connection.cursor()
            cur.execute(query, params)
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row, strict=False)) for row in rows]


__all__ = ["StatsDB"]