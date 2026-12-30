---
id: ADR-0001
status: accepted
date: 2026-12-01
superseded_by: null
links:
  - REQ-STR-0001
  - REQ-STR-0002
  - FUNC-STR-0001
  - FUNC-STR-0002
---

# Use SQLite for local task persistence and archival

## Context
The showcase TaskApp needs durable storage for active tasks and an isolated archive for completed records without requiring an external database server during local evaluation.

## Decision
Use an embedded SQLite database wrapped behind the `TaskStore` repository boundary (`persistTasks` and `archiveCompletedTasks`). In-memory fakes implement the same interface for fast unit tests.

## Consequences
- Zero external infrastructure is required to run examples or CI checks.
- Moving to PostgreSQL later stays localized inside `TaskStoreDef` without affecting API or UI contracts.
