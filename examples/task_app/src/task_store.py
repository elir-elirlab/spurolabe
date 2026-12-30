"""Sample in-memory task store and archiver for the TaskApp showcase example."""

from __future__ import annotations


class InMemoryTaskStore:
    """List-backed repository simulating SQLite persistence and task archival."""

    def __init__(self) -> None:
        self._items: list[dict[str, str | None]] = []
        self._archived: list[dict[str, str | None]] = []

    # @func FUNC-STR-0001
    def persist_task(self, item: dict[str, str | None]) -> list[dict[str, str | None]]:
        """Append an active task record and return a shallow copy of stored items."""
        self._items.append(dict(item))
        return list(self._items)

    # @func FUNC-STR-0002
    def archive_completed_tasks(self) -> list[dict[str, str | None]]:
        """Move completed tasks out of the active store into the archive list."""
        remaining: list[dict[str, str | None]] = []
        for item in self._items:
            if item.get("status") == "completed":
                archived_copy = dict(item)
                archived_copy["status"] = "archived"
                self._archived.append(archived_copy)
            else:
                remaining.append(item)
        self._items = remaining
        return list(self._archived)
