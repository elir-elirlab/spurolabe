# Spurolabe Showcase Examples

This directory contains runnable demo workspaces showcasing every feature of **Spurolabe** without affecting internal pytest fixtures under `tests/fixtures/`.

## Available Examples

- [task_app/](task_app/README.md) : Full-feature English showcase (`model_language = "en"`) combining Python (`pytest`) and TypeScript (`Vitest`).

## Quick Try Commands

Run from the repository root:

```bash
# 1. Default CI gate check (exit 0; shows AI-inferred and unlinked notes, zero diagnostics)
spurolabe check --workspace examples/task_app

# 2. Strict CI gate check (exit 1 because REQ-UI-0002 is intentionally unlinked)
spurolabe check --strict --workspace examples/task_app

# 3. Semantic Diff check against the bundled previous-sprint baseline
spurolabe check --baseline examples/task_app/baseline.json --workspace examples/task_app

# 4. Launch the interactive local Web dashboard (http://127.0.0.1:8765)
spurolabe dashboard --workspace examples/task_app

# 5. Launch the dashboard with Baseline Diff enabled in Summary
spurolabe dashboard --baseline examples/task_app/baseline.json --workspace examples/task_app

# 6. Export a standalone single-file HTML snapshot
spurolabe export --format html --output /tmp/taskapp-showcase.html --baseline examples/task_app/baseline.json --workspace examples/task_app
```

## Feature Tour (`examples/task_app/`)

| Feature | Where to Inspect | What Is Included |
| --- | --- | --- |
| **Use Cases** | **System Overview -> Use Cases** | `UC-TSK-0001` (`manageTasksAndDueDates`) and `UC-TSK-0002` (`notifyUpcomingDeadlines`) with Actors `TeamMember` and `ReminderScheduler` |
| **Activity Flow** | **System Overview -> Activity** | `CreateAndNotifyTaskFlow` (`decide` / `merge` / `fork` / `join` + `flow of` edges) and `CompleteAndArchiveTaskFlow` (`[INFERRED]`) |
| **State Machine** | **System Overview -> State** | 5-state `TaskLifecycle` (`draft` -> `open` -> `in_progress` -> `completed` <-> `open` -> `archived`) owned by `taskApi` |
| **Design Decisions (ADR)** | **Summary / Requirements / Impact** | `ADR-0001` (`accepted`), `ADR-0002` (`accepted`), and `ADR-0003` (`superseded` by `ADR-0002`) under `.spurolabe/docs/decisions/` |
| **Attachments (`@attach`)** | **Requirements -> Inspector** | Markdown spec & JSON sample (`REQ-API-0001`), PNG wireframe (`REQ-UI-0001`), and shared policy (`REQ-NTF-0001` / `REQ-UI-0003`) |
| **`[INFERRED]` Review** | **Summary / Requirements / CLI** | 3 AI-inferred elements (`REQ-UI-0003`, `REQ-NTF-0001`, `FUNC-UI-0003`) plus inferred `CompleteAndArchiveTaskFlow` |
| **Impact Analysis** | **Impact** | What-If selection on `taskApi` or `FUNC-API-0001` shows 1-hop upstream/downstream neighbors, Activity subgraph, `TaskLifecycle` state machine, and related ADRs |
| **Baseline Diff** | **Summary / CLI `--baseline`** | Bundled `baseline.json` demonstrates requirement/function/test/node/connection additions, `unlinked -> pass` improvement (`REQ-STR-0002`), and `[INFERRED]` confirmation (`REQ-STR-0001`) |
