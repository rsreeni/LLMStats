# Security Policy

## Supported versions

Only the latest released version of LLMStats is supported with security
fixes. See the [releases](https://github.com/llmstats/llmstats/releases)
page for the current version.

## Reporting a vulnerability

Please report security vulnerabilities privately rather than opening a
public issue.

**Email:** security@example.com

**What to include:**

- A description of the issue and its impact.
- Steps to reproduce (a minimal PoC is ideal).
- Affected versions, if known.
- Any mitigation you are aware of.

We will acknowledge receipt within 5 business days and aim to publish
a fix or mitigation within 30 days, sooner for high-severity issues.

## Scope

This project covers the Python application in `src/`. Dependency
vulnerabilities are tracked automatically via `make audit` and the CI
security job (`.github/workflows/ci.yml`).

Out of scope:

- The host operating system, Ollama itself, or the Python runtime.
- Third-party services the application does not control.

## Vulnerability checking

The project runs a periodic dependency audit (requirement 6):

- `make audit` — audits the installed environment.
- `make audit-lock` — audits the pinned `requirements.lock`.
- CI runs both on every push/PR and on a weekly schedule.

## Disclosure policy

We practice coordinated disclosure: we will work with you to understand
the issue and publish a fix, then release a public advisory describing
the fix (not the exploit details) after the patch is available.