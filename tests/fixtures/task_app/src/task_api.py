"""Sample FastAPI task endpoints for the Spurolabe TaskApp fixture."""

from __future__ import annotations

from datetime import date

MAX_TITLE_LENGTH = 100


# @func FUNC-API-0001
def handle_task_crud(title: str, due_date: str | None = None) -> dict[str, str | None]:
    """Create a validated task payload for API responses."""
    cleaned = title.strip()
    if not cleaned or len(cleaned) > MAX_TITLE_LENGTH:
        raise ValueError("Invalid task title length.")
    if due_date is not None:
        validate_due_date(due_date)
    return {"title": cleaned, "due_date": due_date}


# @func FUNC-API-0002
def validate_due_date(raw_due_date: str) -> date:
    """Parse and validate an ISO 8601 due date string."""
    return date.fromisoformat(raw_due_date)
