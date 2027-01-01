package SpurolabeSystem {
    // 1. Imports
    private import ScalarValues::*;

    // 2. Payloads & Signals
    item def AnalysisRequest;
    item def CommonIRData;
    item def SnapshotHtml;
    item def UiStream;

    // 3. Ports
    port def AnalysisPort {
        in item request : AnalysisRequest;
        out item result : CommonIRData;
    }

    port def IrTransferPort {
        in item irInput : CommonIRData;
    }

    port def SnapshotOutputPort {
        in item irInput : CommonIRData;
        out item htmlOutput : SnapshotHtml;
    }

    port def DashboardHttpPort {
        in item irInput : CommonIRData;
        out item uiResponse : UiStream;
    }

    // 4. Behaviors (Activity Flows)
    action def VVAnalysisPipeline {
        doc /* Primary execution flow for spurolabe check / export (ordering, parallel join, branching, and logical data flow). */
        in attribute hasBaseline : Boolean;

        first start then spurolabeApp.cli.runVvCheck;
        first spurolabeApp.cli.runVvCheck then startParallelCollection;

        fork startParallelCollection;
            then spurolabeApp.analysisEngine.extractModelAndLint;
            then spurolabeApp.analysisEngine.extractCodeTags;
            then spurolabeApp.analysisEngine.analyzeCodeAttribution;
            then spurolabeApp.analysisEngine.matchJunitTests;
            then spurolabeApp.analysisEngine.collectGitChangedFiles;
            then spurolabeApp.analysisEngine.extractAdrDecisions;
            then spurolabeApp.analysisEngine.resolveReqAttachments;
            then spurolabeApp.analysisEngine.scanModelLocales;

        join joinCollectedResults;
        first spurolabeApp.analysisEngine.extractModelAndLint then joinCollectedResults;
        first spurolabeApp.analysisEngine.extractCodeTags then joinCollectedResults;
        first spurolabeApp.analysisEngine.analyzeCodeAttribution then joinCollectedResults;
        first spurolabeApp.analysisEngine.matchJunitTests then joinCollectedResults;
        first spurolabeApp.analysisEngine.collectGitChangedFiles then joinCollectedResults;
        first spurolabeApp.analysisEngine.extractAdrDecisions then joinCollectedResults;
        first spurolabeApp.analysisEngine.resolveReqAttachments then joinCollectedResults;
        first spurolabeApp.analysisEngine.scanModelLocales then joinCollectedResults;
        first joinCollectedResults then spurolabeApp.analysisEngine.buildAndValidateIr;

        first spurolabeApp.analysisEngine.buildAndValidateIr then decideBaselineCompare;

        decide decideBaselineCompare;
            if hasBaseline then spurolabeApp.analysisEngine.computeBaselineSemanticDiff;
            else mergeBeforeExport;

        merge mergeBeforeExport;
        first spurolabeApp.analysisEngine.computeBaselineSemanticDiff then mergeBeforeExport;
        first mergeBeforeExport then spurolabeApp.cli.exportArtifacts;
        first spurolabeApp.cli.exportArtifacts then done;

        flow of CommonIRData from spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeApp.cli.exportArtifacts;
    }

    action def WorkspaceInitDiscoverFlow {
        doc /* Repository structure scanning flow shared by spurolabe init / discover. */
        in attribute isInitMode : Boolean;

        first start then decideEntryCommand;

        decide decideEntryCommand;
            if isInitMode then spurolabeApp.cli.initWorkspace;
            else spurolabeApp.cli.discoverProject;

        merge mergeBeforeScan;
        first spurolabeApp.cli.initWorkspace then mergeBeforeScan;
        first spurolabeApp.cli.discoverProject then mergeBeforeScan;
        first mergeBeforeScan then spurolabeApp.analysisEngine.scanRepositoryLayout;
        first spurolabeApp.analysisEngine.scanRepositoryLayout then done;
    }

    action def WorkspaceSyncFreshnessFlow {
        doc /* Managed asset drift detection in spurolabe check through update via spurolabe sync. */
        in attribute hasManagedDrift : Boolean;

        first start then spurolabeApp.cli.runVvCheck;
        first spurolabeApp.cli.runVvCheck then decideSyncNeeded;

        decide decideSyncNeeded;
            if hasManagedDrift then spurolabeApp.cli.syncWorkspace;
            else mergeSyncDone;

        merge mergeSyncDone;
        first spurolabeApp.cli.syncWorkspace then mergeSyncDone;
        first mergeSyncDone then done;
    }

    action def LiveDashboardAnalysisFlow {
        doc /* Flow from IR delivery to view rendering and impact analysis when running spurolabe dashboard. */

        first start then spurolabeApp.analysisEngine.buildAndValidateIr;
        first spurolabeApp.analysisEngine.buildAndValidateIr then spurolabeApp.server.serveDashboardApi;
        first spurolabeApp.server.serveDashboardApi then spurolabeApp.webUi.formatIrAndEditorLinks;
        first spurolabeApp.webUi.formatIrAndEditorLinks then spurolabeApp.webUi.renderDashboardShellAndSummary;
        first spurolabeApp.webUi.renderDashboardShellAndSummary then forkViewRendering;

        fork forkViewRendering;
            then spurolabeApp.webUi.renderArchitectureAndBehaviorDiagrams;
            then spurolabeApp.webUi.renderRequirementsAndVerificationViews;
            then spurolabeApp.webUi.renderFileTraceabilityView;
            then spurolabeApp.webUi.renderChangeImpactView;

        join joinViewRendering;
        first spurolabeApp.webUi.renderArchitectureAndBehaviorDiagrams then joinViewRendering;
        first spurolabeApp.webUi.renderRequirementsAndVerificationViews then joinViewRendering;
        first spurolabeApp.webUi.renderFileTraceabilityView then joinViewRendering;
        first spurolabeApp.webUi.renderChangeImpactView then joinViewRendering;
        first joinViewRendering then done;

        flow of CommonIRData from spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeApp.server.serveDashboardApi;
        flow of UiStream from spurolabeApp.server.serveDashboardApi to spurolabeApp.webUi.renderDashboardShellAndSummary;
    }

    action def OfflineHtmlSnapshotFlow {
        doc /* Flow for exporting a standalone single-file HTML snapshot via spurolabe export --format html and viewing it offline. */

        first start then spurolabeApp.cli.exportArtifacts;
        first spurolabeApp.cli.exportArtifacts then spurolabeApp.analysisEngine.buildAndValidateIr;
        first spurolabeApp.analysisEngine.buildAndValidateIr then spurolabeApp.server.generateOfflineHtml;
        first spurolabeApp.server.generateOfflineHtml then spurolabeApp.webUi.formatIrAndEditorLinks;
        first spurolabeApp.webUi.formatIrAndEditorLinks then spurolabeApp.webUi.renderDashboardShellAndSummary;
        first spurolabeApp.webUi.renderDashboardShellAndSummary then done;

        flow of CommonIRData from spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeApp.server.generateOfflineHtml;
        flow of SnapshotHtml from spurolabeApp.server.generateOfflineHtml to spurolabeApp.webUi.renderDashboardShellAndSummary;
    }

    action def ChangeImpactWhatIfFlow {
        doc /* Analysis flow for current changes (Git/baseline diff) and What-If simulation in spurolabe impact. */
        in attribute hasExistingIr : Boolean;

        first start then spurolabeApp.cli.runImpactCli;
        first spurolabeApp.cli.runImpactCli then decideIrSource;

        decide decideIrSource;
            if hasExistingIr then mergeBeforeImpact;
            else spurolabeApp.analysisEngine.buildAndValidateIr;

        merge mergeBeforeImpact;
        first spurolabeApp.analysisEngine.buildAndValidateIr then mergeBeforeImpact;
        first mergeBeforeImpact then spurolabeApp.analysisEngine.analyzeChangeImpactWhatIf;
        first spurolabeApp.analysisEngine.analyzeChangeImpactWhatIf then done;

        flow of CommonIRData from spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeApp.analysisEngine.analyzeChangeImpactWhatIf;
    }

    // 5. Actors (External Roles) & Component Definitions
    part def Developer {
        doc /* Software engineer configuring, checking, and exploring Spurolabe locally. */
    }
    part def AiCodingAgent {
        doc /* AI coding assistant updating models, code tags, and running verification gates. */
    }
    part def CiPipeline {
        doc /* Automated CI runner enforcing traceability and regression gates on pull requests. */
    }
    part def Reviewer {
        doc /* Tech lead or reviewer inspecting snapshots, AI-inferred drafts, and change impact. */
    }

    part def CliEntryDef {
        doc /* Typer CLI entry point providing init / sync / discover / check / export / impact / dashboard / locale subcommands. */
        port analysisOut : ~AnalysisPort;
        port exportOut : ~SnapshotOutputPort;

        perform action <'FUNC-CLI-0001'> initWorkspace {
            doc /* Auto-detect existing repository layout and scaffold .spurolabe/ config, starter SysML model, and two bundled Agent Skills (spurolabe / spurolabe-import). */
        }
        perform action <'FUNC-CLI-0002'> runVvCheck {
            doc /* Display V&V traceability checks, semantic diff summary, and non-blocking AI-inferred review counts, returning the CI gate exit code. */
        }
        perform action <'FUNC-CLI-0003'> exportArtifacts {
            doc /* Export Common IR v0.2.0 JSON or a self-contained single-file HTML snapshot. */
        }
        perform action <'FUNC-CLI-0004'> discoverProject {
            doc /* Scan directory layout, docs, modules, tests, and existing tags of an existing project and output JSON or a summary. */
        }
        perform action <'FUNC-CLI-0005'> syncWorkspace {
            doc /* Update installed Agent Skills and managed files while preserving existing .sysml models, ADRs, and config.toml, hinting at newly added config keys. */
        }
        perform action <'FUNC-CLI-0006'> runImpactCli {
            doc /* Execute spurolabe impact to output direct/indirect impact and affected tests for Git/baseline diffs or What-If simulations in summary, json, or --tests-only format. */
        }
        perform action <'FUNC-CLI-0007'> syncModelLocalesCli {
            doc /* Generate and sync sidecar translation YAML files for multilingual models via spurolabe locale sync. */
        }
    }

    part def AnalysisEngineDef {
        doc /* Core engine handling OpenSysML parsing, code scanning, Tree-sitter multi-language code attribution, JUnit matching, IR generation, and semantic diffing. */
        attribute maxSnippetLines : Integer = 40;
        port analysisIn : AnalysisPort;
        port irOut : ~IrTransferPort;

        perform action <'FUNC-MOD-0001'> extractModelAndLint {
            doc /* Parse SysML v2 models via the opensysml SDK, extract [INFERRED] review attributes, and run the Open-World Ontology Linter (M1-M4). */
        }
        perform action <'FUNC-MOD-0002'> extractCodeTags {
            doc /* Extract @func / @req tags and up to 40-line code snippets across Python, TypeScript/JS, Rust, C++, and other source files. */
        }
        perform action <'FUNC-MOD-0003'> matchJunitTests {
            doc /* Merge multi-language JUnit XML reports and match execution outcomes to @req tests using the 3-tier matching rule. */
        }
        perform action <'FUNC-MOD-0004'> buildAndValidateIr {
            doc /* Assemble deterministic Common IR v0.2.0 JSON with 4-value traffic-light statuses and validate against JSON Schema. */
        }
        perform action <'FUNC-MOD-0005'> computeBaselineSemanticDiff {
            doc /* Compute semantic diffs (including review_status changes) and V&V regressions/improvements resilient to sequential ID or line-number shifts. */
        }
        perform action <'FUNC-MOD-0006'> collectGitChangedFiles {
            doc /* Collect changed files from the working tree or --git-base comparison and record them in IR provenance. */
        }
        perform action <'FUNC-MOD-0007'> extractAdrDecisions {
            doc /* Scan YAML-frontmatter ADRs under .spurolabe/docs/decisions/, integrate them into IR, and validate links. */
        }
        perform action <'FUNC-MOD-0008'> scanRepositoryLayout {
            doc /* Lightly scan source/test roots, docs, languages, and existing tags without starting OpenSysML. */
        }
        perform action <'FUNC-MOD-0009'> resolveReqAttachments {
            doc /* Parse @attach directives in requirement doc blocks and resolve metadata and missing-link warnings under .spurolabe/attachments/. */
        }
        perform action <'FUNC-MOD-0010'> analyzeChangeImpactWhatIf {
            doc /* Compute direct impact, 1-hop indirect impact (architecture connections and Activity Flows), related ADRs, and tests to rerun from file diffs, model diffs, or arbitrary targets. */
        }
        perform action <'FUNC-MOD-0011'> scanModelLocales {
            doc /* Load .spurolabe/locales/<lang>.yaml, detect missing, orphan, and stale translations (L1-L4) non-blockingly via source_hash, and attach localization data to IR. */
        }
        perform action <'FUNC-MOD-0012'> analyzeCodeAttribution {
            doc /* Build multi-language Tree-sitter symbol graphs (Python, TS/JS, Rust, C++) to compute @func reachability attribution (U0-U3), audit @spurolabe-ignore overrides, and merge Cobertura XML / LCOV dynamic line coverage (U4). */
        }
    }

    part def DashboardServerDef {
        doc /* Backend serving the FastAPI local dashboard API and generating standalone single-file HTML snapshots. */
        port irIn : IrTransferPort;
        port snapshotIn : SnapshotOutputPort;
        port httpOut : ~DashboardHttpPort;

        perform action <'FUNC-API-0001'> serveDashboardApi {
            doc /* Serve /api/health, /api/ir, /api/refresh, and React static assets strictly on loopback addresses. */
        }
        perform action <'FUNC-API-0002'> generateOfflineHtml {
            doc /* Render standalone HTML with safely escaped inline window.__SPUROLABE_IR__ JSON. */
        }
    }

    part def DashboardUiDef {
        doc /* React 19 + Vite 6-screen traceability UI (Summary, System/Behavior Diagrams, Requirements, Verification, Files, and Impact Analysis). */
        port httpIn : DashboardHttpPort;

        perform action <'FUNC-UI-0001'> renderDashboardShellAndSummary {
            doc /* Render app shell, header, inspector, summary (health chart, code attribution & dynamic coverage KPI, next actions, diff details including attribution and coverage deltas), IR loading, and theme/language toggles. */
        }
        perform action <'FUNC-UI-0002'> formatIrAndEditorLinks {
            doc /* Build requirement trees, fallback nodes, normalized vscode:// deep links, and localized IR projections. */
        }
        perform action <'FUNC-UI-0003'> renderChangeImpactView {
            doc /* Render direct/indirect impact trees and affected tests from Git diffs or What-If simulation targets. */
        }
        perform action <'FUNC-UI-0004'> renderArchitectureAndBehaviorDiagrams {
            doc /* Render architecture, activity flow, and state machine diagrams with view switching and persisted node layouts. */
        }
        perform action <'FUNC-UI-0005'> renderRequirementsAndVerificationViews {
            doc /* Render collapsible requirement trees, verification matrix, test execution outcome badges, and the code attribution panel (unmodeled & U4 uncovered filters, dynamic coverage badges, audited @spurolabe-ignore list, and Live-only /api/source preview vs. metadata-only Snapshots). */
        }
        perform action <'FUNC-UI-0006'> renderFileTraceabilityView {
            doc /* Render the independent Files tab with a searchable workspace file tree and reverse-lookup traceability view (single file or directory selection, tag/attribution breakdown, and Hierarchy/Flat toggle for linked functions, requirements, tests, and ADRs). */
        }
    }

    // 6. System Assembly
    part def SpurolabeSystemDef {
        doc /* Overall Spurolabe architecture connecting CLI, analysis engine, FastAPI server, and React UI. */
        part cli : CliEntryDef;
        part analysisEngine : AnalysisEngineDef;
        part server : DashboardServerDef;
        part webUi : DashboardUiDef;

        connect cli.analysisOut to analysisEngine.analysisIn;
        connect cli.exportOut to server.snapshotIn;
        connect analysisEngine.irOut to server.irIn;
        connect server.httpOut to webUi.httpIn;
    }

    part <'FUNC-SYS-0001'> spurolabeApp : SpurolabeSystemDef {
        doc /* Root instance of the Spurolabe application system. */
    }

    // 6b. Use Cases (Black-box User Goals)
    use case <'UC-CLI-0001'> bootstrapWorkspace {
        doc /* Initialize .spurolabe/ configuration, starter models, and Agent Skills or discover an existing project layout. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor agent : AiCodingAgent;
        objective {
            doc /* Onboard a new or existing repository to Spurolabe traceability with minimal manual setup. */
        }
        perform action initFlow : WorkspaceInitDiscoverFlow;
    }

    use case <'UC-CLI-0002'> syncManagedAssets {
        doc /* Update installed Agent Skills and managed workspace files without overwriting user models, ADRs, or config. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor agent : AiCodingAgent;
        objective {
            doc /* Keep bundled skills and managed assets aligned after upgrading Spurolabe. */
        }
        perform action syncFlow : WorkspaceSyncFreshnessFlow;
    }

    use case <'UC-CLI-0003'> runQualityGate {
        doc /* Validate SysML models, code tags, JUnit outcomes, and baseline regressions locally or in CI. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor agent : AiCodingAgent;
        actor ci : CiPipeline;
        objective {
            doc /* Catch broken traceability links, failing tests, and V&V regressions before merging changes. */
        }
        perform action pipeline : VVAnalysisPipeline;
    }

    use case <'UC-CLI-0004'> analyzeChangeImpact {
        doc /* Compute direct/indirect impact, affected use cases, ADRs, and tests from Git diffs or What-If targets. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor agent : AiCodingAgent;
        actor reviewer : Reviewer;
        objective {
            doc /* Scope reviews and selective test reruns accurately before and after editing code or models. */
        }
        perform action impactFlow : ChangeImpactWhatIfFlow;
    }

    use case <'UC-CLI-0005'> exportOfflineSnapshot {
        doc /* Generate validated Common IR JSON or a self-contained single-file HTML snapshot for sharing. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor ci : CiPipeline;
        actor reviewer : Reviewer;
        objective {
            doc /* Archive and share traceability evidence that opens offline without running a server. */
        }
        perform action snapshotFlow : OfflineHtmlSnapshotFlow;
    }

    use case <'UC-CLI-0006'> syncModelTranslations {
        doc /* Scaffold and check freshness of multilingual sidecar YAML translations for canonical models. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor agent : AiCodingAgent;
        objective {
            doc /* Maintain localized model documentation without duplicating canonical .sysml structures. */
        }
    }

    use case <'UC-UI-0001'> exploreDashboardAndFiles {
        doc /* Launch the loopback dashboard to inspect use cases, architecture, flows, requirements, ADRs, attachments, and files. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor reviewer : Reviewer;
        objective {
            doc /* Understand system structure, design rationale, and reverse file traceability in one UI. */
        }
        perform action dashboardFlow : LiveDashboardAnalysisFlow;
    }

    use case <'UC-UI-0002'> auditCodeAttribution {
        doc /* Inspect unmodeled files/entrypoints/functions, audited ignore overrides, and dynamic line coverage. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor ci : CiPipeline;
        actor reviewer : Reviewer;
        objective {
            doc /* Prevent unmodeled or uncovered production code from bypassing traceability checks. */
        }
        perform action gateFlow : VVAnalysisPipeline;
    }

    use case <'UC-UI-0003'> reviewInferredDrafts {
        doc /* Identify AI-inferred model elements awaiting confirmation and track confirmation transitions in baseline diffs. */
        subject sys = spurolabeApp;
        actor dev : Developer;
        actor reviewer : Reviewer;
        objective {
            doc /* Ensure AI-generated model assumptions are explicitly reviewed by humans. */
        }
    }

    // 7. Requirements (Functional + Quality/Security)
    requirement def MaxSnippetLinesReq {
        subject engine : AnalysisEngineDef;
        require constraint { engine.maxSnippetLines <= 40 }
    }

    requirement <'REQ-SYS-0001'> spurolabeSystemReqs {
        doc /* Top-level requirements for the entire Spurolabe system. */

        requirement <'REQ-SYS-0002'> functionalReqs {
            doc /* Functional requirements covering CLI, model analysis, traceability, design knowledge integration, and dashboard API/UI. */

            requirement <'REQ-SYS-0003'> cliWorkspaceReqs {
                doc /* Requirements for workspace initialization, discovery, sync, CI gating, and artifact export via CLI subcommands. */

                requirement <'REQ-CLI-0001'> workspaceInit {
                    doc /* spurolabe init auto-detects existing layout and safely scaffolds .spurolabe/ configuration and two target-specific Agent Skills (spurolabe / spurolabe-import). */
                }
                requirement <'REQ-CLI-0003'> existingProjectDiscovery {
                    doc /* spurolabe init detects existing layout and installs two skills, and spurolabe discover outputs onboarding inventory. */
                }
                requirement <'REQ-CLI-0004'> workspaceManagedSync {
                    doc /* spurolabe sync updates installed skills and managed files without overwriting user assets and hints at new config keys, while spurolabe check non-blockingly detects staleness. */
                }
                requirement <'REQ-CLI-0002'> ciGateAndExport {
                    doc /* spurolabe check (allowing unlinked by default, enforcing 100% under --strict) and export emit JSON and standalone HTML artifacts. */
                }
                requirement <'REQ-CLI-0005'> regressionCiGate {
                    doc /* With --baseline, block leaf requirement V&V regressions with exit 1 by default while still allowing planned unlinked items, providing --allow-regression for intentional overrides. */
                }
                requirement <'REQ-CLI-0006'> impactAndWhatIfCli {
                    doc /* spurolabe impact analyzes Git changes (including --git-base and --baseline model diffs) and What-If simulations from arbitrary targets or files, outputting direct/1-hop indirect impact, ADRs, and tests in summary, json, or --tests-only format. */
                }
                requirement <'REQ-CLI-0007'> multilingualInitAndLocaleSyncCli {
                    doc /* Provide spurolabe init --locales for multilingual workspace initialization and spurolabe locale sync (--dry-run / --prune) for sidecar translation scaffolding and freshness management. */
                }
            }

            requirement <'REQ-SYS-0004'> modelAnalysisReqs {
                doc /* Requirements for SysML v2 extraction, Open-World linting, and behavior/hierarchy/verification modeling. */

                requirement <'REQ-MOD-0001'> modelExtractionAndOpenWorldLinter {
                    doc /* Normalized IR extraction via OpenSysMLAdapter and Open-World Ontology Linter rules (M1-M4). */

                    requirement <'REQ-MOD-0007'> normalizedModelExtraction {
                        doc /* OpenSysMLAdapter extracts normalized IR from SysML v2 models (including non-ASCII names, constraints, verification cases, and future syntax) and provides remediation guidance on engine startup failure. */
                    }
                    requirement <'REQ-MOD-0008'> m1NoIdOnDefinition {
                        doc /* M1_ID_ON_DEFINITION (error / CI blocking): report an error when <'REQ-...'> or <'FUNC-...'> is attached to definitions such as part def, requirement def, action def, or state def. */
                    }
                    requirement <'REQ-MOD-0009'> m2MaxRequirementDepth {
                        doc /* M2_REQ_DEPTH_EXCEEDED (warning): warn when requirement tree nesting reaches depth 6 or deeper while allowing depth 5 or less. */
                    }
                    requirement <'REQ-MOD-0010'> m3MissingDocComment {
                        doc /* M3_MISSING_DOC (warning): warn once per missing doc block comment on Components, Features, and Requirements. */
                    }
                    requirement <'REQ-MOD-0011'> m4UnownedFeature {
                        doc /* M4_UNOWNED_FEATURE (warning): warn when a perform action / action FUNC is not owned by any Component (excluding root parts). */
                    }
                }
                requirement <'REQ-MOD-0013'> activityFlowRepresentation {
                    doc /* Extract and visualize processing steps and data flows (flow / first ... then) defined with action def. */
                }
                requirement <'REQ-MOD-0014'> useCaseAndFunctionHierarchy {
                    doc /* Extract, validate, localize, diff, impact-analyze, and visualize SysML v2 UseCases and Actors (use case / actor / subject / objective / include / activity / requirement links) across CLI, IR, and dashboard views. */
                }
                requirement <'REQ-MOD-0015'> modelVerificationCases {
                    doc /* Support extracting, evaluating, and displaying reusable constraint def and verification def cases across IR, CI gates, and dashboard views. */
                }
                requirement <'REQ-MOD-0016'> sidecarModelLocalization {
                    doc /* Allow switching between single-language and opt-in multilingual modeling (model_locales), detect missing, orphan, and stale translations non-blockingly via source_hash, and provide language toggling with fallback in the dashboard and standalone HTML snapshots. */
                }
            }

            requirement <'REQ-SYS-0005'> traceabilityAndDiffReqs {
                doc /* Requirements for code tag scanning, test matching, semantic baseline diffing, and AI-inferred review tracking. */

                requirement <'REQ-MOD-0002'> codeTagScanner {
                    doc /* Accurately extract valid @func / @req links while ignoring fake tags inside Python multiline strings. */
                }
                requirement <'REQ-MOD-0003'> polyglotJunitMatchingAndRollup {
                    doc /* Merge multi-language JUnit XML reports, match them to @req tests, and roll up 4-value traffic-light statuses accurately. */
                }
                requirement <'REQ-MOD-0004'> semanticBaselineDiff {
                    doc /* With --baseline, report requirement changes and V&V regressions/improvements without false positives from sequential ID shifts. */
                }
                requirement <'REQ-MOD-0005'> aiInferredReviewTracking {
                    doc /* Extract [INFERRED] markers from doc blocks into IR, surface check notes and low-noise dashboard review UI, and detect confirmation changes in semantic diffs. */
                }
                requirement <'REQ-MOD-0017'> codeAttributionAndUnmodeledDetection {
                    doc /* Build multi-language Tree-sitter symbol graphs (Python, TS/JS, Rust, C++) to detect unmodeled files, entrypoints, and unreachable functions (U0-U3) with audited inline ignores, baseline diff tracking, transitive impact mapping, stdlib Cobertura XML / LCOV dynamic line-coverage integration (U4_UNCOVERED_BEHAVIOR with coverage_enforcement), and dashboard visualization (Summary KPI, baseline attribution/coverage diff, Verification unmodeled/uncovered/ignored lists, Live-only /api/source preview vs. metadata-only offline HTML Snapshots). */
                }
            }

            requirement <'REQ-SYS-0006'> designKnowledgeReqs {
                doc /* Requirements for linking and viewing supplementary design artifacts such as ADRs and requirement attachments. */

                requirement <'REQ-MOD-0012'> adrDecisionIntegration {
                    doc /* Extract and display DesignDecision (ADR) records connecting .spurolabe/docs/decisions/ with model elements. */
                }
                requirement <'REQ-MOD-0006'> requirementAttachmentsPreview {
                    doc /* Safely link design notes, JSON samples, and images under .spurolabe/attachments/ via @attach directives in requirement doc blocks, providing inline preview (including Markdown rendering), missing-link warnings, and impact tracking in the live dashboard.
                    @attach REQ-MOD-0006/attachment-spec.md Attachment Feature Design Note
                    @attach REQ-MOD-0006/ir-attachment-sample.json IR Attachment Metadata JSON Sample
                    */
                }
            }

            requirement <'REQ-SYS-0007'> dashboardDeliveryAndUiReqs {
                doc /* Requirements for local API serving, offline HTML snapshots, and visualization/usability across all dashboard views. */

                requirement <'REQ-API-0001'> apiServingAndHtmlSnapshot {
                    doc /* FastAPI serves cached/refreshable IR APIs and standalone HTML snapshots work offline. */
                }
                requirement <'REQ-UI-0001'> dashboardUiAndUsability {
                    doc /* Support 6 views (Summary with KPIs/Next Actions/Diffs, Architecture/State Diagrams, Requirements, Verification, Files, and Impact), AI-inferred review UI, and theme/language toggles. */
                }
                requirement <'REQ-UI-0002'> changeImpactView {
                    doc /* Display impacted Components, Features, Requirements, TestCases, 1-hop neighbor ripples, and unmapped changed-file warnings from Git diffs or arbitrary targets. */
                }
                requirement <'REQ-UI-0003'> fileTraceabilityExplorer {
                    doc /* Provide an independent Files tab with a hierarchical workspace file tree covering source, test, and non-code asset files (including untagged files across configured roots, excluding .spurolabe model/ADR/attachment metadata) where selecting a single file or directory reverse-looks up attached tags, attribution status, and linked functions, requirements, tests, and ADRs in toggleable Hierarchy and Flat views. */
                }
            }
        }

        requirement <'REQ-QUAL-0001'> qualityAndSecurityReqs {
            doc /* Non-functional and quality requirements covering safety, robustness, and output bounds. */

            requirement <'REQ-SEC-0001'> loopbackOnlyBind {
                doc /* Reject non-loopback host bindings on the dashboard server to prevent unintended external exposure. */
            }
            requirement <'REQ-SEC-0002'> htmlEmbeddedJsonEscaping {
                doc /* Safely escape </script> and line-separator characters in inline JSON when generating HTML snapshots. */
            }
            requirement <'REQ-PERF-0001'> snippetLineLimit : MaxSnippetLinesReq {
                doc /* Code snippets extracted from implementation and tests must be truncated to at most 40 lines. */
            }
            requirement <'REQ-COMP-0001'> thirdPartyLicenseCompliance {
                doc /* Use only Apache-2.0-compatible runtime dependencies and bundle third-party notices and license texts in static assets, wheels, and standalone HTML snapshots. */
            }
        }
    }

    // 8. Traceability Links
    satisfy spurolabeSystemReqs.qualityAndSecurityReqs.snippetLineLimit by spurolabeApp.analysisEngine;

    allocate spurolabeApp.cli.initWorkspace to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.workspaceInit;
    allocate spurolabeApp.cli.runVvCheck to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.ciGateAndExport;
    allocate spurolabeApp.cli.exportArtifacts to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.ciGateAndExport;
    allocate spurolabeApp.cli.discoverProject to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.existingProjectDiscovery;
    allocate spurolabeApp.cli.syncWorkspace to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.workspaceManagedSync;
    allocate spurolabeApp.cli.runVvCheck to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.workspaceManagedSync;
    allocate spurolabeApp.analysisEngine.scanRepositoryLayout to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.existingProjectDiscovery;
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelExtractionAndOpenWorldLinter.normalizedModelExtraction;
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelExtractionAndOpenWorldLinter.m1NoIdOnDefinition;
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelExtractionAndOpenWorldLinter.m2MaxRequirementDepth;
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelExtractionAndOpenWorldLinter.m3MissingDocComment;
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelExtractionAndOpenWorldLinter.m4UnownedFeature;
    allocate spurolabeApp.analysisEngine.extractCodeTags to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.codeTagScanner;
    allocate spurolabeApp.analysisEngine.extractCodeTags to spurolabeSystemReqs.qualityAndSecurityReqs.snippetLineLimit;
    allocate spurolabeApp.analysisEngine.matchJunitTests to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.polyglotJunitMatchingAndRollup;
    allocate spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.polyglotJunitMatchingAndRollup;
    allocate spurolabeApp.analysisEngine.computeBaselineSemanticDiff to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.semanticBaselineDiff;
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.aiInferredReviewTracking;
    allocate spurolabeApp.analysisEngine.computeBaselineSemanticDiff to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.aiInferredReviewTracking;
    allocate spurolabeApp.cli.runVvCheck to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.aiInferredReviewTracking;
    allocate spurolabeApp.webUi.renderDashboardShellAndSummary to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.aiInferredReviewTracking;
    allocate spurolabeApp.server.serveDashboardApi to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.apiServingAndHtmlSnapshot;
    allocate spurolabeApp.server.generateOfflineHtml to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.apiServingAndHtmlSnapshot;
    allocate spurolabeApp.webUi.renderDashboardShellAndSummary to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.dashboardUiAndUsability;
    allocate spurolabeApp.webUi.formatIrAndEditorLinks to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.dashboardUiAndUsability;
    allocate spurolabeApp.webUi.renderArchitectureAndBehaviorDiagrams to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.dashboardUiAndUsability;
    allocate spurolabeApp.webUi.renderArchitectureAndBehaviorDiagrams to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.aiInferredReviewTracking;
    allocate spurolabeApp.webUi.renderRequirementsAndVerificationViews to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.dashboardUiAndUsability;
    allocate spurolabeApp.webUi.renderRequirementsAndVerificationViews to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.aiInferredReviewTracking;
    allocate spurolabeApp.server.serveDashboardApi to spurolabeSystemReqs.qualityAndSecurityReqs.loopbackOnlyBind;
    allocate spurolabeApp.server.generateOfflineHtml to spurolabeSystemReqs.qualityAndSecurityReqs.htmlEmbeddedJsonEscaping;
    allocate spurolabeApp.server.serveDashboardApi to spurolabeSystemReqs.qualityAndSecurityReqs.thirdPartyLicenseCompliance;
    allocate spurolabeApp.server.generateOfflineHtml to spurolabeSystemReqs.qualityAndSecurityReqs.thirdPartyLicenseCompliance;
    allocate spurolabeApp.cli.runVvCheck to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.regressionCiGate;
    allocate spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.regressionCiGate;
    allocate spurolabeApp.analysisEngine.computeBaselineSemanticDiff to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.regressionCiGate;
    allocate spurolabeApp.analysisEngine.collectGitChangedFiles to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.changeImpactView;
    allocate spurolabeApp.analysisEngine.extractAdrDecisions to spurolabeSystemReqs.functionalReqs.designKnowledgeReqs.adrDecisionIntegration;
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.activityFlowRepresentation;
    allocate spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.activityFlowRepresentation;
    allocate spurolabeApp.webUi.renderArchitectureAndBehaviorDiagrams to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.activityFlowRepresentation;
    allocate spurolabeApp.webUi.renderChangeImpactView to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.activityFlowRepresentation;
    allocate spurolabeApp.webUi.renderChangeImpactView to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.changeImpactView;
    allocate spurolabeApp.analysisEngine.resolveReqAttachments to spurolabeSystemReqs.functionalReqs.designKnowledgeReqs.requirementAttachmentsPreview;
    allocate spurolabeApp.server.serveDashboardApi to spurolabeSystemReqs.functionalReqs.designKnowledgeReqs.requirementAttachmentsPreview;
    allocate spurolabeApp.webUi.renderDashboardShellAndSummary to spurolabeSystemReqs.functionalReqs.designKnowledgeReqs.requirementAttachmentsPreview;
    allocate spurolabeApp.webUi.renderRequirementsAndVerificationViews to spurolabeSystemReqs.functionalReqs.designKnowledgeReqs.requirementAttachmentsPreview;
    allocate spurolabeApp.webUi.renderChangeImpactView to spurolabeSystemReqs.functionalReqs.designKnowledgeReqs.requirementAttachmentsPreview;
    allocate spurolabeApp.cli.runImpactCli to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.impactAndWhatIfCli;
    allocate spurolabeApp.analysisEngine.analyzeChangeImpactWhatIf to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.impactAndWhatIfCli;
    allocate spurolabeApp.cli.initWorkspace to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.multilingualInitAndLocaleSyncCli;
    allocate spurolabeApp.cli.syncModelLocalesCli to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.multilingualInitAndLocaleSyncCli;
    allocate spurolabeApp.analysisEngine.scanModelLocales to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;
    allocate spurolabeApp.cli.runVvCheck to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;
    allocate spurolabeApp.webUi.renderDashboardShellAndSummary to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;
    allocate spurolabeApp.webUi.formatIrAndEditorLinks to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;
    allocate spurolabeApp.webUi.renderArchitectureAndBehaviorDiagrams to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;
    allocate spurolabeApp.webUi.renderRequirementsAndVerificationViews to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;
    allocate spurolabeApp.webUi.renderChangeImpactView to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;
    allocate spurolabeApp.analysisEngine.analyzeCodeAttribution to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.codeAttributionAndUnmodeledDetection;
    allocate spurolabeApp.analysisEngine.analyzeCodeAttribution to spurolabeSystemReqs.qualityAndSecurityReqs.thirdPartyLicenseCompliance;
    allocate spurolabeApp.cli.runVvCheck to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.codeAttributionAndUnmodeledDetection;
    allocate spurolabeApp.analysisEngine.analyzeChangeImpactWhatIf to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.codeAttributionAndUnmodeledDetection;
    allocate spurolabeApp.webUi.renderDashboardShellAndSummary to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.codeAttributionAndUnmodeledDetection;
    allocate spurolabeApp.webUi.renderRequirementsAndVerificationViews to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.codeAttributionAndUnmodeledDetection;
    allocate spurolabeApp.webUi.renderChangeImpactView to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.codeAttributionAndUnmodeledDetection;
    allocate spurolabeApp.webUi.renderFileTraceabilityView to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.fileTraceabilityExplorer;
    allocate spurolabeApp.analysisEngine.extractCodeTags to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.fileTraceabilityExplorer;
    allocate spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.fileTraceabilityExplorer;
    allocate spurolabeApp.webUi.renderFileTraceabilityView to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;

    // UseCase -> Requirement traceability links (REQ-MOD-0014)
    allocate bootstrapWorkspace to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.workspaceInit;
    allocate bootstrapWorkspace to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.existingProjectDiscovery;
    allocate syncManagedAssets to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.workspaceManagedSync;
    allocate runQualityGate to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.ciGateAndExport;
    allocate runQualityGate to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.regressionCiGate;
    allocate analyzeChangeImpact to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.impactAndWhatIfCli;
    allocate analyzeChangeImpact to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.changeImpactView;
    allocate exportOfflineSnapshot to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.ciGateAndExport;
    allocate exportOfflineSnapshot to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.apiServingAndHtmlSnapshot;
    allocate syncModelTranslations to spurolabeSystemReqs.functionalReqs.cliWorkspaceReqs.multilingualInitAndLocaleSyncCli;
    allocate syncModelTranslations to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.sidecarModelLocalization;
    allocate exploreDashboardAndFiles to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.dashboardUiAndUsability;
    allocate exploreDashboardAndFiles to spurolabeSystemReqs.functionalReqs.dashboardDeliveryAndUiReqs.fileTraceabilityExplorer;
    allocate exploreDashboardAndFiles to spurolabeSystemReqs.functionalReqs.designKnowledgeReqs.adrDecisionIntegration;
    allocate exploreDashboardAndFiles to spurolabeSystemReqs.functionalReqs.designKnowledgeReqs.requirementAttachmentsPreview;
    allocate auditCodeAttribution to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.codeAttributionAndUnmodeledDetection;
    allocate reviewInferredDrafts to spurolabeSystemReqs.functionalReqs.traceabilityAndDiffReqs.aiInferredReviewTracking;

    // Function -> REQ-MOD-0014 (UseCases & Actors)
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.analysisEngine.computeBaselineSemanticDiff to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.analysisEngine.analyzeChangeImpactWhatIf to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.analysisEngine.scanModelLocales to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.analysisEngine.extractAdrDecisions to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.webUi.renderDashboardShellAndSummary to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.webUi.formatIrAndEditorLinks to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.webUi.renderArchitectureAndBehaviorDiagrams to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;
    allocate spurolabeApp.webUi.renderChangeImpactView to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.useCaseAndFunctionHierarchy;

    // Function -> REQ-MOD-0015 (constraint def & verification def)
    allocate spurolabeApp.analysisEngine.extractModelAndLint to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelVerificationCases;
    allocate spurolabeApp.analysisEngine.buildAndValidateIr to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelVerificationCases;
    allocate spurolabeApp.webUi.renderDashboardShellAndSummary to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelVerificationCases;
    allocate spurolabeApp.webUi.renderRequirementsAndVerificationViews to spurolabeSystemReqs.functionalReqs.modelAnalysisReqs.modelVerificationCases;
}
