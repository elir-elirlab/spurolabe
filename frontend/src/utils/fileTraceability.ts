import type {
  CommonIR,
  IRCodeAttributionFinding,
  IRCodeAttributionIgnored,
  IRDesignDecision,
  IRFunctionElement,
  IRImplLink,
  IROrphanCodeLink,
  IRPartNode,
  IRRequirement,
  IRTestCase,
  IRWorkspaceFileIgnoreReason,
  IRWorkspaceFileRole,
} from '../types/ir'
import type { Selection } from '../types/selection'
import { buildFallbackArchitecture } from './irFormat'

export type FileTraceRole = IRWorkspaceFileRole
export type FileTraceStatus = 'direct' | 'transitive' | 'unlinked' | 'ignored' | 'asset'
export type FileTraceSelection = { kind: 'file'; path: string } | { kind: 'dir'; path: string }
export type FileTraceViewMode = 'hierarchy' | 'flat'
export type FuncAttributionKind = 'direct' | 'transitive'

export interface FileModelElementSummary {
  kind: 'component' | 'function' | 'requirement' | 'behavior' | 'activity'
  id: string
  code?: string
  title: string
  line: number
  selection: Selection
}

export interface WorkspaceFileRecord {
  path: string
  role: FileTraceRole
  traceStatus: FileTraceStatus
  directFuncIds: string[]
  transitiveFuncIds: string[]
  implLinks: IRImplLink[]
  testCases: IRTestCase[]
  decisions: IRDesignDecision[]
  attachmentReqIds: string[]
  orphanLinks: IROrphanCodeLink[]
  findings: IRCodeAttributionFinding[]
  ignoredEntries: IRCodeAttributionIgnored[]
  ignoreReason: IRWorkspaceFileIgnoreReason | null
  modelElements: FileModelElementSummary[]
}

export interface DirectoryTraceStats {
  total: number
  direct: number
  transitive: number
  unlinked: number
  ignored: number
  asset: number
}

export interface WorkspaceFileIndex {
  files: WorkspaceFileRecord[]
  byPath: Map<string, WorkspaceFileRecord>
  dirStats: Map<string, DirectoryTraceStats>
  roleCounts: Record<'all' | FileTraceRole, number>
  statusCounts: Record<'all' | FileTraceStatus, number>
}

export interface TraceRequirementEntry {
  requirement: IRRequirement
  ancestors: IRRequirement[]
  testCases: IRTestCase[]
}

export interface TraceFunctionEntry {
  func: IRFunctionElement
  attribution: FuncAttributionKind
  matchedFiles: string[]
  ownerComponentName: string | null
  requirements: TraceRequirementEntry[]
}

export interface TraceComponentBranch {
  component: IRPartNode
  functions: TraceFunctionEntry[]
  directRequirements: TraceRequirementEntry[]
}

export interface TestReverseRequirementEntry {
  requirement: IRRequirement
  ancestors: IRRequirement[]
  functions: Array<{
    func: IRFunctionElement
    ownerComponentName: string | null
    implFiles: Array<{ file: string; line: number; symbol: string | null }>
  }>
}

export interface TestReverseBranch {
  testCase: IRTestCase
  requirements: TestReverseRequirementEntry[]
}

export interface TraceFlatSummary {
  functions: Array<{
    func: IRFunctionElement
    attribution: FuncAttributionKind
    matchedFiles: string[]
    ownerComponentName: string | null
  }>
  requirements: Array<{
    requirement: IRRequirement
    ancestors: IRRequirement[]
  }>
  testCases: IRTestCase[]
  decisions: IRDesignDecision[]
}

export interface FileTraceLookupResult {
  selection: FileTraceSelection
  targetFile: WorkspaceFileRecord | null
  targetFiles: WorkspaceFileRecord[]
  dirStats: DirectoryTraceStats | null
  unlinkedFiles: WorkspaceFileRecord[]
  branches: TraceComponentBranch[]
  unassignedFunctions: TraceFunctionEntry[]
  orphanRequirements: TraceRequirementEntry[]
  testReverseBranches: TestReverseBranch[]
  flat: TraceFlatSummary
  counts: {
    functions: number
    requirements: number
    testCases: number
    decisions: number
  }
}

const ROLE_PRIORITY: Record<FileTraceRole, number> = {
  asset: 0,
  impl: 1,
  test: 2,
  attachment: 3,
  decision: 4,
  model: 5,
}

const ID_SPLIT_RE = /^((?:REQ|FUNC)-[A-Z][A-Z0-9]{1,7}|ADR)-(\d+)$/

function normalizeTracePath(raw: string): string {
  return raw
    .replace(/\\/g, '/')
    .replace(/^(\.\/)+/, '')
    .replace(/^\/+/, '')
    .trim()
}

function compareNaturalId(a: string, b: string): number {
  const ma = ID_SPLIT_RE.exec(a)
  const mb = ID_SPLIT_RE.exec(b)
  if (ma && mb) {
    if (ma[1] !== mb[1]) {
      return ma[1].localeCompare(mb[1], 'en')
    }
    return Number(ma[2]) - Number(mb[2])
  }
  return a.localeCompare(b, 'en')
}

function collectAncestors(
  req: IRRequirement,
  reqById: Map<string, IRRequirement>,
): IRRequirement[] {
  const ancestors: IRRequirement[] = []
  const visited = new Set<string>([req.req_id])
  let parentId = req.parent_req_id
  while (parentId && !visited.has(parentId)) {
    visited.add(parentId)
    const parent = reqById.get(parentId)
    if (!parent) {
      break
    }
    ancestors.push(parent)
    parentId = parent.parent_req_id
  }
  return ancestors
}

function emptyDirStats(): DirectoryTraceStats {
  return { total: 0, direct: 0, transitive: 0, unlinked: 0, ignored: 0, asset: 0 }
}

/**
 * Build a unified file-level traceability index merging `ir.workspace_files`
 * (when present) with every file referenced across Common IR sections.
 */
// @func FUNC-UI-0006
export function buildWorkspaceFileIndex(ir: CommonIR): WorkspaceFileIndex {
  const roleByPath = new Map<string, FileTraceRole>()
  const ignoreReasonByPath = new Map<string, IRWorkspaceFileIgnoreReason | null>()
  const implLinksByFile = new Map<string, IRImplLink[]>()
  const transitiveFuncsByFile = new Map<string, Set<string>>()
  const testsByFile = new Map<string, IRTestCase[]>()
  const decisionsByFile = new Map<string, IRDesignDecision[]>()
  const attachmentReqsByFile = new Map<string, Set<string>>()
  const orphansByFile = new Map<string, IROrphanCodeLink[]>()
  const findingsByFile = new Map<string, IRCodeAttributionFinding[]>()
  const ignoredEntriesByFile = new Map<string, IRCodeAttributionIgnored[]>()
  const modelElementsByFile = new Map<string, FileModelElementSummary[]>()

  const registerFile = (rawPath: string, role: FileTraceRole): string | null => {
    const norm = normalizeTracePath(rawPath)
    if (!norm) {
      return null
    }
    const existing = roleByPath.get(norm)
    if (!existing || ROLE_PRIORITY[role] > ROLE_PRIORITY[existing]) {
      roleByPath.set(norm, role)
    }
    return norm
  }

  // 1. Seed from optional ir.workspace_files inventory (includes untagged files and assets).
  for (const entry of ir.workspace_files ?? []) {
    const norm = registerFile(entry.path, entry.role)
    if (norm && (entry.role === 'impl' || entry.role === 'test')) {
      ignoreReasonByPath.set(norm, entry.ignore_reason ?? null)
    }
  }

  // 2. Always merge model files and element locations from the IR.
  for (const modelFile of ir.toolchain.model_files) {
    registerFile(modelFile, 'model')
  }

  const pushModelElement = (rawFile: string, elem: FileModelElementSummary) => {
    const norm = registerFile(rawFile, 'model')
    if (!norm) {
      return
    }
    const list = modelElementsByFile.get(norm) ?? []
    if (!list.some((item) => item.kind === elem.kind && item.id === elem.id)) {
      list.push(elem)
      modelElementsByFile.set(norm, list)
    }
  }

  for (const node of ir.architecture.nodes) {
    pushModelElement(node.location.file, {
      kind: 'component',
      id: node.id,
      title: node.name,
      line: node.location.line,
      selection: { kind: 'component', partId: node.id },
    })
  }
  for (const fn of ir.functions) {
    pushModelElement(fn.location.file, {
      kind: 'function',
      id: fn.func_id,
      code: fn.func_id,
      title: fn.title,
      line: fn.location.line,
      selection: { kind: 'feature', funcId: fn.func_id },
    })
    for (const link of fn.impl_links) {
      const norm = registerFile(link.file, 'impl')
      if (!norm) {
        continue
      }
      const list = implLinksByFile.get(norm) ?? []
      list.push(link)
      implLinksByFile.set(norm, list)
    }
  }
  for (const req of ir.requirements) {
    pushModelElement(req.location.file, {
      kind: 'requirement',
      id: req.req_id,
      code: req.req_id,
      title: req.title,
      line: req.location.line,
      selection: { kind: 'requirement', reqId: req.req_id },
    })
    for (const att of req.attachments ?? []) {
      if (!att.exists) {
        continue
      }
      const norm = registerFile(att.path, 'attachment')
      if (!norm) {
        continue
      }
      const set = attachmentReqsByFile.get(norm) ?? new Set<string>()
      set.add(req.req_id)
      attachmentReqsByFile.set(norm, set)
    }
  }
  for (const beh of ir.behaviors) {
    const firstState = beh.states[0]
    if (!firstState) {
      continue
    }
    pushModelElement(firstState.location.file, {
      kind: 'behavior',
      id: beh.id,
      title: beh.qname.split('::').pop() ?? beh.qname,
      line: firstState.location.line,
      selection: { kind: 'state', machineId: beh.id, stateId: firstState.id },
    })
  }
  for (const act of ir.activities) {
    const loc = act.location
    const firstNode = act.nodes[0]
    if (!loc || !firstNode) {
      continue
    }
    pushModelElement(loc.file, {
      kind: 'activity',
      id: act.id,
      title: act.name,
      line: loc.line,
      selection: { kind: 'activityNode', activityId: act.id, nodeId: firstNode.id },
    })
  }

  // 3. Test cases, decisions, and orphan tags.
  for (const tc of ir.test_cases) {
    const norm = registerFile(tc.file, 'test')
    if (!norm) {
      continue
    }
    const list = testsByFile.get(norm) ?? []
    list.push(tc)
    testsByFile.set(norm, list)
  }

  for (const dec of ir.decisions) {
    const norm = registerFile(dec.file, 'decision')
    if (!norm) {
      continue
    }
    const list = decisionsByFile.get(norm) ?? []
    list.push(dec)
    decisionsByFile.set(norm, list)
  }

  for (const orphan of ir.orphan_code_links) {
    const norm = registerFile(orphan.file, orphan.role === 'test' ? 'test' : 'impl')
    if (!norm) {
      continue
    }
    const list = orphansByFile.get(norm) ?? []
    list.push(orphan)
    orphansByFile.set(norm, list)
  }

  // 4. Code attribution maps, findings, and inline ignores.
  const codeAttr = ir.code_attribution
  if (codeAttr) {
    for (const [rawFile, funcIds] of Object.entries(codeAttr.file_func_map ?? {})) {
      if (!Array.isArray(funcIds)) {
        continue
      }
      const norm = registerFile(rawFile, 'impl')
      if (!norm) {
        continue
      }
      const set = transitiveFuncsByFile.get(norm) ?? new Set<string>()
      for (const fid of funcIds) {
        set.add(fid)
      }
      transitiveFuncsByFile.set(norm, set)
    }
    for (const finding of codeAttr.findings ?? []) {
      const norm = registerFile(finding.file, 'impl')
      if (!norm) {
        continue
      }
      const list = findingsByFile.get(norm) ?? []
      list.push(finding)
      findingsByFile.set(norm, list)
    }
    for (const ignored of codeAttr.ignored ?? []) {
      const norm = registerFile(ignored.file, 'impl')
      if (!norm) {
        continue
      }
      const list = ignoredEntriesByFile.get(norm) ?? []
      list.push(ignored)
      ignoredEntriesByFile.set(norm, list)
    }
  }

  // 5. Assemble sorted WorkspaceFileRecord entries and aggregate stats.
  const files: WorkspaceFileRecord[] = []
  const byPath = new Map<string, WorkspaceFileRecord>()
  const dirStats = new Map<string, DirectoryTraceStats>()
  const roleCounts: Record<'all' | FileTraceRole, number> = {
    all: 0,
    impl: 0,
    test: 0,
    model: 0,
    decision: 0,
    attachment: 0,
    asset: 0,
  }
  const statusCounts: Record<'all' | FileTraceStatus, number> = {
    all: 0,
    direct: 0,
    transitive: 0,
    unlinked: 0,
    ignored: 0,
    asset: 0,
  }

  for (const path of Array.from(roleByPath.keys()).sort((a, b) => a.localeCompare(b, 'en'))) {
    const role = roleByPath.get(path)!
    const implLinks = (implLinksByFile.get(path) ?? [])
      .slice()
      .sort((a, b) => a.line - b.line || compareNaturalId(a.func_id, b.func_id))
    const directFuncSet = new Set(implLinks.map((link) => link.func_id))
    const directFuncIds = Array.from(directFuncSet).sort(compareNaturalId)
    const transitiveFuncIds = Array.from(transitiveFuncsByFile.get(path) ?? [])
      .filter((fid) => !directFuncSet.has(fid))
      .sort(compareNaturalId)
    const testCases = (testsByFile.get(path) ?? [])
      .slice()
      .sort((a, b) => a.line - b.line || a.test_id.localeCompare(b.test_id, 'en'))
    const decisions = (decisionsByFile.get(path) ?? [])
      .slice()
      .sort((a, b) => compareNaturalId(a.adr_id, b.adr_id))
    const attachmentReqIds = Array.from(attachmentReqsByFile.get(path) ?? []).sort(compareNaturalId)
    const orphanLinks = (orphansByFile.get(path) ?? [])
      .slice()
      .sort((a, b) => a.line - b.line || a.tag_id.localeCompare(b.tag_id, 'en'))
    const findings = (findingsByFile.get(path) ?? [])
      .slice()
      .sort((a, b) => a.line - b.line || a.finding_id.localeCompare(b.finding_id, 'en'))
    const ignoredEntries = (ignoredEntriesByFile.get(path) ?? [])
      .slice()
      .sort((a, b) => a.line - b.line)
    const rawIgnoreReason =
      role === 'impl' || role === 'test' ? (ignoreReasonByPath.get(path) ?? null) : null
    const hasInlineFileIgnore = ignoredEntries.some((item) => item.scope === 'file')
    const ignoreReason: IRWorkspaceFileIgnoreReason | null =
      rawIgnoreReason ?? (role === 'impl' && hasInlineFileIgnore ? 'inline' : null)
    const modelElements = (modelElementsByFile.get(path) ?? [])
      .slice()
      .sort((a, b) => a.line - b.line || a.id.localeCompare(b.id, 'en'))

    let traceStatus: FileTraceStatus = 'unlinked'
    if (role === 'asset') {
      traceStatus = 'asset'
    } else if (role === 'impl') {
      if (implLinks.length > 0) {
        traceStatus = 'direct'
      } else if (transitiveFuncIds.length > 0) {
        traceStatus = 'transitive'
      } else if (ignoreReason !== null) {
        traceStatus = 'ignored'
      } else {
        traceStatus = 'unlinked'
      }
    } else if (role === 'test') {
      if (testCases.length > 0) {
        traceStatus = 'direct'
      } else if (ignoreReason !== null) {
        traceStatus = 'ignored'
      } else {
        traceStatus = 'unlinked'
      }
    } else if (role === 'model') {
      traceStatus = modelElements.length > 0 ? 'direct' : 'unlinked'
    } else if (role === 'decision') {
      traceStatus = decisions.some(
        (d) => d.linked_req_ids.length > 0 || d.linked_func_ids.length > 0,
      )
        ? 'direct'
        : 'unlinked'
    } else if (role === 'attachment') {
      traceStatus = attachmentReqIds.length > 0 ? 'direct' : 'unlinked'
    }

    const record: WorkspaceFileRecord = {
      path,
      role,
      traceStatus,
      directFuncIds,
      transitiveFuncIds,
      implLinks,
      testCases,
      decisions,
      attachmentReqIds,
      orphanLinks,
      findings,
      ignoredEntries,
      ignoreReason,
      modelElements,
    }
    files.push(record)
    byPath.set(path, record)
    roleCounts.all += 1
    roleCounts[role] += 1
    statusCounts.all += 1
    statusCounts[traceStatus] += 1

    const segments = path.split('/')
    for (let idx = 1; idx < segments.length; idx += 1) {
      const dirPath = segments.slice(0, idx).join('/')
      const stats = dirStats.get(dirPath) ?? emptyDirStats()
      stats.total += 1
      stats[traceStatus] += 1
      dirStats.set(dirPath, stats)
    }
  }

  return {
    files,
    byPath,
    dirStats,
    roleCounts,
    statusCounts,
  }
}

/**
 * Compute direct reverse-lookup traceability for a single selected file or directory.
 * Strictly excludes 1-hop indirect neighbor ripples (handled by the Impact tab).
 */
// @func FUNC-UI-0006
export function computeTraceLookup(
  ir: CommonIR,
  index: WorkspaceFileIndex,
  selection: FileTraceSelection,
): FileTraceLookupResult {
  const { architecture } = buildFallbackArchitecture(ir)
  const partById = new Map<string, IRPartNode>(architecture.nodes.map((n) => [n.id, n]))
  const funcById = new Map<string, IRFunctionElement>(ir.functions.map((f) => [f.func_id, f]))
  const reqById = new Map<string, IRRequirement>(ir.requirements.map((r) => [r.req_id, r]))
  const testById = new Map<string, IRTestCase>(ir.test_cases.map((tc) => [tc.test_id, tc]))

  const targetFile = selection.kind === 'file' ? (index.byPath.get(selection.path) ?? null) : null
  const targetFiles: WorkspaceFileRecord[] =
    selection.kind === 'file'
      ? targetFile
        ? [targetFile]
        : []
      : index.files.filter((file) => file.path.startsWith(`${selection.path}/`))

  const dirStats: DirectoryTraceStats | null =
    selection.kind === 'dir' ? (index.dirStats.get(selection.path) ?? emptyDirStats()) : null
  const unlinkedFiles =
    selection.kind === 'dir' ? targetFiles.filter((file) => file.traceStatus === 'unlinked') : []

  const directFuncIds = new Set<string>()
  const attributionByFunc = new Map<string, FuncAttributionKind>()
  const matchedFilesByFunc = new Map<string, string[]>()
  const directReqIds = new Set<string>()
  const directTestIds = new Set<string>()
  const directDecisionIds = new Set<string>()

  const markFunc = (funcId: string, kind: FuncAttributionKind, filePath: string) => {
    if (!funcById.has(funcId)) {
      return
    }
    directFuncIds.add(funcId)
    const prev = attributionByFunc.get(funcId)
    if (prev !== 'direct') {
      attributionByFunc.set(funcId, kind)
    }
    const list = matchedFilesByFunc.get(funcId) ?? []
    if (!list.includes(filePath)) {
      list.push(filePath)
      matchedFilesByFunc.set(funcId, list)
    }
  }

  for (const file of targetFiles) {
    for (const fid of file.directFuncIds) {
      markFunc(fid, 'direct', file.path)
    }
    for (const fid of file.transitiveFuncIds) {
      markFunc(fid, 'transitive', file.path)
    }
    for (const tc of file.testCases) {
      directTestIds.add(tc.test_id)
      for (const rid of tc.req_ids) {
        if (reqById.has(rid)) {
          directReqIds.add(rid)
        }
      }
    }
    for (const dec of file.decisions) {
      directDecisionIds.add(dec.adr_id)
      for (const fid of dec.linked_func_ids) {
        markFunc(fid, 'direct', file.path)
      }
      for (const rid of dec.linked_req_ids) {
        if (reqById.has(rid)) {
          directReqIds.add(rid)
        }
      }
    }
    for (const rid of file.attachmentReqIds) {
      if (reqById.has(rid)) {
        directReqIds.add(rid)
      }
    }
    for (const elem of file.modelElements) {
      if (elem.kind === 'function') {
        markFunc(elem.id, 'direct', file.path)
      } else if (elem.kind === 'requirement' && reqById.has(elem.id)) {
        directReqIds.add(elem.id)
      }
    }
  }

  // Expand functions -> allocated requirements (and for test-only targets, requirements -> allocated functions).
  for (const fid of directFuncIds) {
    const fn = funcById.get(fid)
    if (!fn) {
      continue
    }
    for (const rid of fn.allocated_req_ids) {
      if (reqById.has(rid)) {
        directReqIds.add(rid)
      }
    }
  }

  if (selection.kind === 'file' && targetFile?.role === 'test') {
    for (const rid of directReqIds) {
      const req = reqById.get(rid)
      if (!req) {
        continue
      }
      for (const fid of req.allocated_functions) {
        if (funcById.has(fid)) {
          directFuncIds.add(fid)
          if (!attributionByFunc.has(fid)) {
            attributionByFunc.set(fid, 'direct')
          }
        }
      }
    }
  }

  // Collect tests linked to any resolved requirement.
  const allTestIds = new Set<string>(directTestIds)
  for (const rid of directReqIds) {
    const req = reqById.get(rid)
    if (!req) {
      continue
    }
    for (const tid of req.test_case_ids) {
      if (testById.has(tid)) {
        allTestIds.add(tid)
      }
    }
  }

  // Collect decisions directly inside target OR linked to any resolved func/req.
  const decisions = ir.decisions
    .filter(
      (dec) =>
        directDecisionIds.has(dec.adr_id) ||
        dec.linked_req_ids.some((rid) => directReqIds.has(rid)) ||
        dec.linked_func_ids.some((fid) => directFuncIds.has(fid)),
    )
    .slice()
    .sort((a, b) => compareNaturalId(a.adr_id, b.adr_id))

  // Build Hierarchy view (Component -> Function -> Requirement -> TestCase).
  const buildReqEntry = (req: IRRequirement): TraceRequirementEntry => ({
    requirement: req,
    ancestors: collectAncestors(req, reqById),
    testCases: req.test_case_ids
      .map((tid) => testById.get(tid))
      .filter((tc): tc is IRTestCase => Boolean(tc))
      .sort((a, b) => a.file.localeCompare(b.file, 'en') || a.line - b.line),
  })

  const sortedFuncIds = Array.from(directFuncIds).sort(compareNaturalId)
  const coveredReqIds = new Set<string>()
  const funcsByComp = new Map<string, TraceFunctionEntry[]>()
  const unassignedFunctions: TraceFunctionEntry[] = []

  for (const fid of sortedFuncIds) {
    const fn = funcById.get(fid)
    if (!fn) {
      continue
    }
    const reqEntries: TraceRequirementEntry[] = []
    for (const rid of fn.allocated_req_ids.slice().sort(compareNaturalId)) {
      if (!directReqIds.has(rid)) {
        continue
      }
      const req = reqById.get(rid)
      if (!req) {
        continue
      }
      coveredReqIds.add(rid)
      reqEntries.push(buildReqEntry(req))
    }
    const entry: TraceFunctionEntry = {
      func: fn,
      attribution: attributionByFunc.get(fid) ?? 'direct',
      matchedFiles: (matchedFilesByFunc.get(fid) ?? []).slice().sort(),
      ownerComponentName: fn.owner_component_id
        ? (partById.get(fn.owner_component_id)?.name ?? null)
        : null,
      requirements: reqEntries,
    }
    if (fn.owner_component_id && partById.has(fn.owner_component_id)) {
      const bucket = funcsByComp.get(fn.owner_component_id) ?? []
      bucket.push(entry)
      funcsByComp.set(fn.owner_component_id, bucket)
    } else {
      unassignedFunctions.push(entry)
    }
  }

  const branches: TraceComponentBranch[] = Array.from(funcsByComp.keys())
    .sort((a, b) => (partById.get(a)?.name ?? a).localeCompare(partById.get(b)?.name ?? b, 'en'))
    .map((compId) => ({
      component: partById.get(compId)!,
      functions: funcsByComp.get(compId) ?? [],
      directRequirements: [],
    }))

  const orphanRequirements: TraceRequirementEntry[] = Array.from(directReqIds)
    .sort(compareNaturalId)
    .filter((rid) => !coveredReqIds.has(rid))
    .map((rid) => reqById.get(rid))
    .filter((req): req is IRRequirement => Boolean(req))
    .map(buildReqEntry)

  // Build Test-Reverse hierarchy for single test files (Test -> Req -> Func -> Impl file).
  const testReverseBranches: TestReverseBranch[] = []
  if (selection.kind === 'file' && targetFile?.role === 'test') {
    for (const tc of targetFile.testCases) {
      const reqEntries: TestReverseRequirementEntry[] = tc.req_ids
        .slice()
        .sort(compareNaturalId)
        .map((rid) => reqById.get(rid))
        .filter((req): req is IRRequirement => Boolean(req))
        .map((req) => ({
          requirement: req,
          ancestors: collectAncestors(req, reqById),
          functions: req.allocated_functions
            .slice()
            .sort(compareNaturalId)
            .map((fid) => funcById.get(fid))
            .filter((fn): fn is IRFunctionElement => Boolean(fn))
            .map((fn) => ({
              func: fn,
              ownerComponentName: fn.owner_component_id
                ? (partById.get(fn.owner_component_id)?.name ?? null)
                : null,
              implFiles: fn.impl_links
                .slice()
                .sort((a, b) => a.file.localeCompare(b.file, 'en') || a.line - b.line)
                .map((link) => ({
                  file: normalizeTracePath(link.file),
                  line: link.line,
                  symbol: link.symbol,
                })),
            })),
        }))
      testReverseBranches.push({ testCase: tc, requirements: reqEntries })
    }
  }

  // Build deduplicated Flat lists.
  const flatFunctions = sortedFuncIds
    .map((fid) => funcById.get(fid))
    .filter((fn): fn is IRFunctionElement => Boolean(fn))
    .map((fn) => ({
      func: fn,
      attribution: attributionByFunc.get(fn.func_id) ?? 'direct',
      matchedFiles: (matchedFilesByFunc.get(fn.func_id) ?? []).slice().sort(),
      ownerComponentName: fn.owner_component_id
        ? (partById.get(fn.owner_component_id)?.name ?? null)
        : null,
    }))

  const flatRequirements = Array.from(directReqIds)
    .sort(compareNaturalId)
    .map((rid) => reqById.get(rid))
    .filter((req): req is IRRequirement => Boolean(req))
    .map((req) => ({
      requirement: req,
      ancestors: collectAncestors(req, reqById),
    }))

  const flatTestCases = Array.from(allTestIds)
    .map((tid) => testById.get(tid))
    .filter((tc): tc is IRTestCase => Boolean(tc))
    .sort((a, b) => a.file.localeCompare(b.file, 'en') || a.line - b.line)

  return {
    selection,
    targetFile,
    targetFiles,
    dirStats,
    unlinkedFiles,
    branches,
    unassignedFunctions,
    orphanRequirements,
    testReverseBranches,
    flat: {
      functions: flatFunctions,
      requirements: flatRequirements,
      testCases: flatTestCases,
      decisions,
    },
    counts: {
      functions: flatFunctions.length,
      requirements: flatRequirements.length,
      testCases: flatTestCases.length,
      decisions: decisions.length,
    },
  }
}

export const FILES_SIDEBAR_WIDTH_STORAGE_KEY = 'spurolabe.filesSidebarWidth'
export const DEFAULT_FILES_SIDEBAR_WIDTH = 340
export const MIN_FILES_SIDEBAR_WIDTH = 240
export const MAX_FILES_SIDEBAR_WIDTH = 720
const MAX_FILES_SIDEBAR_RATIO = 0.65

/**
 * Compute the upper width bound for the Files tab sidebar based on container or viewport width.
 */
// @func FUNC-UI-0006
export function getMaxFilesSidebarWidth(containerWidth?: number): number {
  const effectiveWidth =
    containerWidth ??
    (typeof window !== 'undefined' && window.innerWidth > 0 ? window.innerWidth : 0)
  if (effectiveWidth > 0) {
    return Math.max(
      MIN_FILES_SIDEBAR_WIDTH,
      Math.min(MAX_FILES_SIDEBAR_WIDTH, Math.floor(effectiveWidth * MAX_FILES_SIDEBAR_RATIO)),
    )
  }
  return MAX_FILES_SIDEBAR_WIDTH
}

/**
 * Clamp a requested Files tab sidebar width into the supported pixel range.
 */
// @func FUNC-UI-0006
export function clampFilesSidebarWidth(width: number, containerWidth?: number): number {
  if (!Number.isFinite(width)) {
    return DEFAULT_FILES_SIDEBAR_WIDTH
  }
  const rounded = Math.round(width)
  return Math.max(
    MIN_FILES_SIDEBAR_WIDTH,
    Math.min(getMaxFilesSidebarWidth(containerWidth), rounded),
  )
}

/**
 * Load the persisted Files tab sidebar width from localStorage, falling back to DEFAULT_FILES_SIDEBAR_WIDTH.
 */
// @func FUNC-UI-0006
export function loadFilesSidebarWidth(containerWidth?: number): number {
  try {
    const raw = window.localStorage.getItem(FILES_SIDEBAR_WIDTH_STORAGE_KEY)
    if (!raw) {
      return DEFAULT_FILES_SIDEBAR_WIDTH
    }
    const parsed = Number(raw)
    if (!Number.isFinite(parsed) || parsed <= 0) {
      return DEFAULT_FILES_SIDEBAR_WIDTH
    }
    return clampFilesSidebarWidth(parsed, containerWidth)
  } catch {
    // Ignore storage access errors in private or restricted file:// snapshot contexts.
    return DEFAULT_FILES_SIDEBAR_WIDTH
  }
}

/**
 * Persist the user-chosen Files tab sidebar width to localStorage.
 */
// @func FUNC-UI-0006
export function saveFilesSidebarWidth(width: number): void {
  try {
    window.localStorage.setItem(FILES_SIDEBAR_WIDTH_STORAGE_KEY, String(Math.round(width)))
  } catch {
    // Ignore storage access errors in private or restricted file:// snapshot contexts.
  }
}
