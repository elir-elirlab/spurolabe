/**
 * Complete Common IR v0.2.0 TypeScript interfaces matching src/spurolabe/schema/ir.schema.json.
 */

export type IRStatus = 'pass' | 'warn' | 'fail' | 'unlinked'
export type IRNodeStatus = IRStatus | 'none'
export type IRModelCheckStatus = 'holds' | 'fails' | 'unresolved' | 'not_applicable'
export type IRDecisionStatus = 'proposed' | 'accepted' | 'deprecated' | 'superseded'
export type IRReviewStatus = 'confirmed' | 'inferred'

export type IRWarningReason =
  | 'W1_NO_IMPL_LINK'
  | 'W2_NO_MODEL_ALLOCATION'
  | 'W3_PARTIAL_SKIP'
  | 'W4_NON_LEAF_CODE_TAG'
  | 'W5_CHILD_WARN_ROLLUP'

export interface IRLocation {
  file: string
  line: number
  column: number | null
  end_line: number | null
  end_column: number | null
}

export interface IRToolchain {
  opensysml_version: string
  model_files: string[]
  adapter_version: string
}

export interface IRProvenance {
  git_commit: string | null
  git_dirty: boolean | null
  git_base_ref: string | null
  git_changed_files: string[]
  test_report_path: string | null
  test_report_timestamp: string | null
}

export interface IRDiagnostic {
  severity: 'error' | 'warning' | 'info'
  source:
    | 'opensysml'
    | 'ir_validator'
    | 'code_scanner'
    | 'test_matcher'
    | 'decision_scanner'
    | 'attachment_scanner'
    | 'locale_scanner'
    | 'code_attribution'
  code: string
  message: string
  location: IRLocation | null
}

export interface IRSatisfactionEntry {
  qname: string
  func_id: string | null
  status: 'holds' | 'fails' | 'unresolved'
  inherited_from_req_id: string | null
  location: IRLocation | null
}

export interface IRModelVerification {
  case_qname: string
  verdict: 'pass' | 'fail' | 'error' | 'inconclusive'
  engine: string
  strength: string
  location: IRLocation | null
}

export interface IRImplLink {
  func_id: string
  file: string
  line: number
  symbol: string | null
  snippet: string
  snippet_truncated: boolean
}

export interface IRTestExecutionResult {
  name: string
  status: 'pass' | 'fail' | 'error' | 'skip'
  duration_ms: number | null
  message: string | null
}

export interface IRTestCase {
  test_id: string
  req_ids: string[]
  file: string
  line: number
  symbol: string
  snippet: string
  snippet_truncated: boolean
  execution_status: 'executed' | 'not_executed'
  results: IRTestExecutionResult[]
}

export type IRAttachmentKind = 'markdown' | 'json' | 'text' | 'image' | 'other'

export interface IRRequirementAttachment {
  path: string
  name: string
  label: string
  kind: IRAttachmentKind
  media_type: string
  size_bytes: number | null
  exists: boolean
}

export interface IRRequirement {
  req_id: string
  parent_req_id: string | null
  children_req_ids: string[]
  is_leaf: boolean
  qname: string
  def_qname: string | null
  title: string
  description: string | null
  review_status: IRReviewStatus
  inferred_source: string | null
  constraints: string[]
  location: IRLocation
  satisfied_by: IRSatisfactionEntry[]
  allocated_functions: string[]
  model_verifications: IRModelVerification[]
  model_check_status: IRModelCheckStatus
  impl_links: IRImplLink[]
  test_case_ids: string[]
  warning_reasons: IRWarningReason[]
  attachments?: IRRequirementAttachment[]
  overall_status: IRStatus
}

export interface IRFunctionElement {
  func_id: string
  qname: string
  title: string
  description: string | null
  review_status: IRReviewStatus
  inferred_source: string | null
  kind: 'part' | 'perform action' | 'action' | 'state'
  owner_component_id: string | null
  allocated_req_ids: string[]
  impl_links: IRImplLink[]
  overall_status: IRNodeStatus
  location: IRLocation
}

export interface IRPortNode {
  id: string
  qname: string
  name: string
  direction: 'in' | 'out' | 'inout' | null
  type_qname: string | null
  location: IRLocation | null
}

export interface IRPartNode {
  id: string
  qname: string
  name: string
  description: string | null
  review_status: IRReviewStatus
  inferred_source: string | null
  kind: 'part' | 'part def'
  def_qname: string | null
  func_id: string | null
  owned_func_ids: string[]
  parent_id: string | null
  children_ids: string[]
  ports: IRPortNode[]
  allocated_req_ids: string[]
  status: IRNodeStatus
  location: IRLocation
}

export interface IRConnectionEdge {
  id: string
  from_node_id: string
  from_port_id: string | null
  to_node_id: string
  to_port_id: string | null
  label: string | null
  location: IRLocation | null
}

export interface IRArchitectureGraph {
  nodes: IRPartNode[]
  connections: IRConnectionEdge[]
  mermaid: string | null
}

export interface IRStateNode {
  id: string
  qname: string
  name: string
  func_id: string | null
  is_initial: boolean
  parent_id: string | null
  allocated_req_ids: string[]
  status: IRNodeStatus
  location: IRLocation
}

export interface IRTransitionEdge {
  id: string
  name: string | null
  from_state_id: string
  to_state_id: string
  trigger: string | null
  location: IRLocation | null
}

export interface IRBehaviorMachine {
  id: string
  qname: string
  kind: 'state def' | 'state' | 'exhibit state'
  func_id: string | null
  owner_component_id: string | null
  states: IRStateNode[]
  transitions: IRTransitionEdge[]
  mermaid: string | null
}

export type IRActivityNodeKind = 'start' | 'end' | 'action' | 'decision' | 'merge' | 'fork' | 'join'

export interface IRActivityNode {
  id: string
  qname: string
  name: string
  node_kind: IRActivityNodeKind
  func_id: string | null
  owner_component_id: string | null
  allocated_req_ids: string[]
  status: IRNodeStatus
  location: IRLocation | null
}

export interface IRActivityEdge {
  id: string
  from_node_id: string
  to_node_id: string
  edge_kind: 'control' | 'flow'
  guard: string | null
  item_label: string | null
  location: IRLocation | null
}

export interface IRActivityFlow {
  id: string
  qname: string
  name: string
  description: string | null
  review_status: IRReviewStatus
  inferred_source: string | null
  owner_component_id: string | null
  nodes: IRActivityNode[]
  edges: IRActivityEdge[]
  mermaid: string | null
  location: IRLocation | null
}

export interface IRActor {
  id: string
  qname: string
  name: string
  description: string | null
  use_case_ids: string[]
  location: IRLocation | null
}

export interface IRUseCase {
  uc_id: string
  qname: string
  title: string
  description: string | null
  objective: string | null
  review_status: IRReviewStatus
  inferred_source: string | null
  subject_id: string | null
  subject_name: string | null
  actor_ids: string[]
  included_uc_ids: string[]
  activity_ids: string[]
  allocated_req_ids: string[]
  decision_ids: string[]
  overall_status: IRNodeStatus
  location: IRLocation
}

export interface IRDesignDecision {
  adr_id: string
  title: string
  status: IRDecisionStatus
  date: string | null
  superseded_by: string | null
  linked_req_ids: string[]
  linked_func_ids: string[]
  linked_uc_ids: string[]
  context: string | null
  decision: string | null
  consequences: string | null
  file: string
  line: number
}

export interface IROrphanCodeLink {
  tag_kind: 'req' | 'func'
  tag_id: string
  role: 'impl' | 'test'
  file: string
  line: number
  symbol: string | null
}

export interface IRCounts {
  all_requirements_total: number
  leaf_requirements_total: number
  pass: number
  warn: number
  fail: number
  unlinked: number
  functions_total: number
  use_cases_total: number
  test_cases_total: number
  orphan_code_links: number
  structural_errors: number
}

export interface IRCIGate {
  passed: boolean
  exit_code: number
  allow_unlinked: boolean
  blocking_reasons: string[]
}

export interface IRSummary {
  model_valid: boolean
  overall_status: IRStatus
  counts: IRCounts
  ci_gate: IRCIGate
}

export interface IRSummaryDelta {
  leaf_requirements_total: number
  pass: number
  warn: number
  fail: number
  unlinked: number
}

export interface IRModifiedRequirementDiff {
  req_id: string
  changed_fields: string[]
  before: Record<string, unknown>
  after: Record<string, unknown>
}

export interface IRModifiedUseCaseDiff {
  uc_id: string
  changed_fields: string[]
  before: Record<string, unknown>
  after: Record<string, unknown>
}

export interface IRVVTransition {
  req_id: string
  from_status: IRStatus
  to_status: IRStatus
}

export interface IRDiffSection {
  baseline_generated_at: string
  summary_delta: IRSummaryDelta
  requirements: {
    added: string[]
    removed: string[]
    modified: IRModifiedRequirementDiff[]
  }
  vv_transitions: {
    regressions: IRVVTransition[]
    improvements: IRVVTransition[]
  }
  functions: {
    added: string[]
    removed: string[]
  }
  use_cases: {
    added: string[]
    removed: string[]
    modified: IRModifiedUseCaseDiff[]
  }
  test_cases: {
    added: string[]
    removed: string[]
  }
  architecture: {
    added_nodes: string[]
    removed_nodes: string[]
    added_connections: string[]
    removed_connections: string[]
  }
  behaviors: {
    added_states: string[]
    removed_states: string[]
    added_transitions: string[]
    removed_transitions: string[]
  }
  code_attribution?: IRCodeAttributionDiff | null
}

export interface IRLocaleStats {
  total: number
  translated: number
  missing: number
  stale: number
  orphan: number
}

export interface IRLocalizedTitleEntry {
  title: string
  description: string | null
  stale: boolean
}

export interface IRLocalizedNameEntry {
  name: string
  description: string | null
  stale: boolean
}

export interface IRLocalizedActivityEntry {
  name: string
  description: string | null
  stale: boolean
  labels: Record<string, string>
}

export interface IRLocalizedStateEntry {
  name: string
  stale: boolean
}

export interface IRLocalizedBehaviorEntry {
  name: string
  stale: boolean
  states: Record<string, IRLocalizedStateEntry>
  transitions: Record<string, string>
}

export interface IRLocalizedDecisionEntry {
  title: string
  context: string | null
  decision: string | null
  consequences: string | null
  stale: boolean
}

export interface IRLocalizedUseCaseEntry {
  title: string
  description: string | null
  objective: string | null
  stale: boolean
}

export interface IRLocaleCatalog {
  file: string
  stats: IRLocaleStats
  requirements: Record<string, IRLocalizedTitleEntry>
  functions: Record<string, IRLocalizedTitleEntry>
  components: Record<string, IRLocalizedNameEntry>
  activities: Record<string, IRLocalizedActivityEntry>
  behaviors: Record<string, IRLocalizedBehaviorEntry>
  decisions?: Record<string, IRLocalizedDecisionEntry>
  actors?: Record<string, IRLocalizedNameEntry>
  use_cases?: Record<string, IRLocalizedUseCaseEntry>
}

export interface IRLocalizationSection {
  base_language: string
  locales: Record<string, IRLocaleCatalog>
}

export type IRCodeAttributionMode = 'off' | 'file' | 'reachability'
export type IRCodeAttributionScope = 'all' | 'changed'
export type IRCodeAttributionEnforcement = 'warn' | 'fail' | 'fail_on_new'

export interface IRCodeAttributionPolicy {
  mode: IRCodeAttributionMode
  scope: IRCodeAttributionScope
  enforcement: IRCodeAttributionEnforcement
  coverage_enforcement?: IRCodeAttributionEnforcement
}

export interface IRCodeAttributionMetrics {
  total_files: number
  modeled_files: number
  unmodeled_files: number
  ignored_files: number
  total_executable_symbols: number
  direct_symbols: number
  lexical_symbols: number
  transitive_symbols: number
  ignored_symbols: number
  unmodeled_symbols: number
  unmodeled_entrypoints: number
  attribution_ratio: number
}

export interface IRDynamicCoverageDetail {
  status: 'covered' | 'uncovered' | 'not_collected'
  hit_lines: number | null
  total_lines: number | null
  reaching_func_ids: string[]
  linked_req_ids: string[]
}

export interface IRDynamicCoverageSummary {
  lines_total: number
  lines_covered: number
  line_rate: number
  uncovered_attributed_symbols: number
}

export interface IRDynamicCoverageSection {
  enabled: boolean
  report_paths: string[]
  summary: IRDynamicCoverageSummary | null
}

export interface IRCodeAttributionFinding {
  finding_id: string
  code:
    | 'U1_UNMODELED_FILE'
    | 'U2_UNMODELED_ENTRYPOINT'
    | 'U3_UNMODELED_FUNCTION'
    | 'U4_UNCOVERED_BEHAVIOR'
  kind: 'file' | 'entrypoint' | 'function' | 'uncovered_behavior'
  file: string
  line: number
  end_line: number | null
  symbol: string | null
  visibility: 'public' | 'private'
  language: string
  is_changed_in_git: boolean
  dynamic_coverage: IRDynamicCoverageDetail | null
}

export interface IRCodeAttributionIgnored {
  file: string
  line: number
  symbol: string | null
  scope: 'symbol' | 'file'
  reason: string
}

export interface IRCodeAttributionSection {
  policy: IRCodeAttributionPolicy
  metrics: IRCodeAttributionMetrics
  findings: IRCodeAttributionFinding[]
  ignored: IRCodeAttributionIgnored[]
  file_func_map: Record<string, string[]>
  dynamic_coverage: IRDynamicCoverageSection
}

export interface IRCodeAttributionDiff {
  added_unmodeled: string[]
  resolved_unmodeled: string[]
  added_uncovered?: string[]
  resolved_uncovered?: string[]
  added_ignored: string[]
  removed_ignored: string[]
  attribution_ratio_delta: number | null
  line_rate_delta?: number | null
}

export type IRWorkspaceFileRole = 'model' | 'impl' | 'test' | 'decision' | 'attachment' | 'asset'
export type IRWorkspaceFileIgnoreReason = 'config' | 'inline' | 'no_executable_symbols'

export interface IRWorkspaceFileEntry {
  path: string
  role: IRWorkspaceFileRole
  ignore_reason: IRWorkspaceFileIgnoreReason | null
}

export interface CommonIR {
  schema_version: '0.2.0'
  generated_at: string
  workspace_root: string
  toolchain: IRToolchain
  provenance: IRProvenance
  summary: IRSummary
  diagnostics: IRDiagnostic[]
  requirements: IRRequirement[]
  functions: IRFunctionElement[]
  actors: IRActor[]
  use_cases: IRUseCase[]
  test_cases: IRTestCase[]
  architecture: IRArchitectureGraph
  behaviors: IRBehaviorMachine[]
  activities: IRActivityFlow[]
  decisions: IRDesignDecision[]
  orphan_code_links: IROrphanCodeLink[]
  diff: IRDiffSection | null
  localization?: IRLocalizationSection | null
  code_attribution?: IRCodeAttributionSection | null
  workspace_files?: IRWorkspaceFileEntry[]
}

declare global {
  interface Window {
    // Injected inline by `spurolabe export --format html` in offline Snapshot mode.
    __SPUROLABE_IR__?: CommonIR
  }
}
