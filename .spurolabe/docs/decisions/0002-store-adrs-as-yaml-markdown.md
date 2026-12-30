---
id: ADR-0002
status: accepted
date: 2026-12-13
superseded_by: null
links:
  - REQ-MOD-0012
  - FUNC-MOD-0007
---

# Store ADRs as YAML-Frontmatter Markdown under .spurolabe/docs/decisions/

## Context
In AI-assisted development, the rationale behind choosing one design and rejecting alternatives ("Why") is easily lost across sessions. On the other hand, adding custom syntax directly into `.sysml` strains Core Profile v1 determinism and OpenSysML 0.13.0 constraints.

## Decision
Store ADRs under `.spurolabe/docs/decisions/NNNN-<slug>.md` as Markdown with YAML frontmatter (`id`, `status`, `date`, `superseded_by`, `links`) and `Context` / `Decision` / `Consequences` H2 sections. Use MIT-licensed `PyYAML` (`yaml.safe_load`) for frontmatter parsing, never fail CI on broken links inside historical `deprecated` / `superseded` ADRs, and emit warning diagnostics only for broken links in `accepted` / `proposed` ADRs.

## Consequences
- Positive: Connects design rationale directly to model elements (`REQ-...` / `FUNC-...`) without complicating `.sysml` syntax, and keeps `.spurolabe/docs/` organized for future document types.
- Trade-off: Adds `PyYAML` as a runtime dependency, which is acceptable because its MIT license is compatible with Apache-2.0.
