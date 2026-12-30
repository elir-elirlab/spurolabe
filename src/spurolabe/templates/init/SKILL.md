---
name: spurolabe
description: Keep .spurolabe/model/*.sysml, @attach requirement attachments, @func/@req code tags, JUnit XML reports, and --baseline V&V gates synchronized for Spurolabe dashboards.
---

# Spurolabe Agent Guide

Maintain `.spurolabe/model/*.sysml` alongside application code and tests so the user can inspect **Requirements**, **Features**, **Components**, and **Tests** in Spurolabe without editing SysML by hand.

## 1. Standard Workflow & Definition of Done

Follow this loop whenever adding, changing, or refactoring user-facing behavior:

1. **Snapshot Baseline & Optional Pre-Change Impact**:
   - Run `spurolabe export --format json --output .spurolabe/reports/baseline.json` before editing so you can detect regressions afterwards.
   - Before editing shared components or cross-cutting files, run `spurolabe impact --target <ID>` or `spurolabe impact --file <path>` to preview affected requirements, 1-hop neighbors, ADRs, and tests.
2. **Update Model First**:
   - Check `model_language` in `.spurolabe/config.toml` (default `"en"`; e.g. `"ja"`), then edit `.spurolabe/model/*.sysml` to update components, features, leaf requirements, and `allocate` / `satisfy` links in that language.
   - **Ingest user-provided supporting docs/samples**: When the user shares a design note, specification, JSON/API sample, or image/wireframe (pasted in chat, external path, or repo file), save or copy it under `.spurolabe/attachments/<REQ-ID>/<kebab-case-name>.<ext>` (or `.spurolabe/attachments/shared/<name>.<ext>` when shared across requirements) and add `@attach <relative-path> [optional label]` inside the requirement's `doc /* ... */` block. Never silently move or delete an existing tracked file outside `.spurolabe/attachments/` (e.g. `docs/spec.md`) — ask whether to copy a snapshot or move it unless the user explicitly requested moving it.
   - **Maintain multi-`FUNC` Activity Flows**: When adding or modifying a workflow where **2 or more `FUNC`s** collaborate, add or update its `action def` Activity Flow in `.spurolabe/model/*.sysml` (5–15 `FUNC`-level steps; skip trivial single-`FUNC` paths).
3. **Implement & Tag**:
   - Add `# @func FUNC-...` (Python) or `// @func FUNC-...` (TS/JS/Rust/C++) immediately above implementing symbols under `src/`.
   - Add `@req REQ-...` immediately above verifying tests under `tests/` targeting **leaf requirements only**.
   - Avoid unmodeled code (`U1`–`U3`): attach `@func` to new entrypoints/features, or document genuinely non-feature code with audited `@spurolabe-ignore: <reason>` / `@spurolabe-ignore-file: <reason>` (always include a reason).
4. **Run Tests & Export JUnit XML (and optional coverage)**:
   - Export XML reports into `.spurolabe/reports/junit/` (for example `pytest --junitxml=.spurolabe/reports/junit/pytest.xml` or `vitest run --reporter=junit --outputFile=.spurolabe/reports/junit/vitest.xml`).
   - Optional dynamic coverage: write Cobertura XML / LCOV files into `.spurolabe/reports/coverage/` (`*.xml`, `*.info`, `*.lcov`) or pass `--coverage <pattern>` to correlate line coverage and detect `U4_UNCOVERED_BEHAVIOR`.
5. **Verify Gate (Definition of Done)**:
   - Run `spurolabe check` (or `spurolabe check --baseline .spurolabe/reports/baseline.json`).
   - Do **not** declare the task complete until:
     - `model_valid=True` and `Structural Errors: 0`
     - `Orphan Code Links: 0` and `Diagnostics: 0`
     - Changed/new code has zero unintended unmodeled findings (`U1`–`U3`) and zero `U0_IGNORE_MISSING_REASON` warnings (explicitly report any newly added `@spurolabe-ignore` override to the user)
     - Changed/new target leaf requirements report `pass`
     - `V&V Transitions` shows zero unintended `Regression:` entries (`--baseline` blocks leaf requirement regressions with exit 1 by default; pass `--allow-regression` only when a regression is intentional, and `--strict` when ready to require 0 `unlinked` requirements).

## 2. Core Non-Negotiable Rules

1. **Single-Quoted Immutable Usage IDs Only (`MR-01`)**: Attach `<'REQ-DOMAIN-NNNN'>`, `<'FUNC-DOMAIN-NNNN'>`, and `<'UC-DOMAIN-NNNN'>` only on **Usages** (`part`, `perform action`, `state`, `use case`, `requirement`), never on `Definition`s. Never rename or reuse retired IDs.
2. **Strict Tag Separation**: Place `@func` only in `src/` and `@req` only in `tests/` pointing strictly to **leaf requirements**. Repeat `@req` or `@func` keywords for multiple IDs (never comma-separated lists).
3. **Evidence Over AI Claims (`MR-08`)**: Never claim or mark requirements as implemented or verified based on memory or intentions; Spurolabe treats `@func` / `@req` links and executed JUnit XML results as the sole proof.
4. **No Guessing (`MR-10`)**: Never invent unconfirmed requirements or architectural assumptions; leave unverified requirements `unlinked` or mark open questions explicitly as `TBD` in `doc /* ... */`.
5. **OpenSysML 0.14.1 Syntax & Quoting Safety**: Use `item def` (not `attribute def`) for port payloads; use `if cond ? a else b` (not `?:`); guard every `state def` loop with `accept <Signal>` and never name a state `done`. In `use case` blocks, always place `subject <name> = <rootPart>;` **before** `actor`, write `include <otherUseCase>;` (not `include use case`), and avoid naming a `perform action` usage `flow` (reserved keyword). Wrap non-ASCII or spaced element names in `'...'` (e.g. `'タスク一覧'`), keep ASCII identifiers unquoted, and **never** quote SysML keywords or stdlib types (`Integer`, `ScalarValues::*`).
6. **Follow Configured Model Language (`MR-02`)**: Write `doc /* ... */` blocks, `.sysml` comments, and element names in `.spurolabe/config.toml`'s `model_language` (always document every component, feature, and requirement). When `model_locales` is non-empty (multilingual opt-in), keep `.spurolabe/locales/<lang>.yaml` aligned via `spurolabe locale sync`.
7. **Requirement Attachments (`@attach`)**: Place supporting artifacts (design notes, JSON samples, diagrams, images) under `.spurolabe/attachments/<REQ-ID>/<kebab-case-name>.<ext>` (or `.spurolabe/attachments/shared/<name>.<ext>` when shared across requirements), and declare `@attach <relative-path> [optional label]` lines inside the requirement's `doc /* ... */` block.
8. **Code Attribution Integrity (`U0`–`U3`, `MR-08`)**: Helpers reachable from a `@func`-tagged entrypoint/feature are attributed transitively — do **not** spam `@func` onto every internal helper. Never abuse `@spurolabe-ignore` / `@spurolabe-ignore-file` to silence real features or entrypoints; inline ignores require a clear reason and are audited in IR and baseline diffs.

## 3. Reference Loading Triggers

Keep context lean by opening the detailed guides on demand:

- **Before creating or structurally modifying `.spurolabe/model/*.sysml`**: Read `references/modeling-rules.md` for the **Core Profile v1** metamodel, Functional vs. Quality requirement guidance, 8-section canonical layout, Stop Rules, `MR-01`–`MR-10`, and verified `.sysml` template.
- **When onboarding an existing codebase**: Use the sibling `spurolabe-import` skill together with `spurolabe discover` for 4-stage incremental model bootstrapping.
- **When tagging a new language, adopting incrementally, or fixing `spurolabe check` errors/warnings**: Read `references/troubleshooting.md` for Python/TypeScript/Rust/C++ tag examples and fixes for `M1`–`M4`, `W1`–`W5`, `U0`–`U4`, `L1`–`L4`, orphans, `MISPLACED_TAG_ROLE`, and `AMBIGUOUS_TEST_MATCH`.

## 4. Quick CLI Reference

- Discover existing repo layout & inventory: `spurolabe discover --format summary`
- Sync bundled skills & managed files after upgrading Spurolabe: `spurolabe sync` (or `spurolabe sync --dry-run`)
- Sync sidecar translation YAML files (multilingual mode): `spurolabe locale sync` (supports `--lang`, `--dry-run`, `--prune`)
- Check traceability & CI gate: `spurolabe check` (attribution & coverage flags: `--unmodeled-mode <off|file|reachability> --unmodeled-scope <all|changed> --fail-on-unmodeled --coverage <glob> --fail-on-uncovered`)
- Check impact of current changes (or include committed branch changes / pipe affected test files): `spurolabe impact` / `spurolabe impact --git-base main` / `spurolabe impact --tests-only`
- Simulate What-If impact before editing: `spurolabe impact --target <REQ|FUNC|UC|Component>` or `spurolabe impact --file <path>`
- Compare against prior IR snapshot (blocks leaf regressions by default): `spurolabe check --baseline .spurolabe/reports/baseline.json` (pass `--allow-regression` to override intentionally)
- Save current IR snapshot: `spurolabe export --format json --output .spurolabe/reports/baseline.json`
- Export shareable standalone HTML: `spurolabe export --format html --output dashboard.html` (supports `--git-base <ref>` and `--link-root <path-or-uri>`)
- Launch live localhost UI: `spurolabe dashboard` (supports `--git-base <ref>` and `--link-root <path-or-uri>`)
