"""Pytest suite verifying Notifier due-date reminder requirements."""

from __future__ import annotations

from src.notifier import send_due_date_alert


# @req REQ-NTF-0001
def test_send_due_date_alert() -> None:
    """Verify due-date reminder alerts format the expected delivery payload."""
    result = send_due_date_alert(
        {
            "title": "Publish release notes",
            "due_date": "2026-12-31",
            "channel": "email",
        }
    )
    assert result["status"] == "sent"
    assert "Publish release notes" in result["message"]
