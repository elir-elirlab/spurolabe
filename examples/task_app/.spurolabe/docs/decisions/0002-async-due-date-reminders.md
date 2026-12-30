---
id: ADR-0002
status: accepted
date: 2026-12-10
superseded_by: null
links:
  - REQ-NTF-0001
  - REQ-UI-0003
  - FUNC-API-0003
  - FUNC-NTF-0001
---

# Dispatch due-date reminders asynchronously

## Context
Synchronous outbound notification calls inside `handleTaskCrud` increased write latency and turned transient delivery outages into failed task creation requests.

## Decision
Split reminder dispatch into an asynchronous boundary via `NotifyPort`. `taskApi.dispatchDueReminder` emits a `ReminderEvent`, and `notifier.sendDueDateAlert` handles delivery independently while `webClient.renderReminderBanner` displays the scheduling status.

## Consequences
- Task creation stays responsive and resilient to temporary notification failures.
- Introduces an explicit `ReminderEvent` flow edge between `taskApi` and `notifier` that Spurolabe tracks in both the System Overview and Impact views.
