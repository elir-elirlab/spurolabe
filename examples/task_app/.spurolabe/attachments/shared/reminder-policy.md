# Shared Reminder Delivery Policy

Shared policy attached to both `REQ-NTF-0001` (backend alert delivery) and `REQ-UI-0003` (UI reminder banner).

## Delivery Guidelines

- **Async first** : Task creation must never fail solely because a reminder cannot be delivered immediately.
- **Lead time** : Alerts are scheduled 24 hours before `due_date` when a due date is present.
- **Retry budget** : Transient delivery errors retry up to 3 times with exponential backoff.
- **UI transparency** : The board header displays a concise status banner summarizing queued alerts so users can confirm reminders are active.

## Related Decision

See `ADR-0002` (`0002-async-due-date-reminders.md`) for the architectural rationale replacing synchronous email delivery (`ADR-0003`).
