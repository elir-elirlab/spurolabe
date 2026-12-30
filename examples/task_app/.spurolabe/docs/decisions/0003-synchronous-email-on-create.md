---
id: ADR-0003
status: superseded
date: 2026-11-20
superseded_by: ADR-0002
links:
  - REQ-NTF-0001
  - FUNC-API-0001
---

# Send email reminders synchronously during task creation

## Context
An initial prototype needed the simplest possible way to notify task owners as soon as a task with a due date was saved.

## Decision
Send reminder emails directly inside the task creation API handler before returning the HTTP response.

## Consequences
- Simple to prototype initially with a single component.
- Superseded by ADR-0002 because network latency and retries blocked task writes and coupled API availability to email delivery.
