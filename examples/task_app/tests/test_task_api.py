"""Pytest suite verifying TaskApi requirements for the TaskApp showcase example."""

from __future__ import annotations

import pytest
from src.task_api import (
    MAX_TITLE_LENGTH,
    dispatch_due_reminder,
    handle_task_crud,
    validate_due_date,
)


# @req REQ-API-0001
@pytest.mark.parametrize("title", ["Buy milk", "Write specs"])
def test_task_crud(title: str) -> None:
    """Verify task creation returns normalized task fields."""
    created = handle_task_crud(title)
    assert created["title"] == title
    assert created["status"] == "open"


# @req REQ-API-0002
def test_title_length_limit() -> None:
    """Verify configured title limit matches the system requirement bound."""
    assert MAX_TITLE_LENGTH <= 120


# @req REQ-API-0003
@pytest.mark.parametrize("case", ["iso_date", "timezone_strict"])
def test_due_date_validation(case: str) -> None:
    """Verify ISO 8601 due date parsing while timezone-strict mode remains pending."""
    if case == "timezone_strict":
        pytest.skip("Strict timezone offset validation pending")
    parsed = validate_due_date("2026-12-31")
    assert parsed.isoformat() == "2026-12-31"
    event = dispatch_due_reminder({"title": "Release", "due_date": "2026-12-31"})
    assert event is not None
