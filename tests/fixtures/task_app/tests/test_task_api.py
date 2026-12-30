"""Pytest suite verifying TaskApi requirements for the Spurolabe TaskApp fixture."""

from __future__ import annotations

import pytest

from src.task_api import MAX_TITLE_LENGTH, handle_task_crud


# @req REQ-API-0001
@pytest.mark.parametrize("title", ["Buy milk", "Write specs"])
def test_task_crud(title: str) -> None:
    """Verify task creation returns normalized task fields."""
    created = handle_task_crud(title)
    assert created["title"] == title


# @req REQ-API-0002
def test_title_length_limit() -> None:
    """Verify configured title limit matches the system requirement bound."""
    assert MAX_TITLE_LENGTH <= 120
