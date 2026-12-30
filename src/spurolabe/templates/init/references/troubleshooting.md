# Code Tagging, JUnit XML & Troubleshooting Reference

Use this guide when tagging multi-language codebases, adopting Spurolabe incrementally, or resolving `spurolabe check` warnings and errors.

## 1. Code Tagging Conventions (`@func` & `@req`)

Spurolabe's `CodeScanner` matches `@(func|req)\s+((?:FUNC|REQ)-[A-Z][A-Z0-9]{1,7}-\d{4,})\b` inside comments placed immediately above a function, class, struct, JS/TS test block, or C++ `Class::method` / GoogleTest (`TEST` / `TEST_F` / `TEST_P`) block (Python decorators and Rust `#[...]` attributes between the comment and symbol are handled automatically; snippets cap at 40 lines).
In addition, Spurolabe's Tree-sitter `code_attribution` engine attributes internal helpers reachable from `@func` symbols transitively across Python, TS/TSX, JS/JSX, Rust, and C++ — tag primary entrypoints/features rather than every helper, and never hide real features behind `@spurolabe-ignore`.

- **Multiple IDs on one item**: Repeat the keyword (e.g. `@req REQ-API-0001 @req REQ-API-0002`). Comma-separated lists (`@req REQ-API-0001, REQ-API-0002`) only capture the first ID.
- **Role separation**:
  - Put `@func FUNC-...` only in `src_paths` (`src/`).
  - Put `@req REQ-...` only in `test_paths` (`tests/`), referencing **leaf requirements** only.
- **Unique test names**: Avoid duplicate test names across files (especially inside generic `describe` / `TestClass` blocks) to prevent `AMBIGUOUS_TEST_MATCH`.

### Python Example

```python
# src/worker.py
# @func FUNC-API-0001
def process_job(payload: dict) -> dict: ...


# tests/test_worker.py
# @req REQ-API-0001
# @req REQ-API-0002
def test_worker_retry_limit() -> None: ...
```

### TypeScript / JavaScript Example

```ts
// src/client.ts
// @func FUNC-UI-0001
export function submitJob(title: string) {
  ...
}

// tests/client.test.ts
// @req REQ-UI-0001
it("submits job from UI", () => {
  ...
});
```

### Rust Example

```rust
// src/worker.rs
// @func FUNC-API-0001
pub fn process_job() {
    ...
}

// tests/worker_test.rs
// @req REQ-API-0001
#[test]
fn worker_respects_retry_limit() {
    ...
}
```

### C++ Example

```cpp
// src/worker.hpp
// @func FUNC-API-0001
class Worker {
 public:
  void process_job();
};

// src/worker.cpp
void Worker::process_job() {
  ...
}

// tests/worker_test.cpp
// @req REQ-API-0001
TEST(WorkerTest, RespectsRetryLimit) {
  ...
}
```

### Audited Ignore Overrides (`@spurolabe-ignore`)

When an executable symbol or file is intentionally outside model scope (e.g. a pure display shim or build script), add a **non-empty reason** comment directly above the symbol or in the file header. Blank reasons emit `U0_IGNORE_MISSING_REASON` and remain unmodeled. All active overrides are audited in `code_attribution.ignored[]` and baseline diffs.

```python
# @spurolabe-ignore: Pure debug formatting helper
def format_debug_dump(value: object) -> str: ...
```

## 2. JUnit XML Output Commands

Spurolabe never executes test runners directly; configure every runner in your repo to write XML into `.spurolabe/reports/junit/`:

- **Python (`pytest`)**:
  `pytest --junitxml=.spurolabe/reports/junit/pytest.xml`
- **TypeScript / JavaScript (`Vitest`)**:
  `vitest run --reporter=junit --outputFile=.spurolabe/reports/junit/vitest.xml`
- **Combined runs**: Default `.spurolabe/config.toml` uses `junit_xml = [".spurolabe/reports/junit/*.xml"]` to merge polyglot reports automatically, or pass `--junit <pattern>` repeatedly on CLI.
- **Dynamic coverage reports (optional)**: Place Cobertura XML or LCOV files under `.spurolabe/reports/coverage/` (default globs: `*.xml`, `*.info`, `*.lcov`) or pass `--coverage <pattern>`. `junit_parser.py` defensively skips `<coverage>` XML files, and keeping coverage under `coverage/` prevents accidental mixing with JUnit XML globs.

## 3. Fixing `spurolabe check` Warnings & Failures

| Signal / Code | Meaning | How to Fix |
|---|---|---|
| `M1_ID_ON_DEFINITION` (`error`, exit 1) | A `Definition` (`part def`, `requirement def`, `action def`, `state def`, `use case def`) carries a `<'REQ-...'>`, `<'FUNC-...'>`, or `<'UC-...'>` short name. | Remove the `<'...'>` ID from the `Definition` and place it only on its `Usage` (`part`, `requirement`, `perform action`, `use case`). |
| `subject-parameter-position` (`error`, OpenSysML) | Inside a `use case`, `subject` is missing or placed after `actor`. | Place `subject <name> = <rootPart>;` immediately before any `actor` declarations inside the `use case` body. |
| `reserved-keyword-name` on `flow` | A `perform action` usage (e.g. inside a `use case`) is named `flow`. | Rename the usage to a non-keyword identifier such as `pipeline` or `workflow`, or quote it `'flow'`. |
| Unlinked `include use case <name>;` | Writing `include use case foo;` creates an unreferenced local usage instead of linking `foo`. | Write `include foo;` (without the `use case` keyword) so OpenSysML emits a `ReferenceSubsetting` link to `foo`. |
| `M2_REQ_DEPTH_EXCEEDED` (`warning`) | Requirement tree nesting exceeds 5 levels. | Flatten sub-groups so every leaf requirement sits at depth `<= 5`. |
| `M3_MISSING_DOC` (`warning`) | A `Component`, `Feature`, or `Requirement` lacks a `doc /* ... */` block. | Add a concise `doc /* ... */` comment describing its observable purpose or acceptance criterion. |
| `M4_UNOWNED_FEATURE` (`warning`) | A `perform action` / `action` `FUNC` is not owned inside any `Component` (`part def` / `part`). | Move the `perform action <'FUNC-...'>` inside its owning `Component` definition or usage. |
| `unlinked` (blocks under `--strict`) | Leaf requirement has no `@req` test or JUnit report was not executed/matched. | Write a `@req <REQ-ID>` test, generate JUnit XML in `.spurolabe/reports/junit/`, and re-run `spurolabe check --strict`. |
| Empty `model_verifications` for `verification def` | `verification def` lacks a concrete `verification` usage or target requirement has no `satisfy`. | Import `VerificationCases::*;`, instantiate `verification <name> : <Case> { subject ... = ...; }`, and ensure the target requirement has `satisfy`. |
| `ADR_INVALID_FRONTMATTER` / `ADR_INVALID_STATUS` / `ADR_DUPLICATE_ID` (`warning`) | An ADR Markdown file under `.spurolabe/docs/decisions/` has missing/malformed YAML frontmatter, invalid status, or duplicate `ADR-NNNN`. | Fix the `---` YAML frontmatter block, set `status` to `proposed`/`accepted`/`deprecated`/`superseded`, and keep `ADR-NNNN` IDs unique. |
| `ADR_BROKEN_LINK` (`warning`) | An active (`accepted` or `proposed`) ADR references an unknown `REQ-...`, `FUNC-...`, `UC-...`, or `superseded_by` ID. | Update `links` / `superseded_by` to existing IDs, or mark obsolete ADRs as `deprecated` / `superseded`. |
| `W_ATTACHMENT_MISSING` (`warning`) | An `@attach` path on a requirement `doc` does not exist under configured `attachment_paths`. | Create or restore the file under `.spurolabe/attachments/`, or fix/remove the `@attach` line in `.sysml`. |
| `W_ATTACHMENT_OUTSIDE_ROOT` (`warning`) | An `@attach` path escapes configured `attachment_paths` (e.g. `../` traversal, absolute path, or symlink escape). | Place the file directly inside `.spurolabe/attachments/` and reference it via a relative path. |
| `W1_NO_IMPL_LINK` | Test exists (`@req`), but allocated `FUNC` has no `@func` comment in `src/`. | Add `@func <FUNC-ID>` above the implementing function or method under `src/`. |
| `W2_NO_MODEL_ALLOCATION` | Leaf requirement has `impl`/`test` or `satisfy`, but lacks `FUNC -> REQ` (`allocate`) or `satisfy` linkage. | Add `allocate <part>.<action> to <req>;` (or `satisfy <req> by <part>;`) in `.sysml` and tag that `FUNC` with `@func`. |
| `W3_PARTIAL_SKIP` | Some mapped test cases passed, others were skipped, and none failed. | Unskip the skipped tests or remove obsolete test cases so all mapped checks run. |
| `W4_NON_LEAF_CODE_TAG` | A `@req` test or code link targets a parent requirement (`is_leaf: false`). | Move the `@req` tag to the specific child leaf requirement ID(s). |
| `W5_CHILD_WARN_ROLLUP` | A parent requirement rolled up `warn` from one or more child requirements. | Fix the `W1`/`W2`/`W3` warning on the underlying child requirement(s). |
| `orphan_code_links > 0` (exit 1) | `@func` or `@req` tag in code references an ID missing from `.spurolabe/model/*.sysml`. | Fix a typo in the code tag, or add/restore the matching `<'FUNC-...'>` / `<'REQ-...'>` usage in `.sysml`. |
| `MISPLACED_TAG_ROLE` | `@req` appeared under `src_paths`, or `@func` appeared under `test_paths`. | Swap the misplaced tag role (`@func` -> `src/`, `@req` -> `tests/`). |
| `AMBIGUOUS_TEST_MATCH` | Two or more JUnit `<testcase>` records matched one `@req` test ambiguously. | Give each test function/case a distinct name so `file`/`classname`/`name` resolves 1-to-1. |
| `JUNIT_REPORT_NOT_FOUND` / `INVALID_JUNIT_XML` | Explicit `--junit` pattern matched nothing or an XML file is malformed. | Re-run your test suite cleanly with JUnit XML reporter enabled and verify file path/glob. |
| `BaselineLoadError` (exit 1) | `--baseline <file>` is missing, malformed JSON, or invalid under `ir.schema.json`. | Regenerate baseline via `spurolabe export --format json --output .spurolabe/reports/baseline.json`. |
| `Failed to start/download the OpenSysML engine (sysml-grpc)` (exit 1) | First-run `sysml-grpc` (~59 MB) download failed, cache verification failed, `~/.opensysml/bin/` is not writable, or startup timed out. | Check network/proxy and `~/.opensysml/bin/` write permissions, remove any corrupted cached binary to re-download, or set `OPENSYSML_BINARY=/path/to/sysml-grpc` for offline use. |
| `Leaf requirement V&V regressions detected` (exit 1) | With `--baseline`, one or more **leaf** requirements moved to a lower status (e.g. `pass -> warn/unlinked`). Parent roll-up changes alone do not block. | Fix the regression or restore missing `@func`/`@req` tags/tests, or pass `--allow-regression` if the status drop is intentional. |
| `nonstandard-notation` warning on `if <guard> then <target>;` | Inside an `action def`, another statement appeared between `decide '<name>';` and `if ... then ...;`. | Place `decide '<name>';` immediately before its `if ... then ...; else ...;` branches, and always use explicit `first A then B;` after referenced `part.action` nodes. |
| `L1_MISSING_TRANSLATION` (`info`, non-blocking) | A model element has no non-empty translation in `<locale>.yaml` (or the locale file is missing). | Run `spurolabe locale sync` to scaffold missing entries, then fill in the translated text. |
| `L2_ORPHAN_TRANSLATION` (`info`, non-blocking) | A key in `<locale>.yaml` no longer exists in the current `.sysml` model. | Update the key if renamed, or run `spurolabe locale sync --prune` to remove obsolete entries. |
| `L3_STALE_TRANSLATION` (`info`, non-blocking) | Base-language text changed since the translation's recorded `source_hash`. | Review the updated base text (shown in the Inspector or `# STALE` comment from `spurolabe locale sync`), update the translation, and replace `source_hash` with the expected value. |
| `L4_INVALID_LOCALE_FILE` (`warning`, non-blocking) | A sidecar `<locale>.yaml` file failed YAML parsing or has invalid top-level/section types. | Fix the YAML syntax or ensure top-level and section values are mappings. |
| `U0_IGNORE_MISSING_REASON` (`warning`) | `@spurolabe-ignore` or `@spurolabe-ignore-file` lacked a reason after `:`. | Add a concise justification after `:` (otherwise the override is ignored). |
| `U1_UNMODELED_FILE` (`warning` / `error` with `--fail-on-unmodeled`) | Implementation file contains executable symbols with zero `@func` attribution. | Tag the file's primary entrypoint/feature with `@func`, connect it from an attributed caller, or ignore via `[code_attribution].ignore` / `@spurolabe-ignore-file: <reason>`. |
| `U2_UNMODELED_ENTRYPOINT` (`warning` / `error` with `--fail-on-unmodeled`) | External entrypoint (CLI command, HTTP route, `main`, `export default`) has no `@func` attribution. | Model the behavior in `.sysml` and attach `@func`, or document why it is excluded. |
| `U3_UNMODELED_FUNCTION` (`warning` / `error` with `--fail-on-unmodeled`) | Function, method, or component is unreachable from any `@func` symbol. | Verify whether it is dead code or missing model coverage, then remove, wire up, tag, or add a reasoned `@spurolabe-ignore: <reason>`. |
| `U4_UNCOVERED_BEHAVIOR` (`warning` / `error` with `--fail-on-uncovered` or `coverage_enforcement = "fail"`) | Attributed executable function/method/component in a coverage-collected file has 0 executed lines in its body. | Add or fix tests exercising this behavior, remove dead code, or verify the coverage report path mapping. (Files absent from reports are marked `not_collected` and do not trigger `U4`.) |
| `COVERAGE_REPORT_NOT_FOUND` (`warning`) | Explicit `--coverage` pattern matched no files. | Generate Cobertura XML / LCOV reports before running `spurolabe check` or fix the glob pattern. |
| `INVALID_COVERAGE_REPORT` (`warning`) | A matched coverage report could not be parsed as Cobertura XML (`<coverage>`) or LCOV (`SF:`/`DA:`). | Verify the reporter format and ensure the file is UTF-8 encoded and not truncated. |

## 4. Incremental Adoption in Existing Projects

When introducing Spurolabe into an already-large codebase:

1. Run `spurolabe init` (`strict = false` by default so existing untested areas do not block early adoption).
2. Start by modeling top-level components (`part`) and the **critical path or newly added features** only, using `spurolabe check` while backfilling.
3. Add `# @func` / `# @req` tags feature by feature alongside JUnit XML output.
4. Once existing gaps are tracked, export a baseline JSON (`spurolabe export --format json --output .spurolabe/reports/baseline.json`) and use `spurolabe check --baseline ...` to block leaf requirement regressions (`pass -> fail/warn/unlinked`) by default (pass `--allow-regression` only for intentional temporary drops). For bottom-up unmodeled code checks (`U1`–`U3`), configure `[code_attribution]` with `scope = "changed"` (or `enforcement = "fail_on_new"` with `--baseline`) to block newly introduced stray code without failing on legacy debt, and pass `--fail-on-unmodeled` or `--strict` when ready for full enforcement.
