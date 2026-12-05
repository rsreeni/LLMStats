"""Tests for the SQLite database writer."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from llmstats.collector.db import StatsDB
from llmstats.common.models import OllamaClient, OllamaModel, OllamaProcess, OllamaRequest


def _db(tmp_path) -> StatsDB:
    return StatsDB(tmp_path / "test.db")


def test_write_and_read_process(tmp_path) -> None:
    db = _db(tmp_path)
    process = OllamaProcess(
        pid=1234,
        host="127.0.0.1",
        port=11434,
        is_healthy=True,
        cpu_percent=12.5,
        mem_mb=512.0,
        observed_at=datetime.now(UTC),
    )
    row_id = db.write_process(process)
    assert row_id > 0
    rows = db.fetchall("SELECT * FROM ollama_processes")
    assert len(rows) == 1
    assert rows[0]["pid"] == 1234
    assert rows[0]["is_healthy"] == 1
    db.close()


def test_write_model_and_client(tmp_path) -> None:
    db = _db(tmp_path)
    model = OllamaModel(
        name="qwen3-coder-32k:latest",
        context_length=32768,
        family="qwen3moe",
        parameter_size="30.5B",
        quantization="Q4_K_M",
        runner="llamacpp",
        observed_at=datetime.now(UTC),
    )
    model_id = db.write_model(model)
    assert model_id > 0

    client = OllamaClient(
        client_ip="127.0.0.1",
        model_id=model_id,
        request_count=5,
        observed_at=datetime.now(UTC),
    )
    client_id = db.write_client(client)
    assert client_id > 0
    db.close()


def test_write_request_and_summary(tmp_path) -> None:
    db = _db(tmp_path)
    model_id = db.write_model(
        OllamaModel(name="test:latest", observed_at=datetime.now(UTC))
    )
    client_id = db.write_client(
        OllamaClient(client_ip="127.0.0.1", model_id=model_id, observed_at=datetime.now(UTC))
    )

    req = OllamaRequest(
        endpoint="/api/generate",
        request_type="generate",
        model_id=model_id,
        client_id=client_id,
        client_ip="127.0.0.1",
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30,
        duration_ms=1500.0,
        status_code=200,
        is_streaming=False,
        observed_at=datetime.now(UTC),
    )
    req_id = db.write_request(req)
    assert req_id > 0

    from llmstats.common.models import OllamaRequestSummary

    summary = OllamaRequestSummary(
        observed_at=datetime.now(UTC),
        model_id=model_id,
        client_ip="127.0.0.1",
        endpoint="/api/generate",
        request_type="generate",
        request_count=1,
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30,
    )
    summary_id = db.write_summary(summary)
    assert summary_id > 0
    db.close()


def test_schema_version(tmp_path) -> None:
    from llmstats.common.schema import get_schema_version, initialize_schema

    conn = sqlite3.connect(":memory:")
    initialize_schema(conn)
    assert get_schema_version(conn) == 1
    conn.close()