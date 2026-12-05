"""Tests for the token-count parser."""

from __future__ import annotations

from llmstats.proxy.tokens import TokenCounts, classify_request, parse_response


def test_parse_non_streaming_response() -> None:
    body = b'{"prompt_eval_count": 10, "eval_count": 20, "total_count": 30}'
    counts = parse_response(body, is_streaming=False)
    assert counts is not None
    assert counts.prompt_tokens == 10
    assert counts.completion_tokens == 20
    assert counts.total_tokens == 30


def test_parse_streaming_response() -> None:
    body = (
        b'{"message":"hi"}\n'
        b'{"prompt_eval_count": 5}\n'
        b'{"eval_count": 7}\n'
        b'{"done":true}\n'
    )
    counts = parse_response(body, is_streaming=True)
    assert counts is not None
    assert counts.prompt_tokens == 5
    assert counts.completion_tokens == 7
    assert counts.total_tokens == 12


def test_parse_empty_body() -> None:
    assert parse_response(b"", is_streaming=False) is None


def test_parse_no_tokens() -> None:
    assert parse_response(b'{"message":"hi"}', is_streaming=False) is None


def test_classify_request() -> None:
    assert classify_request("/api/generate", None) == "generate"
    assert classify_request("/api/chat", None) == "chat"
    assert classify_request("/api/embed", None) == "embed"
    assert classify_request("/api/ps", None) == "ps"
    assert classify_request("/api/version", None) == "version"
    assert classify_request("/api/list", None) == "list"
    assert classify_request("/other", None) == "other"


def test_token_counts_add() -> None:
    a = TokenCounts(prompt_tokens=1, completion_tokens=2, total_tokens=3)
    b = TokenCounts(prompt_tokens=4, completion_tokens=5, total_tokens=9)
    c = a + b
    assert c.prompt_tokens == 5
    assert c.completion_tokens == 7
    assert c.total_tokens == 12