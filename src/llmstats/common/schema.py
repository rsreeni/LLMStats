"""SQLite schema for Ollama usage statistics.

The schema is versioned so migrations can be applied over time.
All tables are created with ``IF NOT EXISTS`` so the application can
start on an existing database without manual intervention.
"""

from __future__ import annotations

from typing import Any

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ollama_processes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at     TEXT    NOT NULL,
    pid             INTEGER NOT NULL,
    host            TEXT    NOT NULL DEFAULT '127.0.0.1',
    port            INTEGER NOT NULL DEFAULT 11434,
    is_healthy      INTEGER NOT NULL DEFAULT 1,
    cpu_percent     REAL,
    mem_mb          REAL,
    gpu_name        TEXT,
    gpu_utilization REAL,
    UNIQUE (pid, host, port)
);

CREATE TABLE IF NOT EXISTS ollama_models (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at     TEXT    NOT NULL,
    process_id      INTEGER,
    name            TEXT    NOT NULL,
    digest          TEXT,
    size_bytes      INTEGER,
    context_length  INTEGER,
    family          TEXT,
    parameter_size  TEXT,
    quantization    TEXT,
    runner          TEXT,
    expires_at      TEXT,
    UNIQUE (name, process_id)
);

CREATE TABLE IF NOT EXISTS ollama_clients (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at     TEXT    NOT NULL,
    model_id        INTEGER NOT NULL,
    client_ip       TEXT    NOT NULL,
    client_host     TEXT,
    request_count   INTEGER NOT NULL DEFAULT 0,
    UNIQUE (model_id, client_ip)
);

CREATE TABLE IF NOT EXISTS ollama_requests (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at         TEXT    NOT NULL,
    model_id            INTEGER,
    client_id           INTEGER,
    endpoint            TEXT    NOT NULL,
    request_type        TEXT    NOT NULL,
    prompt_tokens       INTEGER NOT NULL DEFAULT 0,
    completion_tokens   INTEGER NOT NULL DEFAULT 0,
    total_tokens        INTEGER NOT NULL DEFAULT 0,
    duration_ms         REAL,
    status_code         INTEGER,
    is_streaming        INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS ollama_request_summaries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at     TEXT    NOT NULL,
    model_id        INTEGER NOT NULL,
    client_ip       TEXT,
    endpoint        TEXT    NOT NULL,
    request_type    TEXT    NOT NULL,
    request_count   INTEGER NOT NULL DEFAULT 0,
    prompt_tokens   INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens    INTEGER NOT NULL DEFAULT 0,
    UNIQUE (observed_at, model_id, client_ip, endpoint, request_type)
);

CREATE INDEX IF NOT EXISTS idx_processes_observed ON ollama_processes (observed_at);
CREATE INDEX IF NOT EXISTS idx_models_observed ON ollama_models (observed_at);
CREATE INDEX IF NOT EXISTS idx_requests_observed ON ollama_requests (observed_at);
CREATE INDEX IF NOT EXISTS idx_requests_model ON ollama_requests (model_id);
CREATE INDEX IF NOT EXISTS idx_summaries_observed ON ollama_request_summaries (observed_at);
"""


def initialize_schema(connection: Any) -> None:
    """Create all tables and indexes if they do not exist.

    Args:
        connection: A DB-API 2.0 connection (e.g. ``sqlite3.Connection``).
    """
    cursor = connection.cursor()
    cursor.executescript(SCHEMA_SQL)
    cursor.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
        ("schema_version", str(SCHEMA_VERSION)),
    )
    connection.commit()


def get_schema_version(connection: Any) -> int:
    """Return the schema version stored in the database (0 if unset)."""
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT value FROM meta WHERE key = ?", ("schema_version",))
        row = cursor.fetchone()
        if row is None:
            return 0
        return int(row[0])
    except Exception:
        return 0


__all__ = ["SCHEMA_VERSION", "SCHEMA_SQL", "initialize_schema", "get_schema_version"]