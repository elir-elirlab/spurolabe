---
name: spurolabe-import
description: Bootstrap or incrementally expand .spurolabe/model/*.sysml and @func/@req links from an existing codebase and optional specifications using spurolabe discover.
---

# Spurolabe Existing-Project Model Bootstrap

Bootstrap an initial or incremental `.spurolabe/model/*.sysml` model from an existing repository alongside the user. Do **not** promise full automatic recovery of hidden intent; reconstruct structural architecture deterministically and treat inferred requirements as drafts until confirmed by the user.

Interpret any scope paths, specification file paths, or model-only requests from the user's message directly (do not expect tool-specific argument macros).

Before generating or modifying `.sysml` files, read `references/modeling-rules.md` for Core Profile v1, the 8-section canonical layout, Stop Rules, `MR-01`–`MR-10`, and quoting rules. Read `references/troubleshooting.md` when tagging code or fixing `spurolabe check` diagnostics.

## 1. 4-Stage Bootstrap Workflow

### Stage 1: Discovery & Scope Agreement
1. Run `spurolabe discover` (or `spurolabe discover --scope <path>` if the user narrowed the target) to obtain the lightweight JSON inventory without scanning the whole repo blindly.
2. Check `.spurolabe/config.toml` `src_paths`, `test_paths`, and `model_language` against `detected_layout` in the discovery JSON. Update `.spurolabe/config.toml` if paths are misaligned (confirming with the user if unsure).
3. Summarize in **one concise message**:
   - Scale & strategy (`full` when `source_files <= 30`, or `incremental` by domain/module when larger).
   - Detected documentation/specification files (`docs[]`) and test runners.
   - Ask **at most one question** to confirm the target scope/domains and whether additional specification documents exist outside `docs[]`.

### Stage 2: Read-Only Model Draft (No Source Code Edits Yet)
1. **Do not modify any `src/` or `tests/` files in this stage.**
2. Generate or update `.spurolabe/model/system.sysml` (following `model_language` and `references/modeling-rules.md`):
   - Build `part def` / `part` / `port` / `connect` from entrypoints and module boundaries (`modules[]`), respecting Granularity Stop Rules (skip helpers, DTOs, and thin wrappers).
   - Add `perform action <'FUNC-...'>` only for observable features/endpoints/commands/jobs.
   - Build `requirement <'REQ-...'>` (depth `<= 5`) and `allocate` / `satisfy` links according to the **Specification Handling Matrix** below.
   - Mark every AI-inferred, unconfirmed requirement or feature description with `[INFERRED]` at the start of its doc block, e.g. `doc /* [INFERRED: src/auth.py] Rejects expired tokens. */`.
   - When the user supplies specifications, design notes, JSON/API samples, or images (Patterns B/C), offer or attach them under `.spurolabe/attachments/<REQ-ID>/` (or `shared/` when reused) with `@attach <relative-path> [optional label]` inside the target requirement's `doc /* ... */` block; never move existing tracked repo docs without explicit confirmation.
   - Draft `use case <'UC-...'>` entries for major black-box user goals (with `subject` first, external `part def` Actors, `objective`, optional `include <otherUseCase>;`, and `allocate` links to requirements). Keep granularity at the User Goal level rather than individual buttons or helpers.
   - Draft `action def` Activity Flows for observable **multi-`FUNC` scenarios** (per `references/modeling-rules.md` Activity Flow Conventions, 5–15 `FUNC`-level steps; skip single-`FUNC` paths) so upstream/downstream impact graphs work from initial adoption.
3. Run `spurolabe check` and fix any syntax, `M1`–`M4`, or structural errors until `model_valid=True` and `Structural Errors: 0`.
4. Present a concise summary of the drafted components, requirements, `[INFERRED]` items, and any **spec-vs-code discrepancies** to the user. If the user only wanted a model preview (`model-only`), stop here.

### Stage 3: Tagging & Evidence Verification
After the user approves the model draft:
1. Add `@func FUNC-...` comments in `src_paths` on primary entrypoints/features only (do **not** spam `@func` onto every internal helper; reachable helpers are attributed transitively) and `@req REQ-...` comments (targeting **leaf requirements only**) in `test_paths` per `references/troubleshooting.md`.
2. Run the project's test suite(s) (using `detected_layout.test_runners` commands) to emit JUnit XML into `.spurolabe/reports/junit/`.
3. Run `spurolabe check` and resolve any `orphan_code_links`, `MISPLACED_TAG_ROLE`, `AMBIGUOUS_TEST_MATCH`, `W1`–`W5`, or `U0_IGNORE_MISSING_REASON` diagnostics. Review `Code Attribution` (`U1`–`U3`) to catch missed entrypoints; during incremental imports, out-of-scope domains remain unmodeled until later passes (use `scope = "changed"` or `[code_attribution].ignore` to scope checks instead of silencing real features with `@spurolabe-ignore`).

### Stage 4: Baseline & Handoff
1. Save the initial baseline snapshot:
   `spurolabe export --format json --output .spurolabe/reports/baseline.json`
   For subsequent development, hand off to the `spurolabe` skill and run `spurolabe check --baseline .spurolabe/reports/baseline.json` to block leaf requirement regressions by default (pass `--allow-regression` only when a drop is intentional).
2. Report final counts (`pass`, `warn`, `fail`, `unlinked`), the `Code Attribution` ratio and any remaining unmodeled entrypoints, remaining `[INFERRED]` items awaiting human review, any spec-vs-code gaps, and the next recommended domain/scope if importing incrementally.

## 2. Specification Handling Matrix (4 Patterns)

| Pattern | Situation | Strategy |
|---|---|---|
| **A. No spec (code + tests)** | Only source and tests exist | Derive Components/Features from entrypoints/modules; derive leaf `REQ`s from `tests[]` assertions and test names; mark inferred descriptions `[INFERRED]`. |
| **B. Coarse spec** | `README.md`, feature list, or brief notes | Derive domains and parent `REQ` groups from the spec; fill leaf `REQ` details and `FUNC`s from code/tests; leave spec items absent from code as `unlinked` with `TBD` in `doc`. Attach user-provided notes/samples via `@attach` (ask before moving existing repo docs). |
| **C. Detailed spec** | SRS, OpenAPI, or design docs | Use the spec top-down for `REQ`s and `port`/interface contracts, then map code/tests bottom-up. Attach specs/schemas via `@attach` under `.spurolabe/attachments/` (ask before moving existing repo docs). **Never silently resolve spec-vs-code conflicts**; report a discrepancy list for the user to decide. |
| **D. Neither spec nor tests** | Legacy code or PoC without tests | Model structural `part`/`port`/`connect`/`perform action` (`FUNC`) and major use-case `REQ`s (`unlinked`, `[INFERRED]`), focusing on `@func` links first (relies on `strict = false`). |

## 3. Idempotent & Incremental Re-Import Rules

When `.spurolabe/model/*.sysml` or `@func`/`@req` tags already exist (`existing_spurolabe` in `spurolabe discover`):
- **Never renumber, rename, or delete existing `REQ-*` / `FUNC-*` / `UC-*` IDs** (`MR-01`). Allocate new sequential IDs starting after the highest existing ID per domain.
- **Never duplicate existing `@func` / `@req` tags** already listed in `existing_func_tags` / `existing_req_tags`.
- Merge newly discovered `perform action`, `part`, `use case`, `requirement`, and `allocate` entries cleanly into the existing 8-section `.sysml` structure.
