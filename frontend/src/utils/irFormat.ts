import type {
  CommonIR,
  IRArchitectureGraph,
  IRDecisionStatus,
  IRDesignDecision,
  IRModelCheckStatus,
  IRModelVerification,
  IRNodeStatus,
  IRPartNode,
  IRRequirement,
  IRTestCase,
  IRUseCase,
} from '../types/ir'
import { buildEditorUri } from './editorLink'

export const STATUS_COLORS: Record<IRNodeStatus, string> = {
  pass: '#16a34a',
  warn: '#d97706',
  fail: '#dc2626',
  unlinked: '#64748b',
  none: '#94a3b8',
}

export const MODEL_CHECK_COLORS: Record<IRModelCheckStatus, string> = {
  holds: '#16a34a',
  fails: '#dc2626',
  unresolved: '#d97706',
  not_applicable: '#94a3b8',
}

export const MODEL_VERIF_COLORS: Record<IRModelVerification['verdict'], string> = {
  pass: '#16a34a',
  fail: '#dc2626',
  error: '#dc2626',
  inconclusive: '#d97706',
}

export const DECISION_STATUS_COLORS: Record<IRDecisionStatus, string> = {
  accepted: '#16a34a',
  proposed: '#2563eb',
  deprecated: '#64748b',
  superseded: '#d97706',
}

export interface RequirementTreeItem {
  req: IRRequirement
  depth: number
  hasChildren: boolean
}

export interface TestCaseSummary {
  pass: number
  fail: number
  error: number
  skip: number
  totalDurationMs: number | null
  firstFailureMessage: string | null
}

/**
 * Build a vscode://file/... deep link from workspaceRoot, repo-relative file, and 1-based line.
 */
// @func FUNC-UI-0002
export function buildVscodeUri(workspaceRoot: string, file: string, line: number): string {
  return buildEditorUri(workspaceRoot, file, line)
}

/**
 * Format a Git commit hash to 7 characters with '*' suffix when working tree is dirty.
 */
export function shortCommit(commit: string | null, dirty: boolean | null): string {
  if (!commit) {
    return 'no-git'
  }
  const short = commit.slice(0, 7)
  return dirty ? `${short}*` : short
}

/**
 * Format ISO 8601 timestamp into a compact readable YYYY-MM-DD HH:mm string.
 */
export function formatTimestamp(iso: string | null): string {
  if (!iso) {
    return '—'
  }
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) {
    return iso
  }
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())} ` +
    `${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
  )
}

/**
 * Format duration in milliseconds for test tables.
 */
export function formatDurationMs(ms: number | null): string {
  if (ms === null || !Number.isFinite(ms)) {
    return '—'
  }
  if (ms < 1000) {
    return `${Math.round(ms)} ms`
  }
  return `${(ms / 1000).toFixed(2)} s`
}

/**
 * Flatten requirements into a depth-annotated tree order using parent_req_id / children_req_ids.
 */
export function buildRequirementTree(requirements: IRRequirement[]): RequirementTreeItem[] {
  const byId = new Map<string, IRRequirement>()
  for (const req of requirements) {
    byId.set(req.req_id, req)
  }

  const ordered: RequirementTreeItem[] = []
  const visited = new Set<string>()

  const visit = (req: IRRequirement, depth: number) => {
    if (visited.has(req.req_id)) {
      return
    }
    visited.add(req.req_id)
    const children = req.children_req_ids
      .map((cid) => byId.get(cid))
      .filter((child): child is IRRequirement => Boolean(child))

    ordered.push({
      req,
      depth,
      hasChildren: children.length > 0,
    })

    for (const child of children) {
      visit(child, depth + 1)
    }
  }

  for (const req of requirements) {
    if (!req.parent_req_id || !byId.has(req.parent_req_id)) {
      visit(req, 0)
    }
  }

  // Append any remaining requirements in case of disconnected references.
  for (const req of requirements) {
    if (!visited.has(req.req_id)) {
      visit(req, 0)
    }
  }

  return ordered
}

/**
 * Return IR architecture, or synthesize virtual Component nodes grouped by file when nodes[] is empty.
 */
export function buildFallbackArchitecture(ir: CommonIR): {
  architecture: IRArchitectureGraph
  isFallback: boolean
} {
  if (ir.architecture.nodes.length > 0) {
    return { architecture: ir.architecture, isFallback: false }
  }

  const groups = new Map<string, IRPartNode>()
  for (const func of ir.functions) {
    const fileKey = func.impl_links[0]?.file ?? 'Unassigned'
    let node = groups.get(fileKey)
    if (!node) {
      const label = fileKey.split('/').pop() || fileKey
      node = {
        id: `virtual::${fileKey}`,
        qname: fileKey,
        name: label,
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        kind: 'part',
        def_qname: null,
        func_id: null,
        owned_func_ids: [],
        parent_id: null,
        children_ids: [],
        ports: [],
        allocated_req_ids: [],
        status: 'none',
        location: func.location,
      }
      groups.set(fileKey, node)
    }
    node.owned_func_ids.push(func.func_id)
    for (const reqId of func.allocated_req_ids) {
      if (!node.allocated_req_ids.includes(reqId)) {
        node.allocated_req_ids.push(reqId)
      }
    }
  }

  // Derive worst status per virtual node from its owned functions.
  const rank: Record<IRNodeStatus, number> = {
    none: 0,
    pass: 1,
    warn: 2,
    unlinked: 3,
    fail: 4,
  }
  const funcById = new Map(ir.functions.map((f) => [f.func_id, f]))
  for (const node of groups.values()) {
    let worst: IRNodeStatus = 'none'
    for (const fid of node.owned_func_ids) {
      const st = funcById.get(fid)?.overall_status ?? 'none'
      if (rank[st] > rank[worst]) {
        worst = st
      }
    }
    node.status = worst
  }

  return {
    architecture: {
      nodes: Array.from(groups.values()),
      connections: [],
      mermaid: null,
    },
    isFallback: true,
  }
}

/**
 * Summarize execution counts, duration, and first failure message for a TestCase.
 */
export function summarizeTestCase(tc: IRTestCase): TestCaseSummary {
  let pass = 0
  let fail = 0
  let error = 0
  let skip = 0
  let durationSum = 0
  let hasDuration = false
  let firstFailureMessage: string | null = null

  for (const res of tc.results) {
    if (res.status === 'pass') pass += 1
    else if (res.status === 'fail') fail += 1
    else if (res.status === 'error') error += 1
    else if (res.status === 'skip') skip += 1

    if (res.duration_ms !== null) {
      durationSum += res.duration_ms
      hasDuration = true
    }
    if (!firstFailureMessage && (res.status === 'fail' || res.status === 'error') && res.message) {
      firstFailureMessage = res.message
    }
  }

  return {
    pass,
    fail,
    error,
    skip,
    totalDurationMs: hasDuration ? durationSum : null,
    firstFailureMessage,
  }
}

/**
 * Return DesignDecisions linked to a given requirement ID.
 */
export function getDecisionsForRequirement(
  decisions: IRDesignDecision[],
  reqId: string,
): IRDesignDecision[] {
  return decisions.filter((d) => d.linked_req_ids.includes(reqId))
}

/**
 * Return DesignDecisions linked to a given function ID.
 */
export function getDecisionsForFunction(
  decisions: IRDesignDecision[],
  funcId: string,
): IRDesignDecision[] {
  return decisions.filter((d) => d.linked_func_ids.includes(funcId))
}

/**
 * Return deduplicated DesignDecisions linked to a Component via its functions or satisfied requirements.
 */
export function getDecisionsForComponent(
  decisions: IRDesignDecision[],
  part: IRPartNode,
): IRDesignDecision[] {
  const funcSet = new Set<string>(part.owned_func_ids)
  if (part.func_id) {
    funcSet.add(part.func_id)
  }
  const reqSet = new Set<string>(part.allocated_req_ids)
  return decisions.filter(
    (d) =>
      d.linked_func_ids.some((fid) => funcSet.has(fid)) ||
      d.linked_req_ids.some((rid) => reqSet.has(rid)),
  )
}

/**
 * Return DesignDecisions linked to a given UseCase ID.
 */
export function getDecisionsForUseCase(
  decisions: IRDesignDecision[],
  ucId: string,
): IRDesignDecision[] {
  return decisions.filter((d) => d.linked_uc_ids.includes(ucId))
}

/**
 * Return UseCases referencing a requirement directly or via one of its ancestor requirements.
 */
export function getUseCasesForRequirement(ir: CommonIR, reqId: string): IRUseCase[] {
  const reqById = new Map<string, IRRequirement>(ir.requirements.map((r) => [r.req_id, r]))
  const lineage = new Set<string>([reqId])
  let curr = reqById.get(reqId)?.parent_req_id ?? null
  while (curr && !lineage.has(curr)) {
    lineage.add(curr)
    curr = reqById.get(curr)?.parent_req_id ?? null
  }
  return ir.use_cases.filter((uc) => uc.allocated_req_ids.some((rid) => lineage.has(rid)))
}

/**
 * Return UseCases referencing a given Activity Flow ID.
 */
export function getUseCasesForActivity(ir: CommonIR, activityId: string): IRUseCase[] {
  return ir.use_cases.filter((uc) => uc.activity_ids.includes(activityId))
}

/**
 * Return UseCases participated in by a given Actor ID.
 */
export function getUseCasesForActor(ir: CommonIR, actorId: string): IRUseCase[] {
  return ir.use_cases.filter((uc) => uc.actor_ids.includes(actorId))
}
