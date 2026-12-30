---
id: ADR-0003
status: accepted
date: 2026-12-28
superseded_by: null
links:
  - REQ-MOD-0017
  - REQ-COMP-0001
  - FUNC-MOD-0012
  - FUNC-UI-0001
  - FUNC-UI-0005
---

# Use Tree-sitter for Polyglot Bottom-Up Code Attribution and Metadata-Only Snapshots

## Context
Forward traceability (`REQ` -> `FUNC` -> `@func` / `@req`) cannot detect unintended or unmodeled code left behind outside modeled features. From a systems engineering perspective, leaving unattached helpers completely unchecked creates blind spots, whereas requiring a `@func` comment on every helper function destroys SysML model granularity. Furthermore, building attribution solely on Python's `ast` module would lock the graph schema into Python-specific concepts and break when extending to TypeScript/React JSX, Rust `impl` blocks, and C++ header/source splits. Finally, offline single-file HTML snapshots have no Python runtime at view time, so embedding arbitrary stray-code bodies would bloat snapshot size and expose source fragments unnecessarily.

## Decision
1. **Bottom-up reachability attribution (`U0`-`U3`)**: Keep SysML models coarse-grained (`FUNC`-level) while verifying 100% attribution of executable symbols via reachability closure from `@func`-tagged seeds (direct, lexical/owner, and cross-file transitive references). Flag only unreached files (`U1`), entrypoints (`U2`), and functions (`U3`).
2. **MIT-licensed `tree-sitter` across 5 languages**: Adopt `tree-sitter` with official Python, TypeScript/TSX, JavaScript/JSX, Rust, and C++ grammars behind a language-agnostic `FileSymbolGraph` / `AttributionEngine` architecture (with `FallbackExtractor` for other languages). Accept conservative static matching for opaque C++ macros or complex template specializations, paired with audited inline `@spurolabe-ignore: <reason>` / `@spurolabe-ignore-file: <reason>` overrides (blank reasons emit `U0_IGNORE_MISSING_REASON` and remain unmodeled).
3. **Metadata-only Snapshots + Live preview + Phase 2 reservation**: Store attribution metadata (`metrics`, `findings[]`, `ignored[]`, `file_func_map`, and `diff.code_attribution`) inside Common IR v0.2.0 and offline HTML snapshots, while Live Dashboard (`spurolabe dashboard`) lazily fetches full source blocks via `GET /api/source`. Reserve `code_attribution.dynamic_coverage` and `findings[].dynamic_coverage` for future `@req` test coverage integration (Cobertura XML / LCOV).

## Consequences
- Positive: Preserves coarse SysML abstraction while achieving 100% bottom-up code accountability across Python, TS/TSX, JS/JSX, Rust, and C++; reuses `file_func_map` for transitive `spurolabe impact` tracing; keeps offline HTML snapshots compact and shareable; all new dependencies are MIT-licensed and compatible with Apache-2.0.
- Trade-off: Adds native prebuilt grammar wheel dependencies (`tree-sitter*`) to runtime dependencies, and static parsing cannot fully trace dynamic dispatch or heavy C++ preprocessor code generation without reasoned `@spurolabe-ignore` overrides.
