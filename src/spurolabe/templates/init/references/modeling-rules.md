# Software MBSE Metamodel v1 & Modeling Rules (`Core Profile v1`)

Spurolabe follows a deterministic **Software MBSE Metamodel v1** designed so AI agents produce consistent, tool-checkable `.sysml` models without blocking future SysML v2 extensions.

## 1. Architecture: 3 Layers, 7 Packages, Clear Source of Truth

Model design intent in `.spurolabe/model/*.sysml`; let Spurolabe auto-collect implementation and execution evidence from code, Git, and JUnit XML. **Never hand-write test results or code links into `.sysml`.**

| Package | Layer | Core Elements | Status | Source of Truth |
|---|---|---|---|---|
| **1. Requirements** | Logical | `RequirementGroup`, Functional & Quality `Requirement`, `Constraint` | **Active** | AI (`.sysml`) |
| **2. Functional** | Logical | `UseCase` / `Actor` (black-box user goals) + unified `Feature / Function`; `SubFunction` (planned) | **Active** (`SubFunction` planned) | AI (`.sysml`) |
| **3. Structural** | Architectural | `SystemRoot`, `Component`, `Interface`, `Port`, `Connection` | **Active** | AI (`.sysml`) |
| **4. Behavioral** | Architectural | `StateMachine` (`state def`, `transition accept`); `ActivityFlow` (`action def`, `first ... then`, `decide`/`merge`, `fork`/`join`, optional `flow of`) | **Active** (State & Activity) | AI (`.sysml`) |
| **5. V&V** | Evidence | `TestCase`, `TestExecution`, `TestResult`; optional `VerificationCase` | **Active** | **Auto-collected** (`@req` + JUnit XML) |
| **6. Implementation** | Evidence | `CodeArtifact`, `TestArtifact`, `Commit` provenance | **Active** | **Auto-collected** (`@func` + Git + Tree-sitter reachability attribution) |
| **7. Governance** | Management | `--baseline` semantic Diff; `DesignDecision` ADR; `Risk` (planned) | **Active** (`Risk` planned) | Auto Diff / `.spurolabe/docs/decisions/*.md` |

## 2. Core Profile v1: Ontology & Naming Conventions

| Entity | SysML v2 Representation | Naming Convention | Multiplicity & Constraints |
|---|---|---|---|
| **SystemRoot** | `part def <App>SystemDef` + `part <'FUNC-SYS-0001'> <app>` | `*SystemDef` / lowerCamelCase | Usually 1 per repo; `doc /* ... */` required |
| **Component** | `part def <Name>Def` + `part <name> : <Name>Def` | `*Def` / lowerCamelCase | `doc /* ... */` required; max 2 nesting levels; **no IDs on definitions** |
| **Interface** | `item def <Msg>` + `port def <Name>Port` + `port` + `connect` | `*Port`, ports `*In`/`*Out` | Connect components only via `port`; use `item def`, never `attribute def` |
| **Actor** | External `part def <Role> { doc /* ... */ }` (not instantiated in assembly) | PascalCase | Referenced via `actor <usage> : <Role>;` inside `use case`; avoid shadowing type name |
| **UseCase** | `use case <'UC-DOM-NNNN'> <verbNoun>` with `subject` first, `actor`, `objective`, optional `include`, `perform action` | `verbNoun` lowerCamelCase | User Goal granularity; `doc /* ... */` required (`M3`); **no IDs on `use case def`** (`M1`); 0 use cases allowed |
| **Feature** | `perform action <'FUNC-DOM-NNNN'> <verbNoun>` inside `part def` | `verbNoun` lowerCamelCase | Must belong to a `Component` (`M4`); `doc /* ... */` required |
| **Requirement** | Parent `requirement <'REQ-SYS-0001'>` nesting leaf `requirement`s | Noun phrase lowerCamelCase | Tree depth **<= 5 levels** (`M2`); `doc /* ... */` required; every leaf needs `allocate` or `satisfy` |
| **Behavior** | `state def <Name>` + `exhibit state <name> : <Name>;` | PascalCase / states lowerCamelCase | No `done` state name; closed loops require `accept <Signal>` |
| **Constraint** | `requirement def <Name>Req` with `require constraint { ... }` or reusable `constraint def` | `*Req` suffix | Numeric bounds/invariants only; put prose specs in `doc` + `@req` tests |
| **Verification** | `verification def <Name>` (`objective { verify <req>; }`) + `verification <name> : <Name>` | PascalCase / lowerCamelCase | Requires `private import VerificationCases::*;`, concrete `verification` usage, and `satisfy` on target req |

### Functional vs. Quality Requirements & `DOMAIN` Codes

- Separate **Functional Requirements** (what features do, e.g. `REQ-UI-*`, `REQ-API-*`, `REQ-STR-*`) from **Quality / Non-Functional Requirements** (latency, security, limits, reliability, e.g. `REQ-PERF-*`, `REQ-SEC-*`, or a dedicated `qualityRequirements` group) so non-functional criteria are not forgotten.
- Choose consistent 2–8 uppercase `DOMAIN` codes per project matching `(?:REQ|FUNC|UC)-[A-Z][A-Z0-9]{1,7}-\d{4,}` (for example `SYS`, `UI`, `API`, `CLI`, `CORE`, `STR`, `AUTH`, `PERF`, `SEC`). Never rename or reuse retired IDs (`MR-01`).

### Modeling Language & Quoting Rules (`model_language`)

Read `model_language` from `.spurolabe/config.toml` (defaults to `"en"`). Write all `doc /* ... */` blocks, `.sysml` comments, and element names in that language following this 3-part quoting rule:

1. **Short-name IDs (`<'REQ-...'>`, `<'FUNC-...'>`, `<'UC-...'>`)**: Always single-quoted regardless of language because IDs contain hyphens.
2. **Element names (`package`, `part`, `port`, `action`, `state`, `requirement`)**: Keep ASCII-only names unquoted (`taskListUi`); wrap non-ASCII or spaced names in single quotes (`'タスク一覧表示'`, `connect '画面'.'送信口' to 'API'.'受信口';`).
3. **SysML keywords & standard library types (`part def`, `Integer`, `ScalarValues::*`)**: Never single-quote them.

### Single-Language vs. Multilingual Modeling (`model_locales`)

By default (`model_locales = []`), Spurolabe runs in **single-language mode** with zero localization overhead or diagnostics. To keep one canonical source language (e.g. English for OSS) while viewing models in additional languages, configure `model_locales = ["ja"]` (or multiple, e.g. `["ja", "es"]`) and `locale_paths = [".spurolabe/locales"]` in `.spurolabe/config.toml` (or initialize with `spurolabe init --lang en --locales ja`):

- Store translations in `.spurolabe/locales/<lang>.yaml` keyed by stable IDs (`REQ-*`, `FUNC-*`, `ADR-*`) for requirements/functions/decisions and qualified IDs for components/activities/behaviors. Metadata (`status`, `date`, `superseded_by`, `links`) stays strictly in the base ADR Markdown files; only prose (`title`, `context`, `decision`, `consequences`) is translated in `decisions:`.
- Each entry stores an 8-character SHA-256 `source_hash` of the base text so `spurolabe check` detects missing (`L1`), orphan (`L2`), and stale (`L3`) entries **non-blockingly** (`severity: info`). Invalid YAML (`L4`) emits a non-blocking `warning`.
- Run `spurolabe locale sync` after updating `.sysml` files to add skeletons for new elements (preserving existing translations and flagging stale `source_hash` entries). Pass `--prune` to remove orphan keys.

## 3. Canonical 8-Section File Layout

Always write `.sysml` sections in this fixed order (preserve the same section order if splitting large models across multiple files):

1. **Imports**: `private import ScalarValues::*;`
2. **Payloads & Signals**: `item def ...;`
3. **Ports**: `port def ... { ... }`
4. **Behaviors (Optional)**: `state def ... { ... }` and `action def ... { ... }` (Activity Flows)
5. **Actors & Component Definitions**: external `part def <Role>` Actors + `part def ... { doc ...; attribute ...; port ...; perform action <'FUNC-...'> ... }`
6. **System Assembly & Use Cases**: root `part def <App>SystemDef` (`part`, `connect`, `exhibit state`) + root `part <'FUNC-SYS-0001'>` + optional `use case <'UC-...'>`
7. **Requirements**: `requirement def ...` + `requirement <'REQ-SYS-0001'>` hierarchy (depth `<= 5`)
8. **Traceability Links**: all `satisfy <req> by <part>;`, `allocate <part>.<action> to <req>;`, and `allocate <useCase> to <req>;` statements at the end

## 4. Granularity Stop Rules (What to Model vs. Keep in Code)

| Element | **DO** Model in `.sysml` | **DO NOT** Model (Keep in Code) |
|---|---|---|
| `part` | Independent services, subsystems, UI clients, stores, or hardware boundaries connected by `port` / `connect`. | `utils` helpers, DTOs, internal helper classes, or one file per sub-part. |
| `port` / `item` | Cross-component APIs, CLI/IPC boundaries, events, and storage contracts. | Internal function arguments, local variables, or intra-module calls. |
| `action` (`FUNC`) | Use cases, endpoints, UI workflows, CLI commands, jobs (one `FUNC` can map to multiple `@func` symbols). | Individual `if`/`for` branches, getters/setters, private helpers, thin wrappers. |
| `state` | Lifecycles where current state restricts operations (`open -> completed`). | Simple boolean enable/disable flags. |
| `requirement` (`REQ`) | Verifiable **leaf requirements** (depth `<= 5`) passing/failing via `@req` tests or `require constraint`. | Implementation mandates ("function X must use variable Y") or >= 6-level over-nesting. |

## 5. Modeling Rules (`MR-01`–`MR-10`) & OpenSysML Pitfalls

| ID | Rule |
|---|---|
| `MR-01` | Assign immutable single-quoted IDs `<'REQ-...'>` / `<'FUNC-...'>` / `<'UC-...'>` only on **Usages**, never `Definition`s (`M1`). |
| `MR-02` | Distinguish functional and quality requirements; document verifiable criteria in `doc /* ... */` (`M3`) using `model_language`. |
| `MR-03` | Keep Logical elements (`Requirement`, `Feature`) independent of framework/implementation details (`Architectural` / code). |
| `MR-04` | Keep requirement depth `<= 5` (`M2`) and link every leaf requirement via `allocate` or `satisfy` (`W2`). |
| `MR-05` | Own every action `FUNC` inside a `Component` (`M4`) and connect components via `item def` + `port def` + `connect`. |
| `MR-06` | Avoid `state done` (`StateAction::done` conflict); guard closed `state def` loops with `accept <Signal>`; write `if cond ? a else b` (never `?:`). |
| `MR-07` | Follow the canonical 8-section file layout above for deterministic model structure and stable `--baseline` diffs. |
| `MR-08` | Never self-report completion; rely solely on `@func`/`@req` scans and JUnit XML results. |
| `MR-09` | Snapshot `--baseline` before editing existing features and verify zero unintended `Regression:` or `orphan_code_links`. |
| `MR-10` | Never invent unconfirmed behavior; leave unverified items `unlinked` or note `TBD` in `doc /* ... */`. |

**UseCase & Actor Conventions (OpenSysML 0.14.1)**:
- Write `subject <name> = <rootPart>;` as the **first** statement inside every `use case` block (omitting or placing it after `actor` triggers `subject-parameter-position`).
- Link shared sub-use-cases with `include <otherUseCase>;` (do **not** write `include use case <name>;`, which creates an unlinked local usage).
- Link related Activity Flows with `perform action <nonKeywordName> : <ActivityDef>;` (never name it `flow`, which is a reserved keyword in OpenSysML 0.14.1).
- Use `User Goal` granularity (one coherent goal per Actor delivering measurable value) rather than per-button actions or internal helpers. Having 0 UseCases is valid for small libraries.

**Future Extension Anchors** (`analysis def`; `SubFunction` multi-layer separation): Valid future SysML v2 constructs never break Spurolabe's Open-World Linter (`spurolabe check`), while `action def` Activity Flows, `constraint def` / `verification def`, `use case` / `actor`, and ADRs are actively supported in v0.1.0.

### Activity Flow Conventions (`action def`)

Model **how existing `FUNC`s connect** without duplicating parameter specs that already live in code:

- **Reuse existing `FUNC`s**: Reference `part.action` usages directly (`'<root>'.'<part>'.'<action>'`) inside `action def` — never duplicate `perform action <'FUNC-...'>` definitions inside the flow.
- **Control flow primary, data labels optional**: Connect steps with `first A then B;`. Add `flow of '<ItemDef>' from A to B;` **only** at boundaries where knowing the conceptual data name helps — never add `in`/`out` parameter declarations just for visualization (view real parameter signatures via `@func` code snippets in the Inspector).
- **Coarse control structures only**: Use `decide` (`if`/`else`), `merge`, `fork`, and `join` for meaningful business branches and parallel stages. Omit `null` checks, retries, and `for` loops.
- **Multi-`FUNC` coverage target**: Model an `action def` Activity Flow for **every end-to-end scenario where 2 or more `FUNC`s collaborate** (CLI commands, API workflows, UI flows, batch jobs) so Change Impact's 1-hop Activity Graph traces upstream/downstream ripples accurately. Skip trivial single-`FUNC` paths (`start -> A -> done`).
- **Step granularity stop rule**: Keep each flow to **5–15 `FUNC`-level steps** (existing `part.action` usages plus meaningful business `decide`/`merge` and `fork`/`join`). Keep `null` checks, retries, loops, and internal helpers in `@func` code or `@attach` design notes.
- **Multi-file option**: Larger repositories can split `action def` flows into `.spurolabe/model/flows.sysml` alongside `system.sysml` (Spurolabe automatically loads all `.spurolabe/model/*.sysml` files).
- **OpenSysML 0.14.1 pitfalls**:
  - Place `decide '<name>';` **immediately** before its `if ... then ...; else ...;` lines (no `first ... then` statement in between, otherwise OpenSysML emits `nonstandard-notation` and attaches the branch to `start`).
  - After a referenced `part.action`, always write explicit `first A then B;` instead of bare `then B;`.

### Constraint & Verification Conventions (`constraint def` & `verification def`)

- **Reusable `constraint def`**: Define numeric bounds once in `constraint def <Name> { in ...; ... }` and reference it via `require constraint <usage> : <Name> { in ... = ...; }` inside `requirement def`.
- **Automatic `verification def` evaluation**: Add `private import VerificationCases::*;`, define `verification def <Case>` with `objective { verify <req>; }` and `return verdict : VerdictKind = ...;`, and instantiate a concrete `verification <usage> : <Case> { subject ... = ...; }` alongside `satisfy <req> by <part>;` so `opensysml` evaluates it automatically into `model_verifications[]`.
- **Empirical evidence rule (`MR-08`)**: Passing model constraints or verification cases never replace `@req` tests (`unlinked` remains until JUnit XML verifies the leaf requirement), whereas any `fails` / `unresolved` constraint or `fail` / `error` verification case immediately marks the requirement `fail` and blocks CI.

### Design Decision (ADR) Conventions

- **Storage & format**: Store ADRs under `.spurolabe/docs/decisions/NNNN-<slug>.md` (configurable via `decision_paths` in `.spurolabe/config.toml`) with YAML frontmatter (`id: ADR-NNNN`, `status: proposed | accepted | deprecated | superseded`, optional `date`, `superseded_by`, `links: [REQ-..., FUNC-...]`) and H2 sections `## Context`, `## Decision`, `## Consequences`.
- **Immutable history**: Never overwrite an old ADR when changing direction; add a new ADR and update the older ADR's `status` to `superseded` with `superseded_by: ADR-NNNN`. Historical (`deprecated` / `superseded`) ADRs never emit broken-link warnings.

### Requirement Attachments (`@attach`)

- **Storage**: Place requirement-specific artifacts under `.spurolabe/attachments/<REQ-ID>/<kebab-case-name>.<ext>` and shared artifacts under `.spurolabe/attachments/shared/<kebab-case-name>.<ext>` (configurable via `attachment_paths` in `.spurolabe/config.toml`).
- **Declaration**: Inside a requirement's `doc /* ... */` block, add one `@attach <relative-path> [optional label]` line per file (wrap paths containing spaces in `"..."`). Paths resolve strictly inside `attachment_paths`; missing or out-of-root paths emit non-fatal warnings (`W_ATTACHMENT_MISSING` / `W_ATTACHMENT_OUTSIDE_ROOT`).
- **Metadata-only IR**: Single-file HTML snapshots never inline attachment payloads; live preview (including rendered Markdown, JSON pretty-printing, text, and images) runs through `spurolabe dashboard`.

## 6. Verified Canonical `.sysml` Starter Template

Parses with **0 errors and 0 warnings** (including Open-World Linter `M1`–`M4`) on OpenSysML 0.14.1:

```sysml
package SampleApp {
    // 1. Imports
    private import ScalarValues::*;

    // 2. Payloads & Signals
    item def RequestPayload;
    item def ResponsePayload;
    item def CompleteJob;

    // 3. Ports
    port def ServicePort {
        in item req : RequestPayload;
        out item res : ResponsePayload;
    }

    // 4. Behaviors (Optional: State Machine & Activity Flow)
    state def JobLifecycle {
        entry; then open;
        state open;
        state completed;
        transition open_to_completed
            first open
            accept CompleteJob
            then completed;
    }

    action def SubmitAndProcessJobFlow {
        doc /* End-to-end flow connecting UI submission to backend job execution. */
        first start then sampleSystem.client.submitJob;
        first sampleSystem.client.submitJob then sampleSystem.worker.processJob;
        first sampleSystem.worker.processJob then done;

        flow of RequestPayload
            from sampleSystem.client.submitJob
            to sampleSystem.worker.processJob;
    }

    // 5. Actors & Component Definitions
    part def Operator {
        doc /* External user submitting and monitoring jobs. */
    }

    part def ClientDef {
        doc /* Frontend client issuing requests to the backend service. */
        port apiOut : ~ServicePort;

        perform action <'FUNC-UI-0001'> submitJob {
            doc /* Submit a new job from the user interface. */
        }
    }

    part def WorkerServiceDef {
        doc /* Backend service validating and executing submitted jobs. */
        attribute maxRetries : Integer = 3;
        port apiIn : ServicePort;

        perform action <'FUNC-API-0001'> processJob {
            doc /* Validate payload and execute the requested job. */
        }
    }

    // 6. System Assembly & Use Cases
    part def SampleSystemDef {
        doc /* Root architecture connecting client and worker service. */
        part client : ClientDef;
        part worker : WorkerServiceDef;

        connect client.apiOut to worker.apiIn;
        exhibit state lifecycle : JobLifecycle;
    }

    part <'FUNC-SYS-0001'> sampleSystem : SampleSystemDef {
        doc /* Top-level application instance. */
    }

    use case <'UC-APP-0001'> submitAndRunJob {
        doc /* Submit a job through the UI and execute it on the backend worker. */
        subject sys = sampleSystem;
        actor operator : Operator;
        objective {
            doc /* Complete submitted jobs reliably within retry limits. */
        }
        perform action jobFlow : SubmitAndProcessJobFlow;
    }

    // 7. Requirements (Functional + Quality/Constraint)
    requirement def RetryLimitReq {
        subject svc : WorkerServiceDef;
        require constraint { svc.maxRetries <= 5 }
    }

    requirement <'REQ-SYS-0001'> systemReqs {
        doc /* Top-level requirements for SampleApp. */

        requirement <'REQ-UI-0001'> jobSubmission {
            doc /* Users can submit jobs through the client UI. */
        }

        requirement <'REQ-API-0001'> jobProcessing {
            doc /* Worker service validates payloads and processes submitted jobs. */
        }

        requirement <'REQ-PERF-0001'> retryBound : RetryLimitReq {
            doc /* Quality limit: worker retry count must not exceed 5 attempts. */
        }
    }

    // 8. Traceability Links
    satisfy systemReqs.retryBound by sampleSystem.worker;
    allocate sampleSystem.client.submitJob to systemReqs.jobSubmission;
    allocate sampleSystem.worker.processJob to systemReqs.jobProcessing;
    allocate submitAndRunJob to systemReqs.jobSubmission;
    allocate submitAndRunJob to systemReqs.jobProcessing;
}
```
