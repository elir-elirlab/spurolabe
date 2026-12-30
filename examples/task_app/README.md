# TaskApp Showcase Workspace

A polyglot (Python + TypeScript) sample application demonstrating all **Spurolabe** modeling, traceability, governance, and visualization features.

## Architecture

- **`webClient`** (`src/web_client.tsx`) : React UI helpers for rendering the task board, filtering by due date, and showing reminder banners.
- **`taskApi`** (`src/task_api.py`) : API layer handling task CRUD, ISO 8601 due-date validation, `maxTitleLength <= 120` constraint, `TaskLifecycle` state machine, and reminder dispatch.
- **`taskStore`** (`src/task_store.py`) : Repository persisting active tasks and archiving completed records.
- **`notifier`** (`src/notifier.py`) : Asynchronous worker formatting and delivering due-date reminder alerts.

## Directory Layout

```text
examples/task_app/
├── .spurolabe/
│   ├── config.toml          # Full latest config (points junit_xml at reports/*.xml)
│   ├── model/system.sysml   # Core Profile v1 + Use Cases + State + Activity Flows + @attach + [INFERRED]
│   ├── docs/decisions/      # ADR-0001..0003 (accepted + superseded history)
│   ├── attachments/         # Markdown, JSON, shared policy, and PNG wireframe
│   └── reports/             # Standard managed .gitignore/.gitkeep
├── reports/                 # Tracked sample JUnit XML reports (pytest.xml, vitest.xml)
├── src/                     # Python + TypeScript implementation with @func tags
├── tests/                   # pytest + Vitest suites with @req tags
└── baseline.json            # Portable previous-sprint IR snapshot for --baseline demos
```

See [../README.md](../README.md) for runnable CLI and dashboard commands.
