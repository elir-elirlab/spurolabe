import type {
  CommonIR,
  IRCodeAttributionEnforcement,
  IRCodeAttributionMode,
  IRCodeAttributionScope,
  IRDiagnostic,
  IRDiffSection,
  IRFunctionElement,
  IRPartNode,
  IRRequirement,
  IRStatus,
  IRWarningReason,
} from '../types/ir'
import type { DashboardTab, Selection } from '../types/selection'
import { buildFallbackArchitecture, summarizeTestCase } from './irFormat'

const UNMODELED_DIAG_CODES = new Set([
  'U1_UNMODELED_FILE',
  'U2_UNMODELED_ENTRYPOINT',
  'U3_UNMODELED_FUNCTION',
  'U4_UNCOVERED_BEHAVIOR',
])

/**
 * Returns true for U1–U4 diagnostics shown in the dedicated Code Attribution panel.
 * U0_IGNORE_MISSING_REASON and coverage report warnings stay in generic Diagnostics.
 */
export function isUnmodeledDiagnostic(diag: IRDiagnostic): boolean {
  return diag.source === 'code_attribution' && UNMODELED_DIAG_CODES.has(diag.code)
}

/**
 * Aggregated health metrics computed deterministically from CommonIR for the Summary tab.
 */
export interface DevelopmentHealthMetrics {
  leafTotal: number
  pass: number
  warn: number
  fail: number
  unlinked: number
  verifiedPct: number
  implementedCount: number
  implementedPct: number
  testedCount: number
  testedPct: number
  modelAllocatedCount: number
  modelAllocatedPct: number
  testCasesTotal: number
  executedTestCases: number
  notExecutedTestCases: number
  testExecPct: number
  executionsPass: number
  executionsFail: number
  executionsError: number
  executionsSkip: number
  executionsTotal: number
  modelValid: boolean
  overallStatus: IRStatus
  ciGatePassed: boolean
  blockingReasons: string[]
  errorDiagnosticsCount: number
  warningDiagnosticsCount: number
  orphanLinksCount: number
  totalAlerts: number
  gitCommit: string | null
  gitDirty: boolean | null
  testReportTimestamp: string | null
  hasTestReport: boolean
  diff: IRDiffSection | null
  inferredRequirements: number
  inferredFunctions: number
  inferredComponents: number
  inferredUseCases: number
  inferredTotal: number
  useCasesTotal: number
  useCasesPass: number
  actorsTotal: number
  hasCodeAttribution: boolean
  attributionPct: number | null
  attributedSymbolsCount: number
  totalExecutableSymbols: number
  unmodeledFindingsCount: number
  unmodeledEntrypointsCount: number
  unmodeledFilesCount: number
  unmodeledFunctionsCount: number
  ignoredSymbolsCount: number
  ignoredOverridesCount: number
  attributionEnforcement: IRCodeAttributionEnforcement | null
  attributionMode: IRCodeAttributionMode | null
  attributionScope: IRCodeAttributionScope | null
  dynamicCoverageEnabled: boolean
  lineRatePct: number | null
  linesCovered: number
  linesTotal: number
  uncoveredBehaviorCount: number
  coverageEnforcement: IRCodeAttributionEnforcement | null
}

export type ActionPriority = 'P0' | 'P1' | 'P2'

export type ActionKind =
  | 'model_error'
  | 'req_fail'
  | 'req_unlinked'
  | 'req_warn'
  | 'orphan_links'
  | 'model_warning'
  | 'unmodeled_code'
  | 'uncovered_behavior'
  | 'inferred_review'

/**
 * Priority-ordered next action derived strictly from observed IR issues.
 */
export interface NextActionItem {
  id: string
  priority: ActionPriority
  kind: ActionKind
  targetTab: DashboardTab
  selection?: Selection
  focusHealth?: boolean
  focusAttribution?: boolean
  focusInferred?: boolean
  refId?: string
  title: string
  count?: number
  warningReason?: IRWarningReason | null
  modelCheckFailed?: boolean
  inferredBreakdown?: {
    reqs: number
    funcs: number
    components: number
    useCases?: number
  }
  attributionBreakdown?: {
    entrypoints: number
    files: number
    functions: number
  }
}

/**
 * Per-component summary card showing owned features and leaf-requirement verification progress.
 */
export interface ComponentHealthCard {
  part: IRPartNode
  featureCount: number
  portCount: number
  leafReqTotal: number
  leafReqPass: number
  leafReqWarn: number
  leafReqFail: number
  leafReqUnlinked: number
  verifiedPct: number | null
  inferredCount: number
}

function toPercent(numerator: number, denominator: number): number {
  if (denominator <= 0) {
    return 0
  }
  return Math.round((numerator / denominator) * 100)
}

interface InferredBreakdown {
  reqs: number
  funcs: number
  components: number
  useCases: number
  total: number
  firstInferredComponentId: string | null
  firstInferredFuncId: string | null
  firstInferredUseCaseId: string | null
}

function computeInferredBreakdown(ir: CommonIR): InferredBreakdown {
  // Exclude root PartUsage FUNC IDs from functions count so root components are not counted twice.
  const partFuncIds = new Set<string>()
  let firstInferredComponentId: string | null = null
  let components = 0
  for (const node of ir.architecture.nodes) {
    if (node.func_id) {
      partFuncIds.add(node.func_id)
    }
    if (node.review_status === 'inferred') {
      components += 1
      if (firstInferredComponentId === null) {
        firstInferredComponentId = node.id
      }
    }
  }

  let reqs = 0
  for (const req of ir.requirements) {
    if (req.review_status === 'inferred') {
      reqs += 1
    }
  }

  let funcs = 0
  let firstInferredFuncId: string | null = null
  for (const fn of ir.functions) {
    if (fn.review_status === 'inferred' && !partFuncIds.has(fn.func_id)) {
      funcs += 1
      if (firstInferredFuncId === null) {
        firstInferredFuncId = fn.func_id
      }
    }
  }

  let useCases = 0
  let firstInferredUseCaseId: string | null = null
  for (const uc of ir.use_cases) {
    if (uc.review_status === 'inferred') {
      useCases += 1
      if (firstInferredUseCaseId === null) {
        firstInferredUseCaseId = uc.uc_id
      }
    }
  }

  return {
    reqs,
    funcs,
    components,
    useCases,
    total: reqs + funcs + components + useCases,
    firstInferredComponentId,
    firstInferredFuncId,
    firstInferredUseCaseId,
  }
}

/**
 * Converts a [0, 1] ratio to a percentage floored to 1 decimal place using integer
 * basis points to avoid IEEE 754 drift, and caps below 100% when unmodeled items remain.
 */
export function formatFlooredPercent(ratio: number, unmodeledCount = 0): number {
  const basisPoints = Math.round(ratio * 10000)
  let tenths = Math.floor(basisPoints / 10)
  if (unmodeledCount > 0 && tenths >= 1000) {
    tenths = 999
  }
  return tenths / 10
}

/**
 * Computes requirement coverage, test execution health, and provenance metrics from CommonIR.
 */
// @func FUNC-UI-0001
export function computeDevelopmentHealth(ir: CommonIR): DevelopmentHealthMetrics {
  const { counts, model_valid, overall_status, ci_gate } = ir.summary
  const leafReqs = ir.requirements.filter((req) => req.is_leaf)
  const leafReqsCount = leafReqs.length

  const implementedCount = leafReqs.filter((req) => req.impl_links.length > 0).length
  const testedCount = leafReqs.filter((req) => req.test_case_ids.length > 0).length
  const modelAllocatedCount = leafReqs.filter(
    (req) => req.allocated_functions.length > 0 || req.satisfied_by.length > 0,
  ).length

  let executedTestCases = 0
  let notExecutedTestCases = 0
  let executionsPass = 0
  let executionsFail = 0
  let executionsError = 0
  let executionsSkip = 0

  for (const tc of ir.test_cases) {
    if (tc.execution_status === 'executed') {
      executedTestCases += 1
    } else {
      notExecutedTestCases += 1
    }
    const summary = summarizeTestCase(tc)
    executionsPass += summary.pass
    executionsFail += summary.fail
    executionsError += summary.error
    executionsSkip += summary.skip
  }

  const testCasesTotal = ir.test_cases.length
  const executionsTotal = executionsPass + executionsFail + executionsError + executionsSkip

  let errorDiagnosticsCount = 0
  let warningDiagnosticsCount = 0
  for (const diag of ir.diagnostics) {
    if (isUnmodeledDiagnostic(diag)) {
      continue
    }
    if (diag.severity === 'error') {
      errorDiagnosticsCount += 1
    } else if (diag.severity === 'warning') {
      warningDiagnosticsCount += 1
    }
  }

  const orphanLinksCount = ir.orphan_code_links.length
  const inferred = computeInferredBreakdown(ir)
  const attr = ir.code_attribution ?? null
  const hasCodeAttribution = attr !== null
  const attributionPct = attr
    ? formatFlooredPercent(attr.metrics.attribution_ratio, attr.metrics.unmodeled_symbols)
    : null
  const attributedSymbolsCount = attr
    ? attr.metrics.direct_symbols + attr.metrics.lexical_symbols + attr.metrics.transitive_symbols
    : 0
  const totalExecutableSymbols = attr ? attr.metrics.total_executable_symbols : 0
  const unmodeledFindings = attr
    ? attr.findings.filter((f) => f.code !== 'U4_UNCOVERED_BEHAVIOR')
    : []
  const unmodeledFindingsCount = unmodeledFindings.length
  const unmodeledEntrypointsCount = unmodeledFindings.filter(
    (f) => f.code === 'U2_UNMODELED_ENTRYPOINT',
  ).length
  const unmodeledFilesCount = unmodeledFindings.filter((f) => f.code === 'U1_UNMODELED_FILE').length
  const unmodeledFunctionsCount = unmodeledFindings.filter(
    (f) => f.code === 'U3_UNMODELED_FUNCTION',
  ).length
  const uncoveredBehaviorCount = attr
    ? attr.findings.filter((f) => f.code === 'U4_UNCOVERED_BEHAVIOR').length
    : 0
  const dynCov = attr?.dynamic_coverage ?? null
  const dynamicCoverageEnabled = Boolean(dynCov?.enabled)
  const covSummary = dynCov?.summary ?? null
  const lineRatePct = covSummary
    ? formatFlooredPercent(
        covSummary.line_rate,
        Math.max(0, covSummary.lines_total - covSummary.lines_covered),
      )
    : null
  const linesCovered = covSummary ? covSummary.lines_covered : 0
  const linesTotal = covSummary ? covSummary.lines_total : 0
  const ignoredSymbolsCount = attr ? attr.metrics.ignored_symbols : 0
  const ignoredOverridesCount = attr ? attr.ignored.length : 0

  return {
    leafTotal: counts.leaf_requirements_total,
    pass: counts.pass,
    warn: counts.warn,
    fail: counts.fail,
    unlinked: counts.unlinked,
    verifiedPct: toPercent(counts.pass, counts.leaf_requirements_total),
    implementedCount,
    implementedPct: toPercent(implementedCount, leafReqsCount),
    testedCount,
    testedPct: toPercent(testedCount, leafReqsCount),
    modelAllocatedCount,
    modelAllocatedPct: toPercent(modelAllocatedCount, leafReqsCount),
    testCasesTotal,
    executedTestCases,
    notExecutedTestCases,
    testExecPct: toPercent(executedTestCases, testCasesTotal),
    executionsPass,
    executionsFail,
    executionsError,
    executionsSkip,
    executionsTotal,
    modelValid: model_valid,
    overallStatus: overall_status,
    ciGatePassed: ci_gate.passed,
    blockingReasons: ci_gate.blocking_reasons,
    errorDiagnosticsCount,
    warningDiagnosticsCount,
    orphanLinksCount,
    totalAlerts: errorDiagnosticsCount + warningDiagnosticsCount + orphanLinksCount,
    gitCommit: ir.provenance.git_commit,
    gitDirty: ir.provenance.git_dirty,
    testReportTimestamp: ir.provenance.test_report_timestamp,
    hasTestReport: Boolean(ir.provenance.test_report_path || ir.provenance.test_report_timestamp),
    diff: ir.diff,
    inferredRequirements: inferred.reqs,
    inferredFunctions: inferred.funcs,
    inferredComponents: inferred.components,
    inferredUseCases: inferred.useCases,
    inferredTotal: inferred.total,
    useCasesTotal: ir.use_cases.length,
    useCasesPass: ir.use_cases.filter((uc) => uc.overall_status === 'pass').length,
    actorsTotal: ir.actors.length,
    hasCodeAttribution,
    attributionPct,
    attributedSymbolsCount,
    totalExecutableSymbols,
    unmodeledFindingsCount,
    unmodeledEntrypointsCount,
    unmodeledFilesCount,
    unmodeledFunctionsCount,
    ignoredSymbolsCount,
    ignoredOverridesCount,
    attributionEnforcement: attr ? attr.policy.enforcement : null,
    attributionMode: attr ? attr.policy.mode : null,
    attributionScope: attr ? attr.policy.scope : null,
    dynamicCoverageEnabled,
    lineRatePct,
    linesCovered,
    linesTotal,
    uncoveredBehaviorCount,
    coverageEnforcement: attr ? (attr.policy.coverage_enforcement ?? 'warn') : null,
  }
}

/**
 * Extracts deterministic P0/P1/P2 next actions ordered from critical blockers down to warnings.
 */
export function buildNextActions(ir: CommonIR): NextActionItem[] {
  const actions: NextActionItem[] = []
  const leafReqs = ir.requirements.filter((req) => req.is_leaf)

  // P0: Structural or parse errors in diagnostics block everything else.
  ir.diagnostics.forEach((diag, index) => {
    if (isUnmodeledDiagnostic(diag)) {
      return
    }
    if (diag.severity === 'error') {
      actions.push({
        id: `model_error:${diag.code}:${index}`,
        priority: 'P0',
        kind: 'model_error',
        targetTab: 'verification',
        focusHealth: true,
        refId: diag.code,
        title: diag.message,
      })
    }
  })

  // P0: Failing leaf requirements (failed tests, unresolved/violated constraints, or failing verification cases).
  for (const req of leafReqs) {
    if (req.overall_status === 'fail') {
      const hasModelVerifFailure = req.model_verifications.some(
        (mv) => mv.verdict === 'fail' || mv.verdict === 'error',
      )
      actions.push({
        id: `req_fail:${req.req_id}`,
        priority: 'P0',
        kind: 'req_fail',
        targetTab: 'requirements',
        selection: { kind: 'requirement', reqId: req.req_id },
        refId: req.req_id,
        title: req.title,
        modelCheckFailed:
          req.model_check_status === 'fails' ||
          req.model_check_status === 'unresolved' ||
          hasModelVerifFailure,
      })
    }
  }

  // P1: Unlinked leaf requirements lacking verification coverage.
  for (const req of leafReqs) {
    if (req.overall_status === 'unlinked') {
      actions.push({
        id: `req_unlinked:${req.req_id}`,
        priority: 'P1',
        kind: 'req_unlinked',
        targetTab: 'requirements',
        selection: { kind: 'requirement', reqId: req.req_id },
        refId: req.req_id,
        title: req.title,
      })
    }
  }

  // P1: Warning leaf requirements (missing @func link, missing allocation, partial skips).
  for (const req of leafReqs) {
    if (req.overall_status === 'warn') {
      actions.push({
        id: `req_warn:${req.req_id}`,
        priority: 'P1',
        kind: 'req_warn',
        targetTab: 'requirements',
        selection: { kind: 'requirement', reqId: req.req_id },
        refId: req.req_id,
        title: req.title,
        warningReason: req.warning_reasons[0] ?? null,
      })
    }
  }

  // P2: Orphan @func / @req tags and non-fatal warning diagnostics.
  if (ir.orphan_code_links.length > 0) {
    actions.push({
      id: 'orphan_links',
      priority: 'P2',
      kind: 'orphan_links',
      targetTab: 'verification',
      focusHealth: true,
      count: ir.orphan_code_links.length,
      title: ir.orphan_code_links
        .slice(0, 3)
        .map((link) => link.tag_id)
        .join(', '),
    })
  }

  const warningDiagnostics = ir.diagnostics.filter(
    (diag) => diag.severity === 'warning' && !isUnmodeledDiagnostic(diag),
  )
  if (warningDiagnostics.length > 0) {
    actions.push({
      id: 'model_warning',
      priority: 'P2',
      kind: 'model_warning',
      targetTab: 'verification',
      focusHealth: true,
      count: warningDiagnostics.length,
      title: warningDiagnostics[0].code,
    })
  }

  // Unmodeled code attribution action (P0 when enforcement=fail, P1 when entrypoints found, else P2).
  const attr = ir.code_attribution ?? null
  if (attr) {
    const unmodeledFindings = attr.findings.filter((f) => f.code !== 'U4_UNCOVERED_BEHAVIOR')
    if (unmodeledFindings.length > 0) {
      const entrypoints = unmodeledFindings.filter(
        (f) => f.code === 'U2_UNMODELED_ENTRYPOINT',
      ).length
      const files = unmodeledFindings.filter((f) => f.code === 'U1_UNMODELED_FILE').length
      const functions = unmodeledFindings.filter((f) => f.code === 'U3_UNMODELED_FUNCTION').length
      const priority: ActionPriority =
        attr.policy.enforcement === 'fail' ? 'P0' : entrypoints > 0 ? 'P1' : 'P2'
      actions.push({
        id: 'unmodeled_code',
        priority,
        kind: 'unmodeled_code',
        targetTab: 'verification',
        focusAttribution: true,
        count: unmodeledFindings.length,
        title: `${entrypoints}/${files}/${functions}`,
        attributionBreakdown: { entrypoints, files, functions },
      })
    }

    const uncoveredFindings = attr.findings.filter((f) => f.code === 'U4_UNCOVERED_BEHAVIOR')
    if (uncoveredFindings.length > 0) {
      const covEnforcement = attr.policy.coverage_enforcement ?? 'warn'
      actions.push({
        id: 'uncovered_behavior',
        priority: covEnforcement === 'fail' ? 'P0' : 'P2',
        kind: 'uncovered_behavior',
        targetTab: 'verification',
        focusAttribution: true,
        count: uncoveredFindings.length,
        title: `${uncoveredFindings.length}`,
      })
    }
  }

  // P2: Aggregate all AI-inferred elements into one review action so unverified drafts never spam the list.
  const inferred = computeInferredBreakdown(ir)
  if (inferred.total > 0) {
    const fallbackSelection: Selection | undefined =
      inferred.reqs > 0
        ? undefined
        : inferred.firstInferredComponentId
          ? { kind: 'component', partId: inferred.firstInferredComponentId }
          : inferred.firstInferredFuncId
            ? { kind: 'feature', funcId: inferred.firstInferredFuncId }
            : inferred.firstInferredUseCaseId
              ? { kind: 'useCase', ucId: inferred.firstInferredUseCaseId }
              : undefined
    actions.push({
      id: 'inferred_review',
      priority: 'P2',
      kind: 'inferred_review',
      targetTab: inferred.reqs > 0 ? 'requirements' : 'overview',
      selection: fallbackSelection,
      focusInferred: true,
      count: inferred.total,
      title: `${inferred.reqs}/${inferred.funcs}/${inferred.components}`,
      inferredBreakdown: {
        reqs: inferred.reqs,
        funcs: inferred.funcs,
        components: inferred.components,
        useCases: inferred.useCases,
      },
    })
  }

  return actions
}

/**
 * Summarizes each architecture component's owned features and linked leaf-requirement verification status.
 */
export function buildComponentHealthCards(ir: CommonIR): {
  cards: ComponentHealthCard[]
  isFallback: boolean
} {
  const { architecture, isFallback } = buildFallbackArchitecture(ir)
  const rawNodes = architecture.nodes
  if (rawNodes.length === 0) {
    return { cards: [], isFallback }
  }

  const connectedIds = new Set<string>()
  for (const conn of architecture.connections) {
    connectedIds.add(conn.from_node_id)
    connectedIds.add(conn.to_node_id)
  }

  // Match the exact node visibility filter used in SystemOverviewView.
  const filtered = rawNodes.filter(
    (node) => node.children_ids.length === 0 || connectedIds.has(node.id),
  )
  const displayNodes = filtered.length > 0 ? filtered : rawNodes

  const funcById = new Map<string, IRFunctionElement>(ir.functions.map((f) => [f.func_id, f]))
  const leafReqById = new Map<string, IRRequirement>(
    ir.requirements.filter((r) => r.is_leaf).map((r) => [r.req_id, r]),
  )

  const cards: ComponentHealthCard[] = displayNodes.map((part) => {
    const uniqueLeafIds = new Set<string>()
    for (const reqId of part.allocated_req_ids) {
      if (leafReqById.has(reqId)) {
        uniqueLeafIds.add(reqId)
      }
    }
    for (const funcId of part.owned_func_ids) {
      const fn = funcById.get(funcId)
      if (!fn) {
        continue
      }
      for (const reqId of fn.allocated_req_ids) {
        if (leafReqById.has(reqId)) {
          uniqueLeafIds.add(reqId)
        }
      }
    }

    let leafReqPass = 0
    let leafReqWarn = 0
    let leafReqFail = 0
    let leafReqUnlinked = 0
    let inferredCount = part.review_status === 'inferred' ? 1 : 0
    for (const funcId of part.owned_func_ids) {
      if (funcId === part.func_id) {
        continue
      }
      if (funcById.get(funcId)?.review_status === 'inferred') {
        inferredCount += 1
      }
    }
    for (const reqId of uniqueLeafIds) {
      const req = leafReqById.get(reqId)
      if (!req) {
        continue
      }
      if (req.review_status === 'inferred') {
        inferredCount += 1
      }
      if (req.overall_status === 'pass') leafReqPass += 1
      else if (req.overall_status === 'warn') leafReqWarn += 1
      else if (req.overall_status === 'fail') leafReqFail += 1
      else if (req.overall_status === 'unlinked') leafReqUnlinked += 1
    }

    const leafReqTotal = uniqueLeafIds.size
    return {
      part,
      featureCount: part.owned_func_ids.length,
      portCount: part.ports.length,
      leafReqTotal,
      leafReqPass,
      leafReqWarn,
      leafReqFail,
      leafReqUnlinked,
      verifiedPct: leafReqTotal > 0 ? Math.round((leafReqPass / leafReqTotal) * 100) : null,
      inferredCount,
    }
  })

  return { cards, isFallback }
}
