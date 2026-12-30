"""Pytest suite verifying TaskStore persistence and archival requirements."""

from __future__ import annotations

from src.task_store import InMemoryTaskStore


# @req REQ-STR-0001
def test_persist_tasks() -> None:
    """Verify active tasks remain retrievable after persistence."""
    store = InMemoryTaskStore()
    saved = store.persist_task({"title": "Ship v0.1.0", "due_date": None, "status": "open"})
    assert len(saved) == 1


# @req REQ-STR-0002
def test_archive_completed_tasks() -> None:
    """Verify completed tasks move into archive storage."""
    store = InMemoryTaskStore()
    store.persist_task({"title": "Draft ADR", "due_date": None, "status": "completed"})
    archived = store.archive_completed_tasks()
    assert len(archived) == 1
    assert archived[0]["status"] == "archived"
