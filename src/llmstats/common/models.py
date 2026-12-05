"""Pydantic data models for Ollama statistics."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class OllamaProcess(BaseModel):
    """A running Ollama process."""

    pid: int
    host: str = "127.0.0.1"
    port: int = 11434
    is_healthy: bool = True
    cpu_percent: float | None = None
    mem_mb: float | None = None
    gpu_name: str | None = None
    gpu_utilization: float | None = None
    observed_at: datetime = Field(default_factory=datetime.utcnow)


class OllamaModel(BaseModel):
    """A model loaded by an Ollama process."""

    name: str
    digest: str | None = None
    size_bytes: int | None = None
    context_length: int | None = None
    family: str | None = None
    parameter_size: str | None = None
    quantization: str | None = None
    runner: str | None = None
    expires_at: str | None = None
    process_id: int | None = None
    observed_at: datetime = Field(default_factory=datetime.utcnow)


class OllamaClient(BaseModel):
    """A client connecting to a model."""

    client_ip: str
    client_host: str | None = None
    model_id: int | None = None
    request_count: int = 0
    observed_at: datetime = Field(default_factory=datetime.utcnow)


class OllamaRequest(BaseModel):
    """A single request captured by the proxy."""

    endpoint: str
    request_type: str
    model_id: int | None = None
    client_id: int | None = None
    client_ip: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    duration_ms: float | None = None
    status_code: int | None = None
    is_streaming: bool = False
    observed_at: datetime = Field(default_factory=datetime.utcnow)


class OllamaRequestSummary(BaseModel):
    """Aggregated request statistics for a time window."""

    observed_at: datetime
    model_id: int
    client_ip: str | None = None
    endpoint: str
    request_type: str
    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class OllamaApiPsResponse(BaseModel):
    """Parsed response from Ollama's ``/api/ps`` endpoint."""

    models: list[OllamaModel] = Field(default_factory=list)
    vram_total_bytes: int | None = None
    vram_used_bytes: int | None = None
    ram_total_bytes: int | None = None
    ram_used_bytes: int | None = None


class OllamaApiVersionResponse(BaseModel):
    """Parsed response from Ollama's ``/api/version`` endpoint."""

    version: str


__all__ = [
    "OllamaProcess",
    "OllamaModel",
    "OllamaClient",
    "OllamaRequest",
    "OllamaRequestSummary",
    "OllamaApiPsResponse",
    "OllamaApiVersionResponse",
]