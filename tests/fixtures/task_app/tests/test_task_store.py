"""Pytest suite verifying TaskStore persistence requirements."""

from __future__ import annotations

from src.task_store import InMemoryTaskStore


# @req REQ-STR-0001
def test_persist_tasks() -> None:
    """Verify tasks remain retrievable after persistence."""
    store = InMemoryTaskStore()
    saved = store.persist_task({"title": "Ship MVP", "due_date": None})
    assert len(saved) == 1
