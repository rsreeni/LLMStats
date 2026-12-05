"""Token-count extraction from Ollama API responses.

Ollama returns NDJSON for streaming requests and a single JSON object
for non-streaming requests. Both contain token counts in the final
record:

- ``prompt_eval_count``: tokens in the prompt
- ``eval_count``: tokens generated
- ``total_count``: convenience sum (may be absent; we compute it)

This module parses those records without buffering the entire response
into memory for streaming requests.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


@dataclass
class TokenCounts:
    """Token counts extracted from an Ollama response."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def __add__(self, other: TokenCounts) -> TokenCounts:
        return TokenCounts(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
        )


def _extract_counts(obj: Any) -> TokenCounts | None:
    """Extract token counts from a single parsed JSON object."""
    if not isinstance(obj, dict):
        return None
    prompt = int(obj.get("prompt_eval_count") or 0)
    completion = int(obj.get("eval_count") or 0)
    total = int(obj.get("total_count") or (prompt + completion))
    if prompt == 0 and completion == 0 and total == 0:
        return None
    return TokenCounts(
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=total,
    )


def parse_response(body: bytes, *, is_streaming: bool) -> TokenCounts | None:
    """Parse an Ollama API response body for token counts.

    Args:
        body: Raw response bytes.
        is_streaming: Whether the response is a streaming NDJSON response.

    Returns:
        TokenCounts if any were found, else None.
    """
    if not body:
        return None
    text = body.decode("utf-8", errors="replace")
    if is_streaming:
        # NDJSON: one JSON object per line. The final record has the
        # token counts.
        total = TokenCounts()
        found = False
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            counts = _extract_counts(obj)
            if counts is not None:
                total = total + counts
                found = True
        return total if found else None
    else:
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            return None
        return _extract_counts(obj)


def classify_request(path: str, body: bytes | None) -> str:
    """Classify the request type from the endpoint path and body.

    Returns one of: ``"generate"``, ``"chat"``, ``"embed"``,
    ``"embeddings"``, ``"create"``, ``"pull"``, ``"show"``, ``"list"``,
    or ``"other"``.
    """
    path = path.split("?", 1)[0].rstrip("/")
    if path.endswith("/api/generate"):
        return "generate"
    if path.endswith("/api/chat"):
        return "chat"
    if path.endswith("/api/embed"):
        return "embed"
    if path.endswith("/api/embeddings"):
        return "embeddings"
    if path.endswith("/api/create"):
        return "create"
    if path.endswith("/api/pull"):
        return "pull"
    if path.endswith("/api/show"):
        return "show"
    if path.endswith("/api/list"):
        return "list"
    if path.endswith("/api/ps"):
        return "ps"
    if path.endswith("/api/version"):
        return "version"
    return "other"


__all__ = ["TokenCounts", "parse_response", "classify_request"]