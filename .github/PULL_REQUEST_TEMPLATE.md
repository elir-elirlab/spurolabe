## Summary

<!-- Briefly describe what this PR changes and why. Link related issues (e.g. Fixes #123). -->

## Change Tier (see `CONTRIBUTING.md`)

- [ ] **Tier 1 — Modeling / ontology / metamodel / SysML v2 coverage**: Updated `.spurolabe/model/system.sysml` (and relevant rules/tests) and personally verified compatibility with Spurolabe's ontology (`modeling-rules.md`).
- [ ] **Tier 2 — Feature addition / behavioral or structural change**: Updated `.spurolabe/model/system.sysml` and `@func` / `@req` tags (using the bundled Agent Skill if preferred) and visually checked `spurolabe dashboard`.
- [ ] **Tier 3 — Docs / typos / internal refactor**: Does not change requirements, architecture, or observable behavior (`.sysml` update not required).

## Verification Checklist

Run the checks relevant to your changes:

- [ ] `npm --prefix frontend run lint`
- [ ] `npm --prefix frontend run test -- --reporter=default --reporter=junit --outputFile=../.spurolabe/reports/junit/vitest.xml`
- [ ] `npm --prefix frontend run build:all` *(required before `pytest` when `frontend/src/` changes)*
- [ ] `.venv/bin/pytest -v --junitxml=.spurolabe/reports/junit/pytest.xml`
- [ ] `.venv/bin/spurolabe check`
- [ ] `.venv/bin/python scripts/check_licenses.py` *(required when dependencies change; also run `npm --prefix frontend run licenses:sync` for npm deps)*

### UI / Model Checks (when applicable)
- [ ] Verified in `spurolabe dashboard` that rendered views match the intended change (Tier 2).
- [ ] Checked both **light** and **dark** themes, used `rem` font tokens (no hardcoded `px` `font-size`, no external web fonts/CDNs).
- [ ] Updated `frontend/src/i18n/en.json` and `ja.json` together with identical keys.
- [ ] Kept Common IR v0.2.0 synchronized across `ir.schema.json`, `ir_builder.py`, and `frontend/src/types/ir.ts`.

## AI Assistance (optional)

<!-- AI-assisted PRs are welcome! If you used an AI coding agent, feel free to note it here. Contributors remain responsible for running checks and verifying all changes. -->
