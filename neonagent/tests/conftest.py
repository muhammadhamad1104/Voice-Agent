"""Shared test fixtures."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _force_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure all tests run in dry-run mode – no real side effects."""
    monkeypatch.setenv("DRY_RUN", "true")


@pytest.fixture
def trace_id() -> str:
    return "test-trace-0001"
