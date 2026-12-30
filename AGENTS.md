# AGENTS.md — Spurolabe Development & Contribution Guide

Shared guidelines for AI coding agents and developers building and maintaining Spurolabe (Python backend + React dashboard).

---

## 1. Project Overview & Runtime Environment

Spurolabe (`spurolabe`) is a system visualization and traceability tool that reconciles lightweight SysML v2 models (`.spurolabe/model/*.sysml`), source-code `@func` / `@req` comment tags, and JUnit XML test results to provide CLI gate checks, a local Web dashboard, and standalone single-file HTML snapshots.

- **License** : Apache-2.0 (`pyproject.toml`). Implement UI icons as self-contained inline SVGs, and do not add external assets or third-party dependencies without checking license compatibility.
- **Python** : `>=3.11` (development baseline in `.python-version` is `3.13`).
- **Node.js** : `26` (`.nvmrc` is `26`).
- **OpenSysML SDK** : Uses `opensysml>=0.14.0,<0.15.0`. On first parse, it automatically downloads `sysml-grpc` into `~/.opensysml/bin/sysml-grpc` (for offline environments, set `OPENSYSML_BINARY` to a local binary path).

---

## 2. Repository Layout & Edit Policy

- `src/spurolabe/` : Python package source
  - `cli.py` : Typer CLI exposing `init` / `check` / `export` / `dashboard` subcommands
  - `config.py` / `service.py` / `server.py` : Configuration loader, analysis pipeline orchestration, and FastAPI local server
  - `model/` : `opensysml_adapter.py`, `code_scanner.py`, `junit_parser.py`, `test_matcher.py`, `ir_builder.py`, `diff_engine.py`, `schema_validator.py`
  - `schema/ir.schema.json` : Common IR v0.2.0 JSON Schema
  - `templates/init/` : Starter config, models, and 3-file Agent Skill distributed by `spurolabe init` (`SKILL.md`, `references/modeling-rules.md`, `references/troubleshooting.md`)
- `frontend/src/` : React 19 + TypeScript + Vite dashboard UI
  - `components/`, `i18n/`, `types/`, `utils/`, `App.tsx`, `App.test.tsx`, `index.css`
- `tests/` : `pytest` test suite and polyglot sample app `tests/fixtures/task_app/`
- `.spurolabe/` : Dogfooding configuration, model, and reports for Spurolabe itself
- `.github/workflows/ci.yml` : Python (`3.11` / `3.13`) & Node.js `26` CI and wheel verification workflow

### Do Not Edit Built Assets Directly
The directories below contain `.gitignore`d build outputs. **Never edit files inside them directly** — always modify `frontend/src/` and regenerate via `npm --prefix frontend run build:all`:

- `src/spurolabe/dashboard/static/`
- `src/spurolabe/templates/snapshot/`

---

## 3. Build, Test & Verification Commands

For initial setup, create `.venv`, run `pip install -e ".[dev]"`, and run `npm --prefix frontend install`.

### Frontend (React / TypeScript)
```bash
# ESLint static check
npm --prefix frontend run lint

# Prettier formatting check (auto-format with `npm --prefix frontend run format`)
npm --prefix frontend run format:check

# Vitest unit tests (writes JUnit XML to .spurolabe/reports/junit/vitest.xml)
npm --prefix frontend run test -- --reporter=default --reporter=junit --outputFile=../.spurolabe/reports/junit/vitest.xml

# Type-check (tsc -b) + build static serving assets and single-file HTML snapshot template
npm --prefix frontend run build:all
```

Note: After modifying `frontend/src/`, always run `npm --prefix frontend run build:all` **before** running `pytest` or `spurolabe dashboard`.

### Backend (Python) & Self-Check
```bash
# Python lint & format check (Ruff)
.venv/bin/ruff check .
.venv/bin/ruff format --check .

# Python static type check (Pyright)
.venv/bin/pyright

# Python unit & integration tests (writes JUnit XML to .spurolabe/reports/junit/pytest.xml)
.venv/bin/pytest -v --junitxml=.spurolabe/reports/junit/pytest.xml

# Spurolabe self-traceability gate (use --strict to fail on unlinked leaf requirements)
.venv/bin/spurolabe check
.venv/bin/spurolabe check --strict

# Optional semantic Diff comparison against a baseline snapshot
.venv/bin/spurolabe export --format json --output .spurolabe/reports/baseline.json
.venv/bin/spurolabe check --baseline .spurolabe/reports/baseline.json
```

### Wheel Packaging & License Verification
Whenever you change `pyproject.toml` packaging settings, package layout, or runtime dependencies, run `.venv/bin/python scripts/check_licenses.py` (after `npm --prefix frontend run build:all && npm --prefix frontend run licenses:sync` when frontend dependencies change), build a wheel (`python -m pip wheel --no-deps .`) following `.github/workflows/ci.yml`, and verify that required assets (`ir.schema.json`, `dashboard/static/`, `dashboard/static/THIRD_PARTY_LICENSES.txt`, `templates/snapshot/index.html` with `THIRD-PARTY LICENSES`, `templates/init/`, and `.dist-info/licenses/{LICENSE,NOTICE.md,THIRD_PARTY_LICENSES.txt}`) are included and zero `__pycache__` / `.pyc` entries leak into the archive.

---

## 4. Architecture & Implementation Conventions

1. **Keep Common IR v0.2.0 Synchronized Across Three Places** :
   - When modifying IR fields or structure, update `src/spurolabe/schema/ir.schema.json`, `src/spurolabe/model/ir_builder.py`, and `frontend/src/types/ir.ts` together, ensuring both `schema_validator.py` and `tsc -b` pass.
2. **CSS Design Tokens & Theme Support** :
   - Use semantic CSS variables in `frontend/src/index.css` (using the `rem`-based `--font-2xs` through `--font-2xl` scale for typography) and **do not add hardcoded `px` `font-size` values** .
   - Maintain clear contrast in both light (`:root`) and dark (`:root[data-theme='dark']`) themes.
3. **i18n Key Parity** :
   - `frontend/src/i18n/index.ts` enforces compile-time key parity between `en.json` and `ja.json`. Always update `frontend/src/i18n/en.json` and `frontend/src/i18n/ja.json` together when adding, removing, or renaming UI text.
4. **Synchronize Bundled Templates & Docs** :
   - When changing CLI subcommands, linter rules (`M1`–`M4` / `W1`–`W5`), config keys, or modeling rules, review and update `src/spurolabe/templates/init/` (`SKILL.md`, `references/modeling-rules.md`, `references/troubleshooting.md`, `config.toml`, `system.sysml`, `system.ja.sysml`) and `README.md` as needed.
5. **Explicit Package Data** :
   - `pyproject.toml` sets `include-package-data = false`. Explicitly register any new distributable non-Python assets under `[tool.setuptools.package-data]`.
6. **Loopback-Only Local Server** :
   - Keep the `dashboard` server (`server.py`) bound strictly to loopback addresses (`127.0.0.1`, `localhost`, `::1`).

---

## 5. In-Repo Dogfooding Rules (`.spurolabe/`)

Spurolabe dogfoods `.spurolabe/` to manage its own traceability. **Apply `src/spurolabe/templates/init/SKILL.md` to all development in this repository** (along with its on-demand references `src/spurolabe/templates/init/references/modeling-rules.md` and `src/spurolabe/templates/init/references/troubleshooting.md`). This governs the full workflow: baseline snapshots (`--baseline`), model-first updates in `.spurolabe/model/system.sysml`, `@func` / `@req` tagging across implementation and test files, JUnit XML generation, and the `spurolabe check` Definition of Done gate.

- **Project Configuration (`.spurolabe/config.toml`)** :
  - `model_language = "en"` : Maintain element names, `doc /* ... */` blocks, and comments inside `.spurolabe/model/system.sysml` in canonical English (unquoted ASCII identifiers, single-quoted `<'REQ-...'>` / `<'FUNC-...'>` short names).
  - `model_locales = ["ja"]` / `locale_paths = [".spurolabe/locales"]` : Keep Japanese sidecar translations synchronized in `.spurolabe/locales/ja.yaml` via `.venv/bin/spurolabe locale sync` whenever `.spurolabe/model/system.sysml` changes.
  - `src_paths = ["src/spurolabe", "frontend/src"]` : Attach `@func FUNC-...` directly above primary implementing symbols (repeating `@func` on consecutive lines for shared components).
  - `test_paths = ["tests"]` : Attach `@req REQ-...` targeting **leaf requirements only** (repeat `@req` for multiple IDs rather than comma-separating).
  - `junit_xml = [".spurolabe/reports/junit/*.xml"]` : Aggregates both `pytest.xml` and `vitest.xml`.
  - `strict = false` : Allows planned `unlinked` requirements during active development (`--strict` enforces 100% test linkage).
- **Minimal SysML Constraints** :
  - Attach IDs (`<'REQ-...'>`, `<'FUNC-...'>`) strictly on **Usages** (`part`, `perform action`, `state`, `requirement`) and **never** on `def` (`M1_ID_ON_DEFINITION`).
  - Under OpenSysML `0.14.0`, use `item def` for port payloads, `if cond ? a else b` for conditional expressions, guard loop transitions inside `state def` with `accept <Signal>`, and avoid naming any state `done`.
- **Ignored Generated Reports** : `.spurolabe/reports/junit/*.xml`, `.spurolabe/reports/coverage/*`, and `.spurolabe/reports/baseline.json` are `.gitignore`d and must not be committed.

---

## 6. Definition of Done & Guardrails

- **Code Quality & Comments** :
  - Preserve existing docstrings and explanatory comments; never delete comments just to shorten code. Document non-obvious design intent ("why") with clear English comments.
  - Reuse existing helpers, theme tokens, and test patterns instead of duplicating logic.
- **Required Pre-Completion Checks** :
  - Depending on the files changed, run `npm --prefix frontend run lint`, `npm --prefix frontend run format:check`, Vitest, `npm --prefix frontend run build:all`, `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .`, `.venv/bin/pyright`, `.venv/bin/pytest`, and `.venv/bin/spurolabe check`, and report observed results accurately (including any checks not run).
- **No Unapproved Commits or Destructive Commands** :
  - Never run `git commit` or `git push` unless explicitly instructed by the user.
  - Never run destructive commands such as `git reset --hard` or `rm -rf`.
