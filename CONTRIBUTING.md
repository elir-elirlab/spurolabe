# Contributing to Spurolabe

Thank you for your interest in contributing to **Spurolabe**! Whether you are reporting a bug, proposing a feature, improving documentation or translations, sharing an example, or opening a pull request, your contributions are welcome.

For deep technical architecture and AI agent instructions, see [AGENTS.md](AGENTS.md).

---

## 1. Ways to Contribute

- **Bug reports**: Help reproduce issues across OSes, languages, and test runners.
- **Feature requests & design discussions**: Share ideas for CLI ergonomics, traceability views, or language support.
- **Documentation & translations**: Improve guides, examples, or EN/JA dashboard labels.
- **Code & tests**: Submit bug fixes, features, and regression tests.

---

## 2. Reporting Bugs, Proposing Changes & Security

- **Check existing issues first** to avoid duplicates.
- **For bug reports**, please include:
  - OS (Windows, macOS, Linux, or WSL2)
  - Python version, Node.js version, and `spurolabe --version`
  - Minimal reproduction steps and relevant error output (with any private paths redacted)
  - *(Highly appreciated)* A minimal failing test case or sample `.sysml` / JUnit XML snippet — Spurolabe is an early-stage alpha project maintained heavily through model/test traceability and automated gates, so reproducible test cases make triage and fixes much faster.
- **For large changes**, please open an issue to align on scope before writing code — especially for:
  - Major new features or breaking CLI/config changes
  - New runtime dependencies
  - Ontology, metamodel, or new SysML v2 construct coverage
- **Security vulnerabilities**: Do **not** report security issues in public GitHub issues. Please follow the private reporting instructions in [SECURITY.md](SECURITY.md).

---

## 3. Development Setup

### Prerequisites
- **Python `>=3.11`** (development baseline in `.python-version` is `3.13`)
- **Node.js `26`** (see `.nvmrc`)

### Local Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

npm --prefix frontend install
npm --prefix frontend run build:all
```

> **Note on OpenSysML binary**: On the first parse, `opensysml` automatically downloads the `sysml-grpc` binary (~59 MB) into `~/.opensysml/bin/`. In offline or restricted environments, point `OPENSYSML_BINARY=/path/to/sysml-grpc` to a pre-installed binary.

---

## 4. Modeling & Self-Dogfooding Policy (`.spurolabe/`)

Spurolabe dogfoods `.spurolabe/` to keep its own architecture, requirements, implementation, and tests in sync. What is expected depends on the kind of change:

| Change Type | `.sysml` Update | Expectation |
|---|---|---|
| **1. Modeling, ontology, metamodel, or SysML v2 coverage** | **Required** | Changes to ontology rules, the metamodel, linter rules (`M1`–`M4`), or adding SysML v2 constructs not yet adopted by Spurolabe **must** be reflected in `.spurolabe/model/system.sysml` (and relevant rules/tests). You must **personally understand and verify** that your model fits Spurolabe's ontology ([modeling-rules.md](src/spurolabe/templates/init/references/modeling-rules.md)) without contradictions. Please open an issue before large ontology additions. |
| **2. Feature additions & behavioral/structural changes** | **Required** | You do **not** need to hand-write SysML v2. Use the bundled Agent Skill ([SKILL.md](src/spurolabe/templates/init/SKILL.md)) alongside [AGENTS.md](AGENTS.md) to have an AI coding agent update `.spurolabe/model/system.sysml` and `@func` / `@req` tags, pass `spurolabe check`, and **visually inspect `spurolabe dashboard`** to confirm the rendered views match your intended change. |
| **3. Docs, typos, and internal refactors** | Not required | Changes that do not alter requirements, architecture, or observable behavior only need relevant existing checks to pass. |

> If you are unsure how to update `.spurolabe/model/system.sysml`, mention it in your pull request — maintainers are happy to help.

---

## 5. Development Rules & Pre-PR Verification Checklist

### Key Conventions
- **Do not edit built assets directly**: `src/spurolabe/dashboard/static/` and `src/spurolabe/templates/snapshot/` are gitignored build outputs. Always edit `frontend/src/` and run `npm --prefix frontend run build:all` **before** running `pytest` or `spurolabe dashboard`.
- **Fonts, CSS & offline snapshots**:
  - Do **not** load external web fonts (e.g., Google Fonts) or CDN assets — single-file HTML snapshots must remain self-contained offline and use system fonts.
  - Do **not** add hardcoded `px` `font-size` values; use the `rem`-based `--font-2xs` through `--font-2xl` tokens and semantic CSS variables in [index.css](frontend/src/index.css).
  - Verify contrast in both **light** and **dark** themes.
- **i18n parity**: Always update [en.json](frontend/src/i18n/en.json) and [ja.json](frontend/src/i18n/ja.json) together with identical keys.
- **Common IR v0.2.0 synchronization**: Keep changes synchronized across [ir.schema.json](src/spurolabe/schema/ir.schema.json), [ir_builder.py](src/spurolabe/model/ir_builder.py), and [ir.ts](frontend/src/types/ir.ts).
- **Loopback-only server**: Keep `spurolabe dashboard` bound strictly to loopback hosts (`127.0.0.1`, `localhost`, `::1`).

### Verification Commands

Run the checks relevant to your changes before opening a pull request:

```bash
# Frontend lint, tests (writes .spurolabe/reports/junit/vitest.xml), and static + snapshot builds
npm --prefix frontend run lint
npm --prefix frontend run test -- --reporter=default --reporter=junit --outputFile=../.spurolabe/reports/junit/vitest.xml
npm --prefix frontend run build:all

# Backend tests (writes .spurolabe/reports/junit/pytest.xml)
.venv/bin/pytest -v --junitxml=.spurolabe/reports/junit/pytest.xml

# Spurolabe self-traceability gate (dogfooding check)
.venv/bin/spurolabe check

# Third-party license compliance and bundled notice verification
.venv/bin/python scripts/check_licenses.py
```

---

## 6. Third-Party Libraries & Assets Policy

- **Permissive licenses only**: New Python and npm runtime dependencies must use **Apache-2.0-compatible permissive licenses** (no copyleft licenses such as GPL/AGPL). Please discuss major new dependencies in an issue before adding them.
- **Keep license notices synchronized**: Whenever you add or update frontend dependencies, run:
  ```bash
  npm --prefix frontend run build:all && npm --prefix frontend run licenses:sync
  .venv/bin/python scripts/check_licenses.py
  ```
  This keeps [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt) and the embedded snapshot notice block in sync.
- **Inline SVG icons**: Implement UI icons as self-contained inline SVGs instead of adding external icon packs or assets.

---

## 7. Pull Request Guidelines & AI-Assisted Contributions

- **Keep PRs focused**: Prefer one logical change per pull request.
- **Commit style**: Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat(...)`, `fix(...)`, `docs(...)`, `test(...)`, `chore(...)`).
- **Explain verification clearly**: List the commands you ran and confirm whether you checked `spurolabe dashboard` (for Tier 2 changes) or ontology compatibility (for Tier 1 changes).
- **AI-assisted contributions are welcome**: Using AI coding agents (Claude Code, Cursor, Codex, Antigravity, etc.) is encouraged and fits Spurolabe's workflow. Contributors remain responsible for running checks, reviewing the diff, confirming rendered dashboard output for model changes, and understanding any modeling/ontology modifications.

---

## 8. License & Community

- **License**: By submitting a contribution, you agree that your work will be licensed under the **Apache License 2.0** (see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md)).
- **Community**: Please keep discussions respectful, constructive, and focused on technical clarity. Welcome newcomers and assume good intent.
