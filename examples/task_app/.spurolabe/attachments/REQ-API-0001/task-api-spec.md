# Task API Specification

This attachment documents the **Task CRUD API** contract referenced by `REQ-API-0001`.

## Endpoints

| Method | Path | Purpose | Status |
| --- | --- | --- | --- |
| `POST` | `/tasks` | Create a new task with optional ISO 8601 due date | Implemented |
| `GET` | `/tasks` | List active tasks (supports `?due_date=` filter) | Implemented |
| `PATCH` | `/tasks/{id}` | Transition lifecycle state (`draft` -> `open` -> `in_progress` -> `completed`) | Implemented |
| `POST` | `/tasks/{id}/archive` | Archive a completed task record | Implemented |

## Validation Rules

```json
{
  "title": "min 1 char, max 100 chars (system bound <= 120)",
  "due_date": "optional YYYY-MM-DD ISO 8601 date string",
  "status": "draft | open | in_progress | completed | archived"
}
```

## Review Checklist

- [x] Reject blank titles and titles exceeding `MAX_TITLE_LENGTH`
- [x] Validate `due_date` via `validate_due_date`
- [ ] Enforce strict timezone offset parsing on `due_date` timestamps (tracked as `W3_PARTIAL_SKIP` on `REQ-API-0003`)
