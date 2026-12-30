"""Sample API layer for the Spurolabe TaskApp showcase example."""

from __future__ import annotations

from datetime import date

MAX_TITLE_LENGTH = 100


# @func FUNC-API-0001
def handle_task_crud(
    title: str,
    due_date: str | None = None,
    status: str = "open",
) -> dict[str, str | None]:
    """Create or normalize a validated task payload for API responses."""
    cleaned = title.strip()
    if not cleaned or len(cleaned) > MAX_TITLE_LENGTH:
        raise ValueError("Invalid task title length.")
    if due_date is not None:
        validate_due_date(due_date)
    return {"title": cleaned, "due_date": due_date, "status": status}


# @func FUNC-API-0002
def validate_due_date(raw_due_date: str) -> date:
    """Parse and validate an ISO 8601 due date string."""
    return date.fromisoformat(raw_due_date)


# @func FUNC-API-0003
def dispatch_due_reminder(task: dict[str, str | None]) -> dict[str, str] | None:
    """Build an asynchronous reminder event payload when a task has a due date."""
    due_date = task.get("due_date")
    title = task.get("title")
    if not due_date or not title:
        return None
    return {
        "title": title,
        "due_date": due_date,
        "channel": "email",
    }
