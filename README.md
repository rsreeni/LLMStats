# LLMStats

LLMStats monitors local Ollama instances and surfaces model usage statistics through a
local SQLite database and a web dashboard.

## Features

- **Zero-config monitoring** — poll Ollama's `/api/ps` to track running processes,
  loaded models, CPU/GPU usage, health, and active clients.
- **Opt-in traffic interception** — transparently reroute Ollama behind a local proxy
  to capture token counts, request types, and per-client usage (requirements 4.5.3,
  4.5.4).
- **SQLite-backed** — all statistics stored in a local database served by a web UI.
- **Least-privilege** — runs as an unprivileged `llmstats` user; only enumerated
  sudo commands and a single file capability are granted.

## Quick start

```bash
# 1. Install (creates /opt/llmstats, the llmstats user, sudoers, systemd unit)
sudo ./install.sh

# 2. Start the daemon
sudo systemctl enable --now llmstats

# 3. Open the dashboard
llmstats ui

# 4. (Optional) Enable traffic interception for token tracking
sudo llmstats intercept enable
```

## Requirements

- Linux with systemd
- Python 3.12+
- Ollama installed and running (or auto-detected)

## Architecture

See `AGENTS.md` for the full architecture and privilege model.

## Development

```bash
make install   # install to /opt/llmstats
make dev       # run locally without install
make test      # pytest
make lint      # ruff
make typecheck # mypy
make build     # package artifacts
```

## Security

The project runs a periodic vulnerability check (requirement 6):

```bash
make audit       # audit the installed dependency set (pip-audit)
make audit-lock  # audit the pinned requirements.lock
make security    # run audit + audit-lock + lint + typecheck + test
```

- **`make audit`** — audits the currently-installed environment against
  known-vulnerability databases (OSV + GitHub Advisory Database).
- **`make audit-lock`** — audits the pinned `requirements.lock`, so
  newly-discovered vulnerabilities in already-released versions are
  surfaced even when no code changes are made.
- **CI** runs both on every push/PR and on a weekly schedule
  (`.github/workflows/ci.yml`).

To regenerate the lockfile:
```bash
make lock   # uses pip-tools to compile requirements.lock from pyproject.toml
```

## Roadmap

- macOS support (launchctl, `log show`, `pf` port forwarding)
- Windows support (Windows Service, Event Log, `netsh portproxy`)
- Homebrew formula
- AUR package

## License

MIT