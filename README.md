<p align="center">
  <img src="https://raw.githubusercontent.com/elir-elirlab/spurolabe/main/docs/assets/spurolabe-logo.png" alt="Spurolabe" width="420" />
</p>

<p align="center">
  English | <a href="https://github.com/elir-elirlab/spurolabe/blob/main/README.ja.md">日本語</a>
</p>

> **Know what your AI built.**
> A system visualization and traceability tool that helps developers keep a clear grasp of architecture, requirements, implementation, and test evidence—even as AI coding agents keep writing code.

`spurolabe` reconciles lightweight SysML v2 models maintained by AI agents (`.spurolabe/model/*.sysml`), `@func` / `@req` comment tags in real source code, and JUnit XML test results from real test runners into **CLI gate checks**, a **local Web dashboard**, and **standalone single-file HTML snapshots**.


<p align="center">
  <img src="https://raw.githubusercontent.com/elir-elirlab/spurolabe/main/docs/assets/screen-overview.png" alt="Spurolabe Dashboard Overview" width="960" />
</p>


---

## 1. What is Spurolabe?

### Problems Solved
As AI-assisted development accelerates, teams commonly lose track of:

- Overall system architecture and how components connect.
- Which requirements are implemented and which tests are missing or failing.
- Past design decisions and constraints, leading to contradictory edits.

### Three Design Principles
1. **Zero modeling effort for users**: You do not need to hand-write SysML v2. Bundled Agent Skills guide AI coding agents to maintain and update the model.
2. **Evidence over AI claims**: Only real `@func` / `@req` code tags and actual JUnit XML results count as verification evidence—never an AI agent's self-report.
3. **Simple outside, rigorous inside**: Internally, models are validated with `opensysml` and structural lint rules; externally, the dashboard presents clear views across **Use Cases**, **Components**, **Features**, **Requirements**, and **Test Cases**.

### 6 Dashboard Views
- **Summary**: Project KPIs, V&V health overview, Use Case verification summary, Baseline Diff summary, `[INFERRED]` AI review queue, Architecture Decision Records (ADRs), and code attribution coverage.
- **Impact**: Change impact analysis driven by Git changes (`--git-base`), Baseline Diff, or interactive What-If selection—highlighting affected use cases and actors, 1-hop architecture/activity neighbors, affected requirements, tests to rerun, and related ADRs.
- **System Overview**: Four interactive sub-views:
  - **Use Cases**: Per-UseCase 3-column focus diagram (Actors → System Boundary with primary and `<<include>>` Use Cases → allocated Requirements and linked Activity Flows) plus a filterable List mode with an Actor dropdown, search, and one-click jump to the diagram.
  - **Architecture**: Component composition, port connections, and feature placement built with `@xyflow/react` and `@dagrejs/dagre` (supports drag layout persistence in `localStorage`, layout reset, snippets, and editor deep links).
  - **Activity Flow**: Control and data flow diagrams featuring `decide` / `merge` / `fork` / `join` nodes and `flow of` edges.
  - **State Machine**: Component state lifecycles and guarded transitions.
- **Requirements**: Collapsible requirement tree, 4-state badges (`pass` / `warn` / `fail` / `unlinked`), 3-evidence badges (`Model` / `Impl` / `Test`), `@attach` requirement attachment preview (Markdown / JSON / images), and side-by-side `@func` implementation vs `@req` test inspection.
- **Verification**: JUnit XML test execution results, attention filters, structural model diagnostics, and orphan code link listings.
- **Files**: Bottom-up multi-language symbol-graph code attribution (`U0`–`U3` unmodeled code detection) and Cobertura XML / LCOV dynamic coverage (`U4_UNCOVERED_BEHAVIOR`) explorer.


| Summary | Impact |
| - | - |
| ![Summary](https://raw.githubusercontent.com/elir-elirlab/spurolabe/main/docs/assets/screen-summary.png) | ![Impact](https://raw.githubusercontent.com/elir-elirlab/spurolabe/main/docs/assets/screen-impact.png) |

| System Overview | Requirements |
| - | - |
| ![System Overview](https://raw.githubusercontent.com/elir-elirlab/spurolabe/main/docs/assets/screen-overview.png) | ![Requirements](https://raw.githubusercontent.com/elir-elirlab/spurolabe/main/docs/assets/screen-requirements.png) |

| Verification | Files |
| - | - |
| ![Verification](https://raw.githubusercontent.com/elir-elirlab/spurolabe/main/docs/assets/screen-verification.png) | ![Files](https://raw.githubusercontent.com/elir-elirlab/spurolabe/main/docs/assets/screen-files.png) |


### Additional Highlights
- **Interactive Inspector Drawer**: Resizable side panel showing details, provenance, ADRs, attachments, snippets, and editor links for any selected use case, actor, node, feature, requirement, test, state, or activity node.
- **Offline Single-File HTML Snapshot**: Export a self-contained HTML report with no server required (`spurolabe export --format html`).
- **Offline Localization & Themes**: Instant EN / JA UI switching and light / dark themes.
- **4-Environment Editor Deep Links**: Switch between **VS Code**, **Cursor**, **Antigravity**, **Windsurf**, **VS Code Insiders**, and **Zed** with `Auto` / `Local` / `WSL2` connection modes (auto-detecting `WSL_DISTRO_NAME` in live mode).
- **ADRs, Attachments & Multilingual Models**: Track design decisions (`decision_paths`), preview requirement attachments (`@attach` / `attachment_paths`), and manage sidecar model translations (`model_locales` / `spurolabe locale sync`).
- **Semantic Baseline Diff**: Compare snapshots across commits or sprints with `--baseline`, blocking leaf-requirement regressions by default.

---

## 2. Installation & Requirements

### Quick Install

```bash
# Install with pip
pip install spurolabe

# Or install as an isolated CLI tool with uv / pipx
uv tool install spurolabe
pipx install spurolabe
```

Verify installation:

```bash
spurolabe --version
spurolabe --help
```

To build a wheel (`.whl`) or develop from source, see [Section 7: Development, Contributing, Security & License](#7-development-contributing-security--license).

### Prerequisites
- **Python 3.11 or newer**
- **First-run network access (or offline binary override)**: On first parse, `opensysml` automatically downloads the `sysml-grpc` binary (~59 MB) into `~/.opensysml/bin/sysml-grpc`. Subsequent runs work offline. In air-gapped environments, set `OPENSYSML_BINARY=/path/to/sysml-grpc`.

### Supported Languages
Traceability works with any test runner capable of exporting **JUnit XML**. Language support is grouped into three tiers:

| Support Level | Languages | Capabilities |
| --- | --- | --- |
| **Full Support** | **Python** (`.py`, `.pyi`)<br>**TypeScript / JavaScript** (`.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`)<br>**Rust** (`.rs`)<br>**C++** (`.cpp`, `.cc`, `.cxx`, `.hpp`, `.hh`, `.hxx`, `.h`) | `@func` / `@req` extraction, symbol and test name resolution, block-level snippets (up to 40 lines), `tree-sitter` **multi-language symbol-graph bottom-up attribution (`U0`–`U3`)**, Cobertura XML / LCOV **dynamic coverage (`U4_UNCOVERED_BEHAVIOR`)**, `spurolabe discover` detection, and JUnit XML matching (`pytest`, `Vitest`, `Jest`, `cargo nextest`, GoogleTest, etc.). |
| **`discover` Layout Detection** | **Go** (`.go`), **Java** (`.java`), **Kotlin** (`.kt`), **C#** (`.cs`), **Ruby** (`.rb`) | Layout and language detection in `spurolabe discover` and `spurolabe init` (including Go `func` and Java / Kotlin / C# type extraction). Dedicated `CodeScanner` syntax extraction is not yet implemented, so scanning uses the fallback below. |
| **Generic Comment Fallback** | Any text language supporting `#` / `//` / `/*` / `*` comments | Recognizes `@func` / `@req` tags outside excluded paths. Symbol names are not extracted, so JUnit XML matching is skipped (`not_executed`) and snippets use a fixed line window (2 lines above to 10 lines below). |

---

## 3. Quick Start

### A. Adopt in Your Project (New or Existing)

1. Initialize Spurolabe at the root of your project (auto-detects existing `src` / `tests` layouts and installs two Agent Skills under `.agents/skills/` by default):

```bash
cd /path/to/your-project
spurolabe init
```

2. Build or update your model (`.spurolabe/model/system.sysml`) and source/test tags:
   - **Existing projects**: Run `spurolabe discover --format summary` to inspect project structure, or invoke the bundled `spurolabe-import` skill (`/spurolabe-import` in Claude Code / Cursor, `$spurolabe-import` in Codex CLI, or natural language in other agents) for the 4-step bootstrap workflow (discover → read-only model proposal → `@func` / `@req` tagging → baseline capture).
   - Elements inferred by AI from code carry `doc /* [INFERRED: <source>] ... */` and stay surfaced with an AI-inferred badge, filter, and `spurolabe check` note until reviewed and confirmed.
   - **Ongoing development**: Use the bundled `spurolabe` skill to keep `.sysml` and `@func` / `@req` tags synchronized with each feature change.
3. Generate JUnit XML reports under `.spurolabe/reports/junit/`:

```bash
# Python
pytest --junitxml=.spurolabe/reports/junit/pytest.xml

# TypeScript / Vitest
vitest run --reporter=junit --outputFile=.spurolabe/reports/junit/vitest.xml
```

4. Run the verification gate and open the dashboard:

```bash
spurolabe check
spurolabe dashboard
```

### B. Try the Bundled Showcase (`examples/task_app`)

The repository includes a polyglot Python (`pytest`) + TypeScript (`Vitest`) showcase at [examples/task_app](https://github.com/elir-elirlab/spurolabe/tree/main/examples/task_app) demonstrating **Use Cases, Activity Flow, State Machine, ADRs, `@attach`, `[INFERRED]`, Impact Analysis, and `--baseline` Diff**. See [examples/README.md](https://github.com/elir-elirlab/spurolabe/blob/main/examples/README.md) for a guided tour.

```bash
# 1. Default CI gate check (exit 0; --strict exits 1 on the intentionally unlinked requirement)
spurolabe check --workspace examples/task_app
spurolabe check --strict --workspace examples/task_app

# 2. Semantic Diff check against the bundled baseline
spurolabe check --baseline examples/task_app/baseline.json --workspace examples/task_app

# 3. Launch the local Web dashboard (http://127.0.0.1:8765)
spurolabe dashboard --baseline examples/task_app/baseline.json --workspace examples/task_app

# 4. Export a standalone offline single-file HTML snapshot
spurolabe export --format html --output /tmp/taskapp-dashboard.html --baseline examples/task_app/baseline.json --workspace examples/task_app
```

---

## 4. Core Workflows

### 4.1 Bundled Agent Skills
`spurolabe init` installs two Agent Skills (`spurolabe` for day-to-day modeling/traceability and `spurolabe-import` for onboarding existing codebases):

- `--target agents` (default): `.agents/skills/`
- `--target claude`: `.claude/skills/`
- `--target codex`: `.codex/skills/`
- `--target cursor`: `.cursor/skills/`
- `--target none`: Creates `.spurolabe/` only and skips skill installation

After upgrading Spurolabe, run `spurolabe sync` inside a project to refresh the bundled skills and tool-managed `.spurolabe/reports/.gitignore` without overwriting user models, ADRs, or `config.toml`.

### 4.2 Source & Test Tagging (`@func` / `@req`)
Place comment tags matching `@(func|req)\s+((?:FUNC|REQ)-[A-Z][A-Z0-9]{1,7}-\d{4,})\b` directly above the implementing symbol or test function:

- **Role separation**: Put **`@func`** in implementation code (`src_paths`) and **`@req`** targeting **leaf requirements only** in test code (`test_paths`).
- **Multiple IDs**: Repeat the keyword rather than comma-separating (e.g., `@req REQ-API-0001` on one line and `@req REQ-API-0002` on the next).

```python
# src/task_api.py
# @func FUNC-API-0001
def create_task(title: str) -> dict: ...


# tests/test_task_api.py
# @req REQ-API-0001
# @req REQ-API-0002
def test_create_task() -> None: ...
```

```ts
// src/web_client.tsx
// @func FUNC-UI-0001
export function renderTaskList() { ... }

// tests/web_client.test.tsx
// @req REQ-UI-0001
it("renders created tasks", () => { ... });
```

```rust
// src/worker.rs
// @func FUNC-API-0001
pub fn process_job() { ... }

// tests/worker_test.rs
// @req REQ-API-0001
#[test]
fn worker_executes_job() { ... }
```

### 4.3 Semantic `--baseline` Diff & Regression Blocking
Save an IR snapshot before refactoring to detect added/removed elements, V&V regressions/improvements, and structural or state-transition changes afterward:

```bash
# Save a baseline IR snapshot before making changes
spurolabe export --format json --output .spurolabe/reports/baseline.json

# Compare current state against the baseline (blocks leaf-requirement regressions with exit 1)
spurolabe check --baseline .spurolabe/reports/baseline.json

# Explicitly allow intentional regressions
spurolabe check --baseline .spurolabe/reports/baseline.json --allow-regression

# Export IR JSON / HTML with diff embedded (succeeds even when regressions exist)
spurolabe export --format json --output current_ir.json --baseline .spurolabe/reports/baseline.json
```

Notes:
- Without `--baseline`, the regression gate does not trigger.
- Only **leaf requirement (`is_leaf: true`)** regressions fail the gate; parent rollup shifts alone (e.g., adding a planned `unlinked` child requirement) do not block CI.
- Line-number churn is ignored, and connections/transitions are compared using semantic endpoint/trigger keys rather than generated sequence IDs.

### 4.4 Change Impact Analysis (`spurolabe impact`)
Analyze direct impact, 1-hop indirect impact (architecture connections and Activity Flow), related ADRs, tests to rerun, and unlinked changed files from either current Git changes or What-If targets/files:

```bash
# Analyze current working tree + committed diff from main + baseline model diff
spurolabe impact --git-base main --baseline .spurolabe/reports/baseline.json

# What-If simulation before editing (reusing an exported IR skips OpenSysML startup)
spurolabe impact --target FUNC-MOD-0004 --ir .spurolabe/reports/baseline.json
spurolabe impact --file src/spurolabe/service.py --format json

# Emit only affected test file paths (one per line) for piping into a test runner
spurolabe impact --tests-only
```

### 4.5 Architecture Decisions (ADR), Attachments (`@attach`) & Multilingual Models
- **Architecture Decision Records (`decision_paths`)**: Place Markdown ADRs with YAML frontmatter under `.spurolabe/docs/decisions/` (default) to link decisions (`accepted`, `superseded`, etc.) to requirements, components, and impact analysis.
- **Requirement Attachments (`@attach` / `attachment_paths`)**: Reference specs, JSON samples, wireframes, or shared policies under `.spurolabe/attachments/` directly inside requirement `doc /* ... */` blocks with `@attach <relative-path>`. Live mode previews Markdown, JSON, and image attachments safely in the Inspector Drawer.
- **Multilingual Sidecar Locales (`model_locales` / `locale_paths`)**: Keep `.spurolabe/model/*.sysml` in one canonical base language (e.g., `en`) and generate/maintain sidecar YAML translations (e.g., `.spurolabe/locales/ja.yaml`) via `spurolabe locale sync`. Translation diagnostics (`L1`–`L3` `info`, `L4` `warning`) never fail the CI gate.

### 4.6 4-State Statuses, Warnings (`W1`–`W5`) & Open-World Linter (`M1`–`M4`)
Leaf requirements (`is_leaf: true`) evaluate to one of four statuses:

| Status | Meaning | CI Gate (default) |
| --- | --- | --- |
| **`pass`** | Constraints satisfied, code linked, and JUnit tests passed | Pass (`exit 0`) |
| **`warn`** | Tests pass, but missing `@func` (`W1`), missing model allocation (`W2`), partial skip (`W3`), non-leaf tag (`W4`), or propagated child warning (`W5`) | Pass (`exit 0`) |
| **`unlinked`** | No linked `@req` tests or tests not executed | Allowed (`exit 0`; `exit 1` with `--strict`) |
| **`fail`** | SysML constraint violation or JUnit test failure/error | Fail (`exit 1`) |

An open-world ontology linter validates model structure without blocking future SysML v2 extensions (`analysis def`, `allocation def`, etc.):

- `M1_ID_ON_DEFINITION` (**`error` / blocking**): `<'REQ-...'>`, `<'FUNC-...'>`, or `<'UC-...'>` attached to a definition (`part def`, `requirement def`, etc.) instead of a usage.
- `M2_REQ_DEPTH_EXCEEDED` (`warning`): Requirement tree nesting reaches 6 or more levels.
- `M3_MISSING_DOC` (`warning`): Missing `doc /* ... */` on a Component, Feature, Requirement, or Use Case.
- `M4_UNOWNED_FEATURE` (`warning`): `FUNC` (`perform action` / `action`) not owned by any Component.

---

## 5. CLI Reference

All subcommands accept `--workspace <path>` (defaults to the current working directory).

### Global Options

| Option | Description |
| --- | --- |
| `--version, -V` | Print the installed `spurolabe` version (e.g., `spurolabe 0.1.0`) and exit |

### `spurolabe init`
Initialize `.spurolabe/` configuration, starter model, and bundled Agent Skills (`spurolabe` / `spurolabe-import`). Auto-detects existing source/test directories and does not overwrite existing files unless `--force` is passed.

| Option | Default | Description |
| --- | --- | --- |
| `--target <agents\|claude\|codex\|cursor\|none>` | `agents` | Destination directory for bundled Agent Skills (`none` skips installation) |
| `--lang <code>` | `en` | Base natural language for SysML v2 element names, `doc /* ... */`, and comments (`ja` generates a Japanese starter model) |
| `--locales <codes>` | none | Sidecar translation locales (repeatable or comma-separated, e.g., `--locales ja,es`) |
| `--force` | `false` | Overwrite existing starter files |
| `--workspace <path>` | CWD | Target project root |

### `spurolabe sync`
Refresh bundled Agent Skills and tool-managed files (such as `.spurolabe/reports/.gitignore`) after upgrading Spurolabe without overwriting user models, ADRs, or `config.toml`. Prints snippets for any newly recommended `config.toml` keys.

| Option | Default | Description |
| --- | --- | --- |
| `--target <agents\|claude\|codex\|cursor\|none>` | auto-detect | Target skill directories to sync (repeatable) |
| `--dry-run` | `false` | Preview planned updates and new config keys without writing files |
| `--workspace <path>` | CWD | Target project root |

### `spurolabe locale sync`
Create or update sidecar translation YAML files under `locale_paths` while preserving existing translations and flagging modified source text with `# STALE`.

| Option | Default | Description |
| --- | --- | --- |
| `--lang <codes>` | `model_locales` | Locale code(s) to sync (repeatable or comma-separated) |
| `--dry-run` | `false` | Preview YAML updates without writing files |
| `--prune` | `false` | Remove orphan translation keys no longer present in the model |
| `--workspace <path>` | CWD | Target project root |

### `spurolabe discover`
Fast, deterministic project scan (without starting `OpenSysML`) reporting directory layout, language breakdown, detected test runners, spec candidates (`README` / `docs` / `OpenAPI` / `ADR`), symbols, tests, and existing `.sysml` / `@func` / `@req` tags.

| Option | Default | Description |
| --- | --- | --- |
| `--scope <path>` | none | Restrict scan to specific directories/files (repeatable) |
| `--format, -f <json\|summary>` | `json` | Output format (`json` structured inventory or `summary` human-readable report) |
| `--output, -o <path>` | stdout | Write output to a file |
| `--max-files <int>` | `200` | Maximum number of source/test files listed in detail |
| `--workspace <path>` | CWD | Target project root |

### `spurolabe check`
Parse models, scan source/test tags, match JUnit XML and optional coverage reports, print V&V summary and diagnostics (plus Diff when `--baseline` is provided), and exit `0` or `1`.

| Option | Default | Description |
| --- | --- | --- |
| `--junit <path-or-glob>` | config | JUnit XML path or glob (repeatable) |
| `--coverage <path-or-glob>` | config | Cobertura XML / LCOV path or glob (repeatable) |
| `--baseline <prev_ir.json>` | none | Baseline IR JSON for semantic diffing (blocks leaf regressions by default) |
| `--allow-regression` | `false` | Allow leaf-requirement V&V regressions and newly unmodeled/uncovered behavior under `--baseline` |
| `--unmodeled-mode <off\|file\|reachability>` | config | Override bottom-up code attribution mode |
| `--unmodeled-scope <all\|changed>` | config | Override bottom-up code attribution scope |
| `--fail-on-unmodeled` | `false` | Exit `1` when unmodeled code (`U1`–`U3`) is detected |
| `--fail-on-uncovered` | `false` | Exit `1` when uncovered attributed behavior (`U4_UNCOVERED_BEHAVIOR`) is detected |
| `--git-base <ref>` | none | Include `<ref>...HEAD` changes alongside working tree changes |
| `--strict` | `false` | Exit `1` if any leaf requirement is `unlinked` (enforces 100% verification) |
| `--src <path>` | config | Override `@func` scan roots (repeatable) |
| `--tests <path>` | config | Override `@req` scan roots (repeatable) |
| `--workspace <path>` | CWD | Target project root |

**Exit code `1` conditions**: Model syntax errors, `M1_ID_ON_DEFINITION`, `structural_errors > 0`, `orphan_code_links > 0`, any `fail` requirement, leaf-requirement regressions (when `--baseline` is set without `--allow-regression`), `unlinked` requirements (when `--strict` or `strict = true`), unmodeled/uncovered flags when enabled, or config/baseline load errors.

### `spurolabe export`
Export Common IR v0.2.0 JSON or a standalone offline single-file HTML snapshot.

| Option | Required | Description |
| --- | --- | --- |
| `--format, -f <html\|json>` | **Yes** | Output format (`html` single-file snapshot or `json` Common IR) |
| `--output, -o <path>` | **Yes** | Output file path (relative paths resolve against `--workspace`) |
| `--junit <path-or-glob>` | No | JUnit XML path or glob (repeatable) |
| `--coverage <path-or-glob>` | No | Cobertura XML / LCOV path or glob (repeatable) |
| `--baseline <prev_ir.json>` | No | Embed semantic diff against this baseline IR JSON |
| `--git-base <ref>` | No | Collect `<ref>...HEAD` changed files into `provenance` |
| `--link-root <path-or-uri>` | No | Override editor link root (`workspace_root`) with a local path or URI prefix (e.g., `vscode://vscode-remote/wsl+Ubuntu/home/me/repo`) |
| `--workspace <path>` | No | Target project root |

### `spurolabe impact`
Compute lightweight (`impact-0.1`) read-only change impact analysis from Git changes or What-If targets/files.

| Option | Default | Description |
| --- | --- | --- |
| `--target, -t <id\|name>` | none | What-If starting element (`REQ-*`, `FUNC-*`, `UC-*`, or Component ID/name; supports `requirement:` / `feature:` / `use_case:` / `component:` prefixes; repeatable) |
| `--file <path>` | none | What-If simulated changed file path (repeatable; combinable with `--target`) |
| `--git-base <ref>` | none | Git mode only: include `<ref>...HEAD` committed changes |
| `--baseline <prev_ir.json>` | none | Git mode only: include elements changed relative to baseline IR |
| `--ir <ir.json>` | none | Reuse an exported Common IR JSON to skip OpenSysML startup |
| `--format, -f <summary\|json>` | `summary` | Output format (`summary` text or `json` structured report) |
| `--tests-only` | `false` | Print affected test file paths only (one per line; incompatible with `--format json`) |
| `--output, -o <path>` | stdout | Write output to a file |
| `--junit <path-or-glob>` | config | JUnit XML path or glob when not using `--ir` (repeatable) |
| `--src <path>` | config | Override `@func` scan roots when not using `--ir` (repeatable) |
| `--tests <path>` | config | Override `@req` scan roots when not using `--ir` (repeatable) |
| `--workspace <path>` | CWD | Target project root |

### `spurolabe dashboard`
Launch the FastAPI + React local dashboard strictly bound to a loopback address (default: `127.0.0.1:8765`). Click **Refresh** in the header to re-analyze model, code, and JUnit XML files.

| Option | Default | Description |
| --- | --- | --- |
| `--port <int>` | config (`8765`) | Override local server port |
| `--no-open` | `false` | Do not automatically open the browser on startup |
| `--junit <path-or-glob>` | config | JUnit XML path or glob (repeatable) |
| `--coverage <path-or-glob>` | config | Cobertura XML / LCOV path or glob (repeatable) |
| `--baseline <prev_ir.json>` | none | Baseline IR JSON for the Summary diff panel |
| `--git-base <ref>` | none | Collect `<ref>...HEAD` changed files for the Impact view |
| `--link-root <path-or-uri>` | config | Override editor link root with a local path or explicit URI prefix |
| `--workspace <path>` | CWD | Target project root |

---

## 6. Configuration & Directory Layout

Directory structure created by `spurolabe init` (optional ADR, attachment, and locale directories shown for reference):

```text
<target-project>/
├── .spurolabe/
│   ├── config.toml          # Project configuration
│   ├── model/
│   │   └── system.sysml     # SysML v2 model (multiple .sysml files supported)
│   ├── docs/decisions/      # Optional: ADR Markdown files (decision_paths)
│   ├── attachments/         # Optional: @attach files (attachment_paths)
│   ├── locales/             # Optional: sidecar translation YAML (locale_paths)
│   └── reports/             # JUnit XML / coverage / HTML output (auto-generated .gitignore)
│       ├── .gitignore
│       ├── .gitkeep
│       ├── junit/
│       │   ├── pytest.xml
│       │   └── vitest.xml
│       └── coverage/        # Optional: Cobertura XML / LCOV reports
└── .agents/skills/
    ├── spurolabe/
    │   ├── SKILL.md
    │   └── references/
    │       ├── modeling-rules.md
    │       └── troubleshooting.md
    └── spurolabe-import/
        ├── SKILL.md
        └── references/
            ├── modeling-rules.md
            └── troubleshooting.md
```

The generated `.spurolabe/reports/.gitignore` uses a whitelist that ignores JUnit XML, HTML snapshots, temporary JSON, and **`baseline.json`** by default (since `baseline.json` includes absolute local paths and timestamps). To track `baseline.json` in Git, uncomment `# !baseline.json` and consider configuring `link_root` in `config.toml`.

### Complete `.spurolabe/config.toml` Reference

```toml
# Model files or directories parsed by opensysml
model_paths = [".spurolabe/model"]

# Optional ADR Markdown directories, @attach directories, and sidecar locale YAML directories
decision_paths = [".spurolabe/docs/decisions"]
attachment_paths = [".spurolabe/attachments"]
locale_paths = [".spurolabe/locales"]

# Base natural language for SysML v2 names, doc blocks, and comments (e.g. "en", "ja")
model_language = "en"

# Optional sidecar translation locales (empty by default = single-language mode)
model_locales = []

# Maximum source/test snippet lines embedded into IR / HTML snapshots (default: 40)
max_snippet_lines = 40

# Source and test scan roots for CodeScanner
src_paths = ["src"]
test_paths = [
  "tests",
  "**/__tests__/**",
  "**/test/**",
  "**/*.test.*",
  "**/*.spec.*",
  "**/*_test.*",
]

# Directory names or relative paths excluded from scanning
exclude = [
  ".git",
  ".venv",
  "node_modules",
  "dist",
  "build",
  "target",
  ".spurolabe/reports",
]

# JUnit XML paths or glob patterns
junit_xml = [".spurolabe/reports/junit/*.xml"]

# Default CI strictness (true fails on unlinked leaf requirements) and editor link root
strict = false
link_root = ""

# Local dashboard server settings (loopback only: 127.0.0.1, localhost, ::1)
[dashboard]
host = "127.0.0.1"
port = 8765

# Bottom-up multi-language code attribution and dynamic coverage settings
[code_attribution]
mode = "reachability" # "off" | "file" | "reachability"
scope = "all"         # "all" | "changed"
enforcement = "warn"  # "warn" | "fail" | "fail_on_new"
ignore = [
  "**/__init__.py",
  "**/*.d.ts",
  "**/types/**",
]
coverage_reports = [
  ".spurolabe/reports/coverage/*.xml",
  ".spurolabe/reports/coverage/*.info",
  ".spurolabe/reports/coverage/*.lcov",
]
coverage_enforcement = "warn" # "warn" | "fail" | "fail_on_new"
```

---

## 7. Development, Contributing, Security & License

### Project Status & AI-Assisted Development
Spurolabe is an **early-stage public alpha** open-source tool built heavily with AI coding agents—and **dogfooded on itself** (`.spurolabe/`).
While architecture, requirements, functional decomposition, and test traceability are actively verified through Spurolabe itself alongside automated tests, type checks, and linters, not every line of generated implementation code has been manually audited.

- **Network boundary**: The bundled web dashboard is strictly bound to local loopback interfaces (`127.0.0.1`, `localhost`, `::1`) and is not intended to be exposed to untrusted networks.
- **Contributions**: Bug reports with minimal reproduction steps and regression test cases are especially helpful (see [CONTRIBUTING.md](https://github.com/elir-elirlab/spurolabe/blob/main/CONTRIBUTING.md)).

### Local Development & Building from Source
Requires **Python >=3.11** and **Node.js / npm** (for building the React dashboard static assets and single-file HTML snapshot template, which are gitignored).

```bash
# 1. Create a virtual environment and install Python dev dependencies
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 2. Install frontend dependencies and build both static and snapshot assets
npm --prefix frontend install
npm --prefix frontend run build:all
```

Run tests, checks, and wheel builds:

```bash
# Backend unit & integration tests
.venv/bin/pytest -v

# Frontend tests, lint, rebuild, and license notice sync
npm --prefix frontend run test
npm --prefix frontend run lint
npm --prefix frontend run build:all
npm --prefix frontend run licenses:sync

# Runtime dependency license compliance check
.venv/bin/python scripts/check_licenses.py

# Build a wheel (always run `npm --prefix frontend run build:all` first)
.venv/bin/python -m pip wheel --no-deps . -w dist
unzip -l dist/spurolabe-*.whl
```

Install a locally built wheel into another project:

```bash
pip install /path/to/spurolabe/dist/spurolabe-*.whl
# Reinstall a rebuilt wheel with the same version number
pip install --force-reinstall --no-deps /path/to/spurolabe/dist/spurolabe-*.whl
```

### Contributing, Security & Changelog
- **Contributing**: See [CONTRIBUTING.md](https://github.com/elir-elirlab/spurolabe/blob/main/CONTRIBUTING.md)
- **Security Policy**: Report vulnerabilities privately per [SECURITY.md](https://github.com/elir-elirlab/spurolabe/blob/main/SECURITY.md)
- **Release Notes**: See [CHANGELOG.md](https://github.com/elir-elirlab/spurolabe/blob/main/CHANGELOG.md)

### License
**Spurolabe** is licensed under the **Apache License 2.0** (see [LICENSE](https://github.com/elir-elirlab/spurolabe/blob/main/LICENSE) and [pyproject.toml](https://github.com/elir-elirlab/spurolabe/blob/main/pyproject.toml)).

- Attribution notice: [NOTICE.md](https://github.com/elir-elirlab/spurolabe/blob/main/NOTICE.md)
- Third-party bundled frontend licenses: [THIRD_PARTY_LICENSES.txt](https://github.com/elir-elirlab/spurolabe/blob/main/THIRD_PARTY_LICENSES.txt) (also embedded in exported single-file HTML snapshots as a `THIRD-PARTY LICENSES` comment block)
