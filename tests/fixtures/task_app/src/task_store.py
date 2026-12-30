"""Sample in-memory task persistence module for the Spurolabe TaskApp fixture."""

from __future__ import annotations


class InMemoryTaskStore:
    """Simple list-backed store simulating task persistence."""

    def __init__(self) -> None:
        self._items: list[dict[str, str | None]] = []

    # @func FUNC-STR-0001
    def persist_task(self, item: dict[str, str | None]) -> list[dict[str, str | None]]:
        """Append a task record and return a shallow copy of stored items."""
        self._items.append(dict(item))
        return list(self._items)
