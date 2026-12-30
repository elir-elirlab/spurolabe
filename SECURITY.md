# Security Policy

Thank you for helping keep **Spurolabe** and its users safe.

---

## Supported Versions

Security fixes are provided for the latest release line:

| Version | Supported |
| --- | --- |
| `0.1.x` | Yes |
| `< 0.1.0` | No |

---

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues, pull requests, or discussions.

Instead, report vulnerabilities privately using **GitHub Private Vulnerability Reporting**:

1. Open the repository's **Security** tab on GitHub.
2. Click **Report a vulnerability** (under *Advisories*).
3. Submit a private report with as much of the following detail as possible:
   - Affected Spurolabe version (`spurolabe --version`)
   - OS (Windows, macOS, Linux, or WSL2), Python version, and Node.js version
   - Steps to reproduce or a minimal proof of concept (with private paths/secrets redacted)
   - Potential security impact and, if known, a suggested mitigation or fix

---

## Response Expectations

Spurolabe is maintained on a best-effort basis by a small open-source team.

- We aim to acknowledge new reports within **7 days**.
- After triage, we will work with you privately to validate the issue, develop a fix, and coordinate a release and advisory timeline.

---

## Security Model & Scope

Spurolabe is a local-first CLI and web dashboard tool.

### In Scope
- Bypassing the **loopback-only binding** (`127.0.0.1`, `localhost`, `::1`) enforced by `spurolabe dashboard`.
- **XSS / script injection** in exported single-file HTML snapshots or live dashboard Markdown/attachment previews.
- **Path traversal or symlink escape** via `/api/attachments` or `@attach` directives outside configured `attachment_paths`.
- **Unsafe URI scheme injection** via `--link-root`, `link_root`, or generated editor deep links.
- **Arbitrary code execution or unintended file writes** when parsing untrusted JUnit XML reports, ADR YAML frontmatter, or `.sysml` model files.

### Out of Scope
- Attacks requiring existing local privileged access on the user's machine.
- Executing an explicitly user-configured `OPENSYSML_BINARY` path.
- Vulnerabilities solely inside upstream `opensysml` / `sysml-grpc` (feel free to report them privately here if unsure, and we will help coordinate or escalate upstream).

---

## Disclosure Policy

We follow **coordinated vulnerability disclosure**: please give us a reasonable opportunity to investigate and ship a patched release before publishing details publicly. Once a fix is released, we will publish a GitHub Security Advisory summarizing the issue and remediation.
