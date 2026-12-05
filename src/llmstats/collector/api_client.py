"""Thin client for the Ollama HTTP API.

Uses ``httpx`` for async HTTP. All methods are async and return parsed
Pydantic models. Failures are raised as ``OllamaApiError`` so callers
can decide how to handle them.
"""

from __future__ import annotations

import httpx

from ..common.logging import get_logger
from ..common.models import (
    OllamaApiPsResponse,
    OllamaApiVersionResponse,
    OllamaModel,
)

_log = get_logger("collector.api")


class OllamaApiError(Exception):
    """Raised when the Ollama API returns an error or is unreachable."""


class OllamaApiClient:
    """Async client for the Ollama HTTP API."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        *,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._client = client

    async def __aenter__(self) -> OllamaApiClient:
        self._client = httpx.AsyncClient(timeout=self._timeout)
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def version(self) -> OllamaApiVersionResponse:
        """Return the Ollama version."""
        resp = await self.client.get(f"{self._base_url}/api/version")
        resp.raise_for_status()
        return OllamaApiVersionResponse.model_validate(resp.json())

    async def ps(self) -> OllamaApiPsResponse:
        """Return the currently loaded models."""
        resp = await self.client.get(f"{self._base_url}/api/ps")
        resp.raise_for_status()
        data = resp.json()
        models: list[OllamaModel] = []
        for raw in data.get("models", []):
            details = raw.get("details") or {}
            models.append(
                OllamaModel(
                    name=raw.get("name", ""),
                    digest=raw.get("digest"),
                    size_bytes=raw.get("size"),
                    context_length=raw.get("context_length"),
                    family=details.get("family"),
                    parameter_size=details.get("parameter_size"),
                    quantization=details.get("quantization_level"),
                    runner=raw.get("runner"),
                    expires_at=_parse_dt(raw.get("expires_at")),
                )
            )
        return OllamaApiPsResponse(
            models=models,
            vram_total_bytes=data.get("vram_total"),
            vram_used_bytes=data.get("vram_used"),
            ram_total_bytes=data.get("ram_total"),
            ram_used_bytes=data.get("ram_used"),
        )

    async def is_healthy(self) -> bool:
        """Return True if the Ollama API responds."""
        try:
            await self.version()
            return True
        except Exception:
            return False


def _parse_dt(value: str | None) -> str | None:
    """Return the raw datetime string (parsed lazily by callers)."""
    return value


__all__ = ["OllamaApiClient", "OllamaApiError"]