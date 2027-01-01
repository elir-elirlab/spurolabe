# Changelog

All notable changes to **Spurolabe** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.1] - 2027-01-02

### Added
- Dedicated **Line Coverage** KPI card in the Summary view (shown when dynamic coverage reports are enabled) with floored coverage percentage, progress bar, covered/total line counts, uncovered function count, and direct jump to the Verification tab pre-filtered to `Uncovered`.
- `Partial` (`一部未追跡`) file traceability status in the Files tab for tracked implementation files that still contain unmodeled `U1`–`U3` findings (excluding `U4_UNCOVERED_BEHAVIOR`), along with directory breakdown and a dedicated Partially Tracked Files section.

### Changed
- Narrowed `workspace_files[].role` in Common IR (`ir.schema.json`, `service.py`, `frontend/src/types/ir.ts`) and the Files tab exclusively to product files (`impl`, `test`, `asset`), excluding `.spurolabe` metadata (`model`, `decision`, `attachment`) from file-level tracking ratios and badges while keeping related ADR reverse lookup for `impl`/`test` files.
- Reordered the Summary KPI grid into a max-4-column systems-engineering flow (`Use Cases` → `Requirement Verification` → `Implementation Traceability` → `Model & Link Health`, followed by `Code Tracking` → `Test Execution` → `Line Coverage`) and decoupled `Code Tracking` card color from `U4_UNCOVERED_BEHAVIOR`.
- Floored `attribution_ratio` (integer basis points) and displayed percentages across CLI, Summary, and Verification views so values never round up to `100%` while unmodeled symbols or uncovered lines remain.
- Enabled automatic `macos-latest` and `windows-latest` CI test and wheel verification jobs in `.github/workflows/ci.yml`.

### Fixed
- Treated implementation files whose executable symbols are all inline-ignored via symbol-level `@spurolabe-ignore` as `ignored` across the attribution engine (`ignored_files`, no false `U1_UNMODELED_FILE`), `workspace_files` (`ignore_reason="inline"`), and Files tab.
- Used `ignored_symbols` instead of inline override count in the Summary `Code Tracking` KPI stacked bar width calculation.
- Excluded `examples` from dogfooding self-traceability scanning in `.spurolabe/config.toml`.

## [0.1.0] - 2026-12-30

Initial public alpha release of **Spurolabe** (`spurolabe`).

### Added

#### Core Analysis & Traceability Engine
- SysML v2 model parsing via `opensysml` (`>=0.14.0,<0.15.0`) supporting components (`part`), port connections, features (`perform action`), state machines, activity flows, hierarchical requirements, review provenance (`[INFERRED]` / `@review`), and structural lint rules (`M1`–`M4`, `W1`–`W5`).
- Source-code `@func` / `@req` comment scanning with Tree-sitter/AST extraction for **Python**, **TypeScript / JavaScript**, **Rust**, and **C++**, plus layout discovery for Go, Java, Kotlin, C#, and Ruby and a generic comment fallback.
- Multi-language symbol-graph bottom-up code attribution (`U0`–`U3` unmodeled code detection) and Cobertura XML / LCOV dynamic coverage integration (`U4_UNCOVERED_BEHAVIOR`).
- JUnit XML test result parsing and matching with 4-state leaf-to-parent requirement rollups (`pass`, `warn`, `fail`, `unlinked`).
- Common IR v0.2.0 JSON Schema validation and semantic `--baseline` diffing with default leaf-requirement regression blocking (opt-out via `--allow-regression`).
- Architecture Decision Records (`decision_paths` / ADR), requirement attachments (`@attach` / `attachment_paths`), and multilingual sidecar locale YAML files (`model_locales` / `locale_paths`).

#### CLI (`spurolabe`)
- Subcommands: `init`, `sync`, `discover`, `check`, `export` (`json` / `html`), `impact` (Git-change and What-If analysis, including `--tests-only`), `dashboard` (loopback-only local server), and `locale sync`.
- Categorized error guidance for `opensysml` / `sysml-grpc` download, verification, permission, and startup failures, including the `OPENSYSML_BINARY` offline override and first-run download notice.

#### Web Dashboard & Single-File HTML Snapshot
- 6-tab React 19 + TypeScript dashboard (`Summary`, `Impact`, `System Overview` with Architecture / Activity Flow / State Machine views, `Requirements`, `Verification`, and `Files`) with an interactive Inspector Drawer.
- Self-contained offline single-file HTML snapshot export (`spurolabe export --format html`).
- Offline English / Japanese UI switching, light and dark themes, and a 4-environment editor deep-link selector (Windows, macOS, Linux, and WSL2 auto-detection across VS Code, Cursor, Antigravity, Windsurf, VS Code Insiders, and Zed).

#### Bundled Agent Skills, Showcase & OSS Governance
- Bundled Agent Skills distributed via `spurolabe init` and `spurolabe sync` (`SKILL.md`, `import_skill/SKILL.md`, modeling rules, and troubleshooting references).
- End-to-end showcase sample workspace under `examples/task_app/` with regression test coverage.
- Apache-2.0 licensing with automated Python and npm third-party license compliance verification (`THIRD_PARTY_LICENSES.txt`, `NOTICE.md`), `CONTRIBUTING.md`, `SECURITY.md`, and GitHub issue/PR templates.

[Unreleased]: https://github.com/elir-elirlab/spurolabe/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/elir-elirlab/spurolabe/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/elir-elirlab/spurolabe/releases/tag/v0.1.0
