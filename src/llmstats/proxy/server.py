"""HTTP proxy that intercepts Ollama traffic for token tracking.

Listens on the intercept port (default 11434) and forwards all requests
to the real Ollama instance. For ``POST /api/generate`` and
``POST /api/chat``, it tees the response so it can be parsed for token
counts and recorded in the database.

Uses ``httpx`` for streaming support so large generate/chat responses
are forwarded to the client without buffering the entire body.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx

from ..common.logging import get_logger
from .tokens import classify_request, parse_response

_log = get_logger("proxy")


class ProxyHandler(BaseHTTPRequestHandler):
    """HTTP request handler that forwards to Ollama and records usage."""

    upstream_base: str = ""
    on_request: Callable[..., Any] | None = None

    def log_message(self, fmt: str, *args: object) -> None:  # noqa: D401
        _log.debug("proxy access", raw=fmt % args)

    def _forward(self) -> None:
        path = self.path

        # Read request body.
        length = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(length) if length > 0 else b""

        # Determine if this is a request we should track.
        request_type = classify_request(self.path, body)
        is_streaming = self._is_streaming(body, request_type)

        # Forward the request.
        upstream_url = f"{self.upstream_base.rstrip('/')}{path}"
        forward_headers = {
            k: v
            for k, v in self.headers.items()
            if k.lower() not in ("host", "content-length", "connection")
        }

        client_ip = self.client_address[0]
        start = _now_ms()

        with httpx.Client(
            timeout=httpx.Timeout(120.0),
            limits=httpx.Limits(max_keepalive_connections=0),
        ) as conn:
            req = conn.build_request(
                self.command,
                upstream_url,
                content=body if body else None,
                headers=forward_headers,
            )
            resp = conn.send(req, stream=True)

            # Send status and headers to the client.
            self.send_response(resp.status_code)
            for key, value in resp.headers.items():
                if key.lower() in ("connection", "transfer-encoding", "content-encoding"):
                    continue
                self.send_header(key, value)
            self.end_headers()

            # For tracked endpoints, read the full body so we can parse
            # token counts after forwarding. For everything else, stream
            # raw chunks directly to the client.
            if request_type in ("generate", "chat"):
                resp_body = resp.read()
                self.wfile.write(resp_body)
                self.wfile.flush()
            else:
                for chunk in resp.iter_raw():
                    self.wfile.write(chunk)
                    self.wfile.flush()
            resp.close()

            duration_ms = _now_ms() - start

            # Record usage for tracked endpoints.
            if request_type in ("generate", "chat"):
                counts = parse_response(resp_body, is_streaming=is_streaming)
                callback = type(self).on_request
                if callback is not None:
                    try:
                        callback(
                            path=self.path,
                            request_type=request_type,
                            client_ip=client_ip,
                            counts=counts,
                            duration_ms=duration_ms,
                            status_code=resp.status_code,
                            is_streaming=is_streaming,
                        )
                    except Exception as exc:  # noqa: BLE001
                        import sys
                        import traceback as _tb

                        print(
                            "on_request callback failed:",
                            _tb.format_exc(),
                            file=sys.stderr,
                            flush=True,
                        )
                        _log.warning("on_request callback failed", error=str(exc))

    def _is_streaming(self, body: bytes, request_type: str) -> bool:
        """Return True if the request is a streaming request."""
        if request_type not in ("generate", "chat"):
            return False
        if not body:
            return False
        try:
            obj = json.loads(body)
        except json.JSONDecodeError:
            return False
        return bool(obj.get("stream", False))

    def do_GET(self) -> None:  # noqa: N802
        self._forward()

    def do_POST(self) -> None:  # noqa: N802
        self._forward()

    def do_HEAD(self) -> None:  # noqa: N802
        self._forward()

    def do_PUT(self) -> None:  # noqa: N802
        self._forward()

    def do_DELETE(self) -> None:  # noqa: N802
        self._forward()


def _now_ms() -> float:
    import time

    return time.monotonic() * 1000.0


class ProxyServer:
    """Threading HTTP server that proxies Ollama and records usage."""

    def __init__(
        self,
        bind_host: str,
        bind_port: int,
        upstream_base: str,
        *,
        on_request: Callable[..., Any] | None = None,
    ) -> None:
        self._bind_host = bind_host
        self._bind_port = bind_port
        self._upstream_base = upstream_base
        self._on_request = on_request
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the proxy server in a background thread."""

        class _Handler(ProxyHandler):
            pass

        _Handler.upstream_base = self._upstream_base
        _Handler.on_request = self._on_request

        self._server = ThreadingHTTPServer(
            (self._bind_host, self._bind_port),
            _Handler,
        )
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="llmstats-proxy",
            daemon=True,
        )
        self._thread.start()
        _log.info(
            "proxy started",
            bind=f"{self._bind_host}:{self._bind_port}",
            upstream=self._upstream_base,
        )

    def stop(self) -> None:
        """Stop the proxy server."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        _log.info("proxy stopped")

    def wait(self) -> None:
        """Block until the server stops."""
        if self._thread is not None:
            self._thread.join()


def main() -> None:
    """Console entry point for the proxy (used by the wrapper script)."""
    import argparse

    parser = argparse.ArgumentParser(description="LLMStats proxy")
    parser.add_argument("--bind-host", default="127.0.0.1")
    parser.add_argument("--bind-port", type=int, default=11434)
    parser.add_argument("--upstream", default="http://127.0.0.1:11435")
    args = parser.parse_args()

    server = ProxyServer(
        bind_host=args.bind_host,
        bind_port=args.bind_port,
        upstream_base=args.upstream,
    )
    server.start()
    try:
        while True:
            import time

            time.sleep(3600)
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()


__all__ = ["ProxyServer", "ProxyHandler"]