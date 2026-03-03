# NeonAgent – Makefile (Windows-compatible via `make` or use the PowerShell equivalents)
# Install GNU Make for Windows or use the `ps:` prefix commands directly.

.PHONY: install dev test lint format run dry-run overlay clean

# ── Setup ────────────────────────────────────────────────────────────────────

install:
	pip install -e .

dev:
	pip install -e ".[dev]"

# ── Run ──────────────────────────────────────────────────────────────────────

run:
	python -m neonagent

dry-run:
	python neonagent/scripts/dry_run.py

overlay:
	python neonagent/scripts/test_overlay.py

api:
	uvicorn neonagent.api:app --host 127.0.0.1 --port 9300 --reload

# ── Test ─────────────────────────────────────────────────────────────────────

test:
	DRY_RUN=true pytest neonagent/tests/ -v --tb=short

test-unit:
	DRY_RUN=true pytest neonagent/tests/unit/ -v --tb=short

test-integration:
	DRY_RUN=true pytest neonagent/tests/integration/ -v --tb=short -m integration

test-cov:
	DRY_RUN=true pytest neonagent/tests/ -v --cov=neonagent --cov-report=term-missing

# ── Quality ──────────────────────────────────────────────────────────────────

lint:
	ruff check neonagent/

format:
	ruff format neonagent/

typecheck:
	mypy neonagent/

# ── Clean ────────────────────────────────────────────────────────────────────

clean:
	rm -rf __pycache__ .pytest_cache .mypy_cache .ruff_cache *.egg-info dist build
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	rm -f audit.db
