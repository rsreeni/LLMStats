.PHONY: install dev test lint typecheck build clean security audit audit-lock lock

PREFIX ?= /opt/llmstats
PYTHON ?= python3
PIP ?= $(PYTHON) -m pip

install: ## Install to /opt/llmstats
	sudo ./install.sh

dev: ## Run locally without install
	$(PIP) install -e ".[dev]"
	$(PYTHON) -m llmstats.cli.main serve

test: ## Run pytest
	$(PYTHON) -m pytest

lint: ## Run ruff
	$(PYTHON) -m ruff check src tests

typecheck: ## Run mypy
	$(PYTHON) -m mypy src

build: ## Package artifacts
	$(PYTHON) -m build

lock: ## Regenerate requirements.lock from pyproject.toml (pip-tools)
	$(PIP) install --quiet pip-tools
	$(PYTHON) -m piptools compile --output-file=requirements.lock pyproject.toml

audit: ## Audit installed dependencies for known vulnerabilities (req 6)
	$(PIP) install --quiet pip-audit
	$(PYTHON) -m pip_audit .

audit-lock: ## Audit the pinned lockfile for known vulnerabilities
	$(PIP) install --quiet pip-audit
	$(PYTHON) -m pip_audit -r requirements.lock

security: audit audit-lock lint typecheck test ## Run all security checks

clean: ## Remove build artifacts
	rm -rf build dist *.egg-info .pytest_cache .mypy_cache .ruff_cache
	find . -type d -name __pycache__ -exec rm -rf {} +