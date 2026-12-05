"""FastAPI web dashboard for LLMStats.

Serves a JSON API and a Jinja2-rendered HTML dashboard over the SQLite
database. Run with uvicorn:

    uvicorn llmstats.ui.server:app --host 127.0.0.1 --port 8080
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from ..collector.db import StatsDB
from ..common.config import LLMStatsConfig, load_config
from ..common.logging import get_logger

_log = get_logger("ui")


# --- Response models --------------------------------------------------------

class StatusResponse(BaseModel):
    healthy_processes: int = 0
    models_loaded: int = 0
    clients_seen: int = 0
    total_tokens: int = 0
    intercept_enabled: bool = False


class ProcessResponse(BaseModel):
    id: int
    observed_at: str
    pid: int
    host: str
    port: int
    is_healthy: int
    cpu_percent: float | None = None
    mem_mb: float | None = None
    gpu_name: str | None = None
    gpu_utilization: float | None = None


class ModelResponse(BaseModel):
    id: int
    observed_at: str
    name: str
    digest: str | None = None
    size_bytes: int | None = None
    context_length: int | None = None
    family: str | None = None
    parameter_size: str | None = None
    quantization: str | None = None
    runner: str | None = None
    expires_at: str | None = None


class ClientResponse(BaseModel):
    id: int
    observed_at: str
    model_id: int
    client_ip: str
    client_host: str | None = None
    request_count: int = 0


class RequestSummaryResponse(BaseModel):
    id: int
    observed_at: str
    model_id: int
    client_ip: str | None = None
    endpoint: str
    request_type: str
    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


# --- App factory ------------------------------------------------------------

def create_app(db: StatsDB, config: LLMStatsConfig) -> FastAPI:
    """Build the FastAPI application with the given DB and config."""
    templates_dir = Path(__file__).parent / "templates"
    templates = Jinja2Templates(directory=str(templates_dir))

    app = FastAPI(title="LLMStats", version="0.1.0")

    @app.get("/", response_class=HTMLResponse)
    async def dashboard(request: Request) -> Response:
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {"request": request, "title": "LLMStats Dashboard"},
        )

    @app.get("/api/status", response_model=StatusResponse)
    async def api_status() -> StatusResponse:
        processes = db.fetchone(
            "SELECT COUNT(*) AS count FROM ollama_processes WHERE is_healthy = 1"
        )
        models = db.fetchone("SELECT COUNT(*) AS count FROM ollama_models")
        clients = db.fetchone(
            "SELECT COUNT(DISTINCT client_ip) AS count FROM ollama_clients"
        )
        tokens = db.fetchone(
            "SELECT COALESCE(SUM(total_tokens), 0) AS total FROM ollama_requests"
        )
        return StatusResponse(
            healthy_processes=processes["count"] if processes else 0,
            models_loaded=models["count"] if models else 0,
            clients_seen=clients["count"] if clients else 0,
            total_tokens=tokens["total"] if tokens else 0,
            intercept_enabled=config.intercept_enabled,
        )

    @app.get("/api/processes")
    async def api_processes(limit: int = 100) -> dict[str, Any]:
        rows = db.fetchall(
            "SELECT * FROM ollama_processes ORDER BY observed_at DESC LIMIT ?",
            (limit,),
        )
        return {"processes": rows}

    @app.get("/api/models", response_model=list[ModelResponse])
    async def api_models(limit: int = 100) -> list[dict[str, Any]]:
        return db.fetchall(
            "SELECT * FROM ollama_models ORDER BY observed_at DESC LIMIT ?",
            (limit,),
        )

    @app.get("/api/clients", response_model=list[ClientResponse])
    async def api_clients(limit: int = 100) -> list[dict[str, Any]]:
        return db.fetchall(
            "SELECT * FROM ollama_clients ORDER BY request_count DESC LIMIT ?",
            (limit,),
        )

    @app.get("/api/requests")
    async def api_requests(limit: int = 100) -> dict[str, Any]:
        rows = db.fetchall(
            "SELECT * FROM ollama_requests ORDER BY observed_at DESC LIMIT ?",
            (limit,),
        )
        return {"requests": rows}

    @app.get("/api/summaries", response_model=list[RequestSummaryResponse])
    async def api_summaries(limit: int = 100) -> list[dict[str, Any]]:
        return db.fetchall(
            "SELECT * FROM ollama_request_summaries ORDER BY total_tokens DESC LIMIT ?",
            (limit,),
        )

    @app.get("/api/timeline")
    async def api_timeline(hours: int = 24) -> dict[str, Any]:
        """Hourly token usage over the last N hours (timeline chart data)."""
        rows = db.fetchall(
            """
            SELECT
                strftime('%Y-%m-%d %H:00:00', observed_at) AS hour,
                SUM(request_count) AS requests,
                SUM(prompt_tokens) AS prompt_tokens,
                SUM(completion_tokens) AS completion_tokens,
                SUM(total_tokens) AS total_tokens
            FROM ollama_request_summaries
            WHERE observed_at >= datetime('now', ? || ' hours')
            GROUP BY hour
            ORDER BY hour
            """,
            (f"-{hours}",),
        )
        return {"timeline": rows, "hours": hours}

    @app.get("/api/timeline/models")
    async def api_timeline_models(hours: int = 24) -> dict[str, Any]:
        """Hourly token usage broken down by model name."""
        rows = db.fetchall(
            """
            SELECT
                strftime('%Y-%m-%d %H:00:00', s.observed_at) AS hour,
                m.name AS model,
                SUM(s.request_count) AS requests,
                SUM(s.total_tokens) AS total_tokens
            FROM ollama_request_summaries s
            JOIN ollama_models m ON m.id = s.model_id
            WHERE s.observed_at >= datetime('now', ? || ' hours')
            GROUP BY hour, m.name
            ORDER BY hour, m.name
            """,
            (f"-{hours}",),
        )
        return {"timeline": rows, "hours": hours}

    @app.get("/api/timeline/clients")
    async def api_timeline_clients(hours: int = 24) -> dict[str, Any]:
        """Hourly token usage broken down by client IP."""
        rows = db.fetchall(
            """
            SELECT
                strftime('%Y-%m-%d %H:00:00', s.observed_at) AS hour,
                s.client_ip AS client,
                SUM(s.request_count) AS requests,
                SUM(s.total_tokens) AS total_tokens
            FROM ollama_request_summaries s
            WHERE s.observed_at >= datetime('now', ? || ' hours')
            GROUP BY hour, s.client_ip
            ORDER BY hour, s.client_ip
            """,
            (f"-{hours}",),
        )
        return {"timeline": rows, "hours": hours}

    @app.get("/api/history/models")
    async def api_history_models(limit: int = 100) -> dict[str, Any]:
        """Historical model observations (name, when observed, context)."""
        rows = db.fetchall(
            """
            SELECT observed_at, name, context_length, family, parameter_size,
                   quantization, runner, size_bytes
            FROM ollama_models
            ORDER BY observed_at DESC
            LIMIT ?
            """,
            (limit,),
        )
        return {"history": rows}

    @app.get("/api/history/processes")
    async def api_history_processes(limit: int = 100) -> dict[str, Any]:
        """Historical process observations (health, CPU, GPU over time)."""
        rows = db.fetchall(
            """
            SELECT observed_at, pid, host, port, is_healthy, cpu_percent,
                   mem_mb, gpu_name, gpu_utilization
            FROM ollama_processes
            ORDER BY observed_at DESC
            LIMIT ?
            """,
            (limit,),
        )
        return {"history": rows}

    @app.post("/api/intercept/enable")
    async def api_intercept_enable() -> dict[str, Any]:
        """Enable interception via daemon."""
        try:
            from ..daemon.intercept import InterceptionManager
            intercept_manager = InterceptionManager(config)
            intercept_manager.enable()
            return {"status": "success", "message": "Interception enabled"}
        except Exception as e:
            _log.error("Failed to enable interception", error=str(e))
            return {"status": "error", "error": str(e)}

    @app.post("/api/intercept/disable")
    async def api_intercept_disable() -> dict[str, Any]:
        """Disable interception via daemon."""
        try:
            from ..daemon.intercept import InterceptionManager
            intercept_manager = InterceptionManager(config)
            intercept_manager.disable()
            return {"status": "success", "message": "Interception disabled"}
        except Exception as e:
            _log.error("Failed to disable interception", error=str(e))
            return {"status": "error", "error": str(e)}

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok"}

    # Backwards-compatible alias.
    @app.get("/health")
    async def health_alias() -> dict[str, Any]:
        return {"status": "ok"}

    return app


def _default_app() -> tuple[FastAPI, StatsDB, LLMStatsConfig]:
    config = load_config()
    db = StatsDB(config.db_path)
    return create_app(db, config), db, config


def get_app() -> FastAPI:
    """Return the default FastAPI app (for uvicorn)."""
    app, _, _ = _default_app()
    return app


# Module-level app for ``uvicorn llmstats.ui.server:app``.
app: FastAPI = get_app()


__all__ = [
    "create_app",
    "get_app",
    "app",
    "StatusResponse",
    "ProcessResponse",
    "ModelResponse",
    "ClientResponse",
    "RequestSummaryResponse",
]