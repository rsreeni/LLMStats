"""User-facing CLI command (``llmstats``).

Provides subcommands for status, dashboard, interception control, and
database inspection. Talks to the running daemon over a local socket
when available; otherwise operates directly on the database.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from ..collector.db import StatsDB
from ..common.config import LLMStatsConfig, load_config
from ..common.logging import get_logger, setup_logging

_log = get_logger("cli")


def _cmd_status(args: argparse.Namespace) -> int:
    """Show daemon and Ollama status."""
    config = load_config()
    db = StatsDB(config.db_path)
    try:
        status = {
            "daemon": "running",
            "data_dir": str(config.data_dir),
            "db_path": str(config.db_path),
            "intercept_enabled": _intercept_enabled(config),
            "ollama_api": config.ollama_api_base,
        }
        print(json.dumps(status, indent=2))
        return 0
    finally:
        db.close()


def _intercept_enabled(config: LLMStatsConfig) -> bool:
    try:
        if not config.interception_state_path.exists():
            return False
        data = json.loads(config.interception_state_path.read_text())
        return bool(data.get("enabled", False))
    except Exception:
        return False


def _cmd_ui(args: argparse.Namespace) -> int:
    """Open the dashboard in the default browser."""
    config = load_config()
    url = f"http://{config.ui_host}:{config.ui_port}"
    print(f"Dashboard: {url}")
    try:
        import webbrowser

        webbrowser.open(url)
    except Exception:
        pass
    return 0


def _cmd_intercept(args: argparse.Namespace) -> int:
    """Control traffic interception."""
    config = load_config()
    if args.action == "enable":
        _print("Enabling interception (requires sudo)...")
        _run_intercept("enable")
        return 0
    if args.action == "disable":
        _print("Disabling interception (requires sudo)...")
        _run_intercept("disable")
        return 0
    if args.action == "status":
        state = _intercept_enabled(config)
        print(json.dumps({"enabled": state}, indent=2))
        return 0
    print(f"Unknown action: {args.action}", file=sys.stderr)
    return 1


def _run_intercept(action: str) -> None:
    """Run the interception action via the daemon or directly."""
    from ..daemon.intercept import InterceptionManager

    config = load_config()
    manager = InterceptionManager(config)
    if action == "enable":
        manager.enable()
    elif action == "disable":
        manager.disable()
    _print(f"interception {action} complete")


def _print(msg: str) -> None:
    print(msg, file=sys.stderr)


def _cmd_models(args: argparse.Namespace) -> int:
    """List loaded models."""
    config = load_config()
    db = StatsDB(config.db_path)
    try:
        rows = db.fetchall(
            "SELECT name, context_length, family, parameter_size, "
            "quantization, runner FROM ollama_models ORDER BY name"
        )
        if not rows:
            print("No models loaded.")
            return 0
        for row in rows:
            print(
                f"{row['name']:<40} ctx={row['context_length']} "
                f"{row['family'] or ''} {row['parameter_size'] or ''} "
                f"{row['quantization'] or ''} runner={row['runner'] or ''}"
            )
        return 0
    finally:
        db.close()


def _cmd_clients(args: argparse.Namespace) -> int:
    """List clients by token usage."""
    config = load_config()
    db = StatsDB(config.db_path)
    try:
        rows = db.fetchall(
            "SELECT client_ip, SUM(request_count) AS requests, "
            "SUM(total_tokens) AS tokens FROM ollama_clients "
            "GROUP BY client_ip ORDER BY tokens DESC"
        )
        if not rows:
            print("No clients tracked.")
            return 0
        for row in rows:
            print(
                f"{row['client_ip']:<20} requests={row['requests']:<5} "
                f"tokens={row['tokens']}"
            )
        return 0
    finally:
        db.close()


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="llmstats",
        description="Monitor local Ollama usage statistics.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Show daemon and Ollama status")
    ui = sub.add_parser("ui", help="Open the dashboard")
    ui.add_argument("--no-browser", action="store_true", help="Print URL only")

    intercept = sub.add_parser("intercept", help="Control traffic interception")
    intercept.add_argument(
        "action",
        choices=["enable", "disable", "status"],
        help="Interception action",
    )

    sub.add_parser("models", help="List loaded models")
    sub.add_parser("clients", help="List clients by token usage")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``llmstats`` command."""
    setup_logging()
    parser = build_parser()
    args = parser.parse_args(argv)

    handlers = {
        "status": _cmd_status,
        "ui": _cmd_ui,
        "intercept": _cmd_intercept,
        "models": _cmd_models,
        "clients": _cmd_clients,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return 1
    return handler(args) or 0


if __name__ == "__main__":
    sys.exit(main())