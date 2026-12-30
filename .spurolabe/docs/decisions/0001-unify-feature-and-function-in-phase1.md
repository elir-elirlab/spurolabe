---
id: ADR-0001
status: accepted
date: 2026-12-11
superseded_by: null
links:
  - REQ-MOD-0001
  - FUNC-MOD-0001
---

# Unify Feature and Function into a Single Layer in Phase 1

## Context
Separating UseCase, Feature, and Function strictly into multiple SysML v2 layers from day one makes AI-generated `.sysml` files verbose, increasing output variance and maintenance cost.

## Decision
In Phase 1 (Core Profile v1), `perform action <'FUNC-...'>` inside `part def` serves as a single unified layer for both Feature and Function. Separating `use case def` and `SubFunction` is reserved for Phase 2+ and enabled only when the need actually arises.

## Consequences
- Positive: Models stay compact, improving deterministic AI generation and dashboard readability.
- Trade-off: As the number of features grows, a single `FUNC` may map to more code symbols, requiring hierarchical separation if complexity warrants it.
