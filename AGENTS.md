# LLMStats — Agent Instructions

## Project

LLMStats monitors local Ollama instances and surfaces model usage statistics through a
local SQLite database and a web dashboard. It is a **Linux-first, cross-platform
expandable** application.

## Architecture

```
src/
├── common/     # config, logging, schema, platform detection
├── collector/  # reads journald + polls /api/ps, writes SQLite
├── proxy/      # HTTP interceptor that captures token counts
├── daemon/     # coordination, interception, privilege escalation
├── ui/         # web dashboard (serves SQLite)
└── cli/        # user-facing command (llmstats)
packaging/
├── systemd/llmstats.service
├── sudoers/llmstats
└── install.sh
tests/
```

## Privilege model (Linux)

- Runtime user: `llmstats` (system user, no login, no shell)
- Journal access: `systemd-journal` group
- Port 11434 binding: `cap_net_bind_service` file capability on `llmstats-proxy`
- Service control: narrow `/etc/sudoers.d/llmstats` (only enumerated commands)
- Data: `/var/lib/llmstats` (DB), `/var/log/llmstats` (logs)

## Commands

```bash
make install      # install to /opt/llmstats
make dev          # run locally without install
make test         # pytest
make lint         # ruff
make typecheck    # mypy
make build        # package artifacts
```

## Conventions

- Python 3.12+, stdlib + minimal deps (httpx, pydantic, sqlite3, rich)
- No malicious/suspicious dependencies
- Type hints required; `mypy --strict` enforced
- Keep platform-specific code isolated in `common/platform.py`
- Interception is opt-in; default mode is read-only monitoring