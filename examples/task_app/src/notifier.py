"""Sample asynchronous notification worker for the TaskApp showcase example."""

from __future__ import annotations


# @func FUNC-NTF-0001
def send_due_date_alert(event: dict[str, str]) -> dict[str, str]:
    """Format and simulate delivery of an asynchronous due-date reminder alert."""
    return {
        "status": "sent",
        "channel": event["channel"],
        "message": f"Reminder: '{event['title']}' is due on {event['due_date']}.",
    }
