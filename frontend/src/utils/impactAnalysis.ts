import type {
  CommonIR,
  IRActivityEdge,
  IRActivityFlow,
  IRActivityNode,
  IRActor,
  IRBehaviorMachine,
  IRConnectionEdge,
  IRDesignDecision,
  IRFunctionElement,
  IRPartNode,
  IRRequirement,
  IRTestCase,
  IRUseCase,
} from '../types/ir'
import { buildFallbackArchitecture } from './irFormat'

export type ImpactMode = 'git' | 'whatif'

export type ChangedFileStatus = 'model' | 'impl' | 'test' | 'decision' | 'attachment' | 'unmapped'

export type WhatIfTargetKind = 'component' | 'feature' | 'requirement' | 'use_case'

export interface WhatIfTarget {
  kind: WhatIfTargetKind
  id: string
}

export interface ImpactedRequirementNode {
  requirement: IRRequirement
  ancestors: IRRequirement[]
  testCases: IRTestCase[]
  matchedFiles: string[]
}

export interface ImpactedFunctionNode {
  func: IRFunctionElement
  matchedFiles: string[]
  requirements: ImpactedRequirementNode[]
}

export interface ImpactedComponentBranch {
  component: IRPartNode
  functions: ImpactedFunctionNode[]
  directSatisfiedRequirements: ImpactedRequirementNode[]
}

export interface IndirectComponentImpact {
  component: IRPartNode
  direction: 'downstream' | 'upstream'
  viaComponentId: string
  viaComponentName: string
  connectionLabel: string | null
}

/**
 * 1-hop upstream/downstream function impact discovered by traversing Activity Flows
 * (passing transparently through decision/merge/fork/join control nodes).
 */
export interface IndirectFunctionImpact {
  func: IRFunctionElement
  direction: 'downstream' | 'upstream'
  viaFuncId: string
  viaFuncTitle: string
  activityId: string
  activityName: string
  edgeKind: 'control' | 'flow'
  itemLabel: string | null
  guard: string | null
}

export type ActivityImpactRole = 'direct' | 'upstream' | 'downstream'

/**
 * Pruned 1-hop Activity Flow subgraph retaining direct FUNC nodes, their 1-hop
 * upstream/downstream FUNC neighbors, and intermediate control nodes along those paths.
 */
export interface ActivityImpactSubgraph {
  activity: IRActivityFlow
  nodes: IRActivityNode[]
  edges: IRActivityEdge[]
  nodeRoles: Record<string, ActivityImpactRole>
  directCount: number
  indirectCount: number
}

/**
 * Unified result structure produced by both Git-diff and What-If change impact exploration.
 */
export interface ImpactReport {
  mode: ImpactMode
  changedFiles: string[]
  fileStatuses: Record<string, ChangedFileStatus>
  matchedModelFiles: string[]
  unmappedFiles: string[]
  branches: ImpactedComponentBranch[]
  unassignedFunctions: ImpactedFunctionNode[]
  orphanRequirements: ImpactedRequirementNode[]
  indirectComponents: IndirectComponentImpact[]
  indirectFunctions: IndirectFunctionImpact[]
  directFuncIds: string[]
  changedFuncIds: string[]
  changedReqIds: string[]
  changedTestIds: string[]
  neighborhoodEdges: IRConnectionEdge[]
  affectedBehaviors: IRBehaviorMachine[]
  affectedActivities: IRActivityFlow[]
  affectedUseCases: IRUseCase[]
  affectedActors: IRActor[]
  affectedDecisions: IRDesignDecision[]
  affectedTestCases: IRTestCase[]
  affectedTestFiles: string[]
  counts: {
    components: number
    functions: number
    requirements: number
    testCases: number
    indirectComponents: number
    indirectFunctions: number
    useCases: number
    actors: number
    unmappedFiles: number
  }
}

interface ImpactSeedParams {
  mode: ImpactMode
  changedFiles: string[]
  fileStatuses: Record<string, ChangedFileStatus>
  matchedModelFiles: string[]
  unmappedFiles: string[]
  seedComponentIds: Set<string>
  seedFuncIds: Set<string>
  seedReqIds: Set<string>
  seedUcIds: Set<string>
  seedTestIds: Set<string>
  seedDecisionIds: Set<string>
  changedFuncIds: Set<string>
  changedReqIds: Set<string>
  changedTestIds: Set<string>
  matchedFilesByFunc: Map<string, string[]>
  matchedFilesByReq: Map<string, string[]>
}

function normalizePath(filePath: string): string {
  return filePath.replace(/\\/g, '/').replace(/^\.\//, '').replace(/^\/+/, '')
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

function buildRequirementNode(
  req: IRRequirement,
  reqById: Map<string, IRRequirement>,
  testById: Map<string, IRTestCase>,
  matchedFilesByReq: Map<string, string[]>,
): ImpactedRequirementNode {
  const testCases = req.test_case_ids
    .map((tid) => testById.get(tid))
    .filter((tc): tc is IRTestCase => Boolean(tc))
  return {
    requirement: req,
    ancestors: collectAncestors(req, reqById),
    testCases,
    matchedFiles: matchedFilesByReq.get(req.req_id) ?? [],
  }
}

function buildImpactReport(ir: CommonIR, seed: ImpactSeedParams): ImpactReport {
  const { architecture } = buildFallbackArchitecture(ir)
  const partById = new Map<string, IRPartNode>(architecture.nodes.map((n) => [n.id, n]))
  const funcById = new Map<string, IRFunctionElement>(ir.functions.map((f) => [f.func_id, f]))
  const reqById = new Map<string, IRRequirement>(ir.requirements.map((r) => [r.req_id, r]))
  const testById = new Map<string, IRTestCase>(ir.test_cases.map((tc) => [tc.test_id, tc]))

  const directComponentIds = new Set<string>(seed.seedComponentIds)
  const directFuncIds = new Set<string>(seed.seedFuncIds)
  const directReqIds = new Set<string>(seed.seedReqIds)
  const allTestIds = new Set<string>(seed.seedTestIds)

  // Connect impacted functions to their owning components and allocated requirements.
  for (const funcId of directFuncIds) {
    const fn = funcById.get(funcId)
    if (!fn) {
      continue
    }
    if (fn.owner_component_id && partById.has(fn.owner_component_id)) {
      directComponentIds.add(fn.owner_component_id)
    }
    for (const reqId of fn.allocated_req_ids) {
      if (reqById.has(reqId)) {
        directReqIds.add(reqId)
      }
    }
  }

  // Collect all test cases linked to impacted requirements.
  for (const reqId of directReqIds) {
    const req = reqById.get(reqId)
    if (!req) {
      continue
    }
    for (const tid of req.test_case_ids) {
      if (testById.has(tid)) {
        allTestIds.add(tid)
      }
    }
  }

  const funcNodesByComponent = new Map<string, ImpactedFunctionNode[]>()
  const unassignedFunctions: ImpactedFunctionNode[] = []
  const coveredReqIds = new Set<string>()

  const sortedFuncIds = Array.from(directFuncIds).sort()
  for (const funcId of sortedFuncIds) {
    const fn = funcById.get(funcId)
    if (!fn) {
      continue
    }
    const reqNodes: ImpactedRequirementNode[] = []
    for (const reqId of fn.allocated_req_ids) {
      if (!directReqIds.has(reqId)) {
        continue
      }
      const req = reqById.get(reqId)
      if (!req) {
        continue
      }
      coveredReqIds.add(reqId)
      reqNodes.push(buildRequirementNode(req, reqById, testById, seed.matchedFilesByReq))
    }

    const fnNode: ImpactedFunctionNode = {
      func: fn,
      matchedFiles: seed.matchedFilesByFunc.get(funcId) ?? [],
      requirements: reqNodes,
    }
    if (fn.owner_component_id && directComponentIds.has(fn.owner_component_id)) {
      const list = funcNodesByComponent.get(fn.owner_component_id) ?? []
      list.push(fnNode)
      funcNodesByComponent.set(fn.owner_component_id, list)
    } else {
      unassignedFunctions.push(fnNode)
    }
  }

  const branches: ImpactedComponentBranch[] = []
  const sortedComponentIds = Array.from(directComponentIds).sort((a, b) => {
    const nameA = partById.get(a)?.name ?? a
    const nameB = partById.get(b)?.name ?? b
    return nameA.localeCompare(nameB)
  })

  for (const compId of sortedComponentIds) {
    const comp = partById.get(compId)
    if (!comp) {
      continue
    }
    const directSatisfiedRequirements: ImpactedRequirementNode[] = []
    for (const reqId of comp.allocated_req_ids) {
      if (!directReqIds.has(reqId) || coveredReqIds.has(reqId)) {
        continue
      }
      const req = reqById.get(reqId)
      if (!req) {
        continue
      }
      coveredReqIds.add(reqId)
      directSatisfiedRequirements.push(
        buildRequirementNode(req, reqById, testById, seed.matchedFilesByReq),
      )
    }

    branches.push({
      component: comp,
      functions: funcNodesByComponent.get(compId) ?? [],
      directSatisfiedRequirements,
    })
  }

  // Remaining impacted requirements not reached through a component/function (e.g. W2 or changed tests).
  const orphanRequirements: ImpactedRequirementNode[] = []
  for (const reqId of Array.from(directReqIds).sort()) {
    if (coveredReqIds.has(reqId)) {
      continue
    }
    const req = reqById.get(reqId)
    if (req) {
      orphanRequirements.push(buildRequirementNode(req, reqById, testById, seed.matchedFilesByReq))
    }
  }

  // Traverse 1-hop architecture connections to detect indirect neighbor component impacts.
  const indirectComponents: IndirectComponentImpact[] = []
  const neighborhoodEdges: IRConnectionEdge[] = []
  const seenIndirect = new Set<string>()
  for (const conn of architecture.connections) {
    const fromDirect = directComponentIds.has(conn.from_node_id)
    const toDirect = directComponentIds.has(conn.to_node_id)

    if (
      (fromDirect || toDirect) &&
      partById.has(conn.from_node_id) &&
      partById.has(conn.to_node_id)
    ) {
      neighborhoodEdges.push(conn)
    }

    if (fromDirect && !toDirect) {
      const neighbor = partById.get(conn.to_node_id)
      const via = partById.get(conn.from_node_id)
      const dedupeKey = `${conn.to_node_id}:downstream:${conn.from_node_id}`
      if (neighbor && via && !seenIndirect.has(dedupeKey)) {
        seenIndirect.add(dedupeKey)
        indirectComponents.push({
          component: neighbor,
          direction: 'downstream',
          viaComponentId: via.id,
          viaComponentName: via.name,
          connectionLabel: conn.label,
        })
      }
    } else if (toDirect && !fromDirect) {
      const neighbor = partById.get(conn.from_node_id)
      const via = partById.get(conn.to_node_id)
      const dedupeKey = `${conn.from_node_id}:upstream:${conn.to_node_id}`
      if (neighbor && via && !seenIndirect.has(dedupeKey)) {
        seenIndirect.add(dedupeKey)
        indirectComponents.push({
          component: neighbor,
          direction: 'upstream',
          viaComponentId: via.id,
          viaComponentName: via.name,
          connectionLabel: conn.label,
        })
      }
    }
  }

  const affectedBehaviors = ir.behaviors.filter(
    (beh) => beh.owner_component_id !== null && directComponentIds.has(beh.owner_component_id),
  )

  // Traverse Activity Flows from directly impacted functions through control nodes to find
  // 1-hop upstream and downstream indirectly impacted functions.
  const affectedActivities: IRActivityFlow[] = []
  const indirectFunctions: IndirectFunctionImpact[] = []
  const seenIndirectFuncs = new Set<string>()

  const traverseActivityDirection = (
    activity: IRActivityFlow,
    nodeById: Map<string, IRActivityNode>,
    adjacency: Map<string, { nextId: string; edge: IRActivityEdge }[]>,
    startNode: IRActivityNode,
    viaFunc: IRFunctionElement,
    direction: 'downstream' | 'upstream',
  ) => {
    const queue: {
      nodeId: string
      edgeKind: 'control' | 'flow'
      itemLabel: string | null
      guard: string | null
    }[] = (adjacency.get(startNode.id) ?? []).map(({ nextId, edge }) => ({
      nodeId: nextId,
      edgeKind: edge.edge_kind,
      itemLabel: edge.item_label,
      guard: edge.guard,
    }))
    const visited = new Set<string>([startNode.id])

    while (queue.length > 0) {
      const curr = queue.shift()!
      if (visited.has(curr.nodeId)) {
        continue
      }
      visited.add(curr.nodeId)

      const nextNode = nodeById.get(curr.nodeId)
      if (!nextNode) {
        continue
      }

      // If we hit a node backed by a FUNC, stop expanding past it so results stay 1-hop.
      if (nextNode.func_id) {
        if (!directFuncIds.has(nextNode.func_id)) {
          const neighborFunc = funcById.get(nextNode.func_id)
          if (neighborFunc) {
            const dedupeKey = `${neighborFunc.func_id}:${direction}:${viaFunc.func_id}:${activity.id}:${curr.itemLabel ?? ''}:${curr.guard ?? ''}`
            if (!seenIndirectFuncs.has(dedupeKey)) {
              seenIndirectFuncs.add(dedupeKey)
              indirectFunctions.push({
                func: neighborFunc,
                direction,
                viaFuncId: viaFunc.func_id,
                viaFuncTitle: viaFunc.title,
                activityId: activity.id,
                activityName: activity.name,
                edgeKind: curr.edgeKind,
                itemLabel: curr.itemLabel,
                guard: curr.guard,
              })
            }
          }
        }
        continue
      }

      // Transparently cross non-FUNC control nodes (decision/merge/fork/join) and untagged steps.
      if (
        nextNode.node_kind === 'decision' ||
        nextNode.node_kind === 'merge' ||
        nextNode.node_kind === 'fork' ||
        nextNode.node_kind === 'join'
      ) {
        for (const step of adjacency.get(nextNode.id) ?? []) {
          if (!visited.has(step.nextId)) {
            queue.push({
              nodeId: step.nextId,
              edgeKind:
                curr.edgeKind === 'flow' || step.edge.edge_kind === 'flow' ? 'flow' : 'control',
              itemLabel: curr.itemLabel ?? step.edge.item_label,
              guard: curr.guard ?? step.edge.guard,
            })
          }
        }
      }
    }
  }

  for (const activity of ir.activities) {
    const matchingStartNodes = activity.nodes.filter(
      (n) => n.func_id !== null && directFuncIds.has(n.func_id),
    )
    if (matchingStartNodes.length === 0) {
      continue
    }
    affectedActivities.push(activity)

    const nodeById = new Map<string, IRActivityNode>(activity.nodes.map((n) => [n.id, n]))
    const outgoing = new Map<string, { nextId: string; edge: IRActivityEdge }[]>()
    const incoming = new Map<string, { nextId: string; edge: IRActivityEdge }[]>()
    for (const edge of activity.edges) {
      const outList = outgoing.get(edge.from_node_id) ?? []
      outList.push({ nextId: edge.to_node_id, edge })
      outgoing.set(edge.from_node_id, outList)

      const inList = incoming.get(edge.to_node_id) ?? []
      inList.push({ nextId: edge.from_node_id, edge })
      incoming.set(edge.to_node_id, inList)
    }

    for (const startNode of matchingStartNodes) {
      const viaFunc = startNode.func_id ? funcById.get(startNode.func_id) : undefined
      if (!viaFunc) {
        continue
      }
      traverseActivityDirection(activity, nodeById, outgoing, startNode, viaFunc, 'downstream')
      traverseActivityDirection(activity, nodeById, incoming, startNode, viaFunc, 'upstream')
    }
  }

  indirectFunctions.sort(
    (a, b) =>
      a.direction.localeCompare(b.direction) ||
      a.func.func_id.localeCompare(b.func.func_id) ||
      a.activityName.localeCompare(b.activityName),
  )

  // Surface directly modified ADRs plus accepted ADRs governing impacted requirements/functions/use cases.
  const affectedDecisions = ir.decisions
    .filter(
      (dec) =>
        seed.seedDecisionIds.has(dec.adr_id) ||
        (dec.status === 'accepted' &&
          (dec.linked_req_ids.some((rid) => directReqIds.has(rid)) ||
            dec.linked_func_ids.some((fid) => directFuncIds.has(fid)) ||
            dec.linked_uc_ids.some((ucid) => seed.seedUcIds.has(ucid)))),
    )
    .slice()
    .sort((a, b) => a.adr_id.localeCompare(b.adr_id))

  // Reverse-lookup affected UseCases and Actors (including ancestor reqs & transitive includes).
  const directReqAndAncestors = new Set<string>(directReqIds)
  for (const rid of directReqIds) {
    const reqObj = reqById.get(rid)
    if (reqObj) {
      for (const anc of collectAncestors(reqObj, reqById)) {
        directReqAndAncestors.add(anc.req_id)
      }
    }
  }
  const affectedActivityIds = new Set<string>(affectedActivities.map((act) => act.id))
  const affectedUcIds = new Set<string>(seed.seedUcIds)
  for (const uc of ir.use_cases) {
    if (
      uc.allocated_req_ids.some((rid) => directReqAndAncestors.has(rid)) ||
      uc.activity_ids.some((aid) => affectedActivityIds.has(aid))
    ) {
      affectedUcIds.add(uc.uc_id)
    }
  }
  let expandedUc = true
  while (expandedUc) {
    expandedUc = false
    for (const uc of ir.use_cases) {
      if (affectedUcIds.has(uc.uc_id)) {
        continue
      }
      if (uc.included_uc_ids.some((incId) => affectedUcIds.has(incId))) {
        affectedUcIds.add(uc.uc_id)
        expandedUc = true
      }
    }
  }
  const affectedUseCases = ir.use_cases
    .filter((uc) => affectedUcIds.has(uc.uc_id))
    .slice()
    .sort((a, b) => a.uc_id.localeCompare(b.uc_id))
  const affectedActorIdSet = new Set<string>()
  for (const uc of affectedUseCases) {
    for (const aid of uc.actor_ids) {
      affectedActorIdSet.add(aid)
    }
  }
  const affectedActors = ir.actors
    .filter((actor) => affectedActorIdSet.has(actor.id))
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id))

  const affectedTestCases = Array.from(allTestIds)
    .map((tid) => testById.get(tid))
    .filter((tc): tc is IRTestCase => Boolean(tc))
    .sort(
      (a, b) =>
        a.file.localeCompare(b.file) || a.line - b.line || a.test_id.localeCompare(b.test_id),
    )

  const affectedTestFiles = Array.from(new Set(affectedTestCases.map((tc) => tc.file))).sort()

  return {
    mode: seed.mode,
    changedFiles: seed.changedFiles,
    fileStatuses: seed.fileStatuses,
    matchedModelFiles: seed.matchedModelFiles,
    unmappedFiles: seed.unmappedFiles,
    branches,
    unassignedFunctions,
    orphanRequirements,
    indirectComponents,
    indirectFunctions,
    directFuncIds: Array.from(directFuncIds).sort(),
    changedFuncIds: Array.from(seed.changedFuncIds).sort(),
    changedReqIds: Array.from(seed.changedReqIds).sort(),
    changedTestIds: Array.from(seed.changedTestIds).sort(),
    neighborhoodEdges,
    affectedBehaviors,
    affectedActivities,
    affectedUseCases,
    affectedActors,
    affectedDecisions,
    affectedTestCases,
    affectedTestFiles,
    counts: {
      components: branches.length,
      functions: directFuncIds.size,
      requirements: directReqIds.size,
      testCases: affectedTestCases.length,
      indirectComponents: new Set(indirectComponents.map((ic) => ic.component.id)).size,
      indirectFunctions: new Set(indirectFunctions.map((fn) => fn.func.func_id)).size,
      useCases: affectedUseCases.length,
      actors: affectedActors.length,
      unmappedFiles: seed.unmappedFiles.length,
    },
  }
}

/**
 * Extract the pruned 1-hop impact subgraph from an Activity Flow.
 * Keeps directly impacted FUNC nodes, 1-hop upstream/downstream FUNC neighbors across
 * control nodes (decision/merge/fork/join), and only the control nodes and edges along
 * those connecting paths. Dead-end branches (start/end, untagged actions) are pruned.
 */
export function buildActivityImpactSubgraph(
  activity: IRActivityFlow,
  directFuncIds: ReadonlySet<string>,
): ActivityImpactSubgraph | null {
  const directNodes = activity.nodes.filter(
    (n) => n.func_id !== null && directFuncIds.has(n.func_id),
  )
  if (directNodes.length === 0) {
    return null
  }

  const keptNodeIds = new Set<string>(directNodes.map((n) => n.id))
  const nodeRoles: Record<string, ActivityImpactRole> = {}
  for (const node of directNodes) {
    nodeRoles[node.id] = 'direct'
  }

  const nodeById = new Map<string, IRActivityNode>(activity.nodes.map((n) => [n.id, n]))
  const outgoing = new Map<string, string[]>()
  const incoming = new Map<string, string[]>()
  for (const edge of activity.edges) {
    const outList = outgoing.get(edge.from_node_id) ?? []
    outList.push(edge.to_node_id)
    outgoing.set(edge.from_node_id, outList)

    const inList = incoming.get(edge.to_node_id) ?? []
    inList.push(edge.from_node_id)
    incoming.set(edge.to_node_id, inList)
  }

  const traverse = (
    startNode: IRActivityNode,
    adjacency: Map<string, string[]>,
    direction: 'upstream' | 'downstream',
  ) => {
    const queue: { nodeId: string; pathControlIds: string[] }[] = (
      adjacency.get(startNode.id) ?? []
    ).map((nextId) => ({ nodeId: nextId, pathControlIds: [] }))
    const visited = new Set<string>([startNode.id])

    while (queue.length > 0) {
      const curr = queue.shift()!
      if (visited.has(curr.nodeId)) {
        continue
      }
      visited.add(curr.nodeId)

      const nextNode = nodeById.get(curr.nodeId)
      if (!nextNode) {
        continue
      }

      if (nextNode.func_id !== null) {
        keptNodeIds.add(nextNode.id)
        for (const ctrlId of curr.pathControlIds) {
          keptNodeIds.add(ctrlId)
        }
        const existing = nodeRoles[nextNode.id]
        if (existing !== 'direct' && existing !== 'downstream') {
          nodeRoles[nextNode.id] = direction
        }
        // Stop at the first FUNC-backed neighbor to preserve strict 1-hop scope.
        continue
      }

      if (
        nextNode.node_kind === 'decision' ||
        nextNode.node_kind === 'merge' ||
        nextNode.node_kind === 'fork' ||
        nextNode.node_kind === 'join'
      ) {
        const nextPath = [...curr.pathControlIds, nextNode.id]
        for (const neighborId of adjacency.get(nextNode.id) ?? []) {
          if (!visited.has(neighborId)) {
            queue.push({ nodeId: neighborId, pathControlIds: nextPath })
          }
        }
      }
    }
  }

  for (const startNode of directNodes) {
    traverse(startNode, outgoing, 'downstream')
    traverse(startNode, incoming, 'upstream')
  }

  const nodes = activity.nodes.filter((n) => keptNodeIds.has(n.id))
  const edges = activity.edges.filter(
    (e) => keptNodeIds.has(e.from_node_id) && keptNodeIds.has(e.to_node_id),
  )

  let directCount = 0
  let indirectCount = 0
  for (const role of Object.values(nodeRoles)) {
    if (role === 'direct') {
      directCount += 1
    } else {
      indirectCount += 1
    }
  }

  return {
    activity,
    nodes,
    edges,
    nodeRoles,
    directCount,
    indirectCount,
  }
}

/**
 * Analyzes change impact starting from provenance.git_changed_files.
 */
// @func FUNC-UI-0003
export function analyzeGitImpact(ir: CommonIR): ImpactReport {
  const modelFiles = new Set(ir.toolchain.model_files.map(normalizePath))
  const funcById = new Map<string, IRFunctionElement>(ir.functions.map((f) => [f.func_id, f]))
  const funcsByFile = new Map<string, IRFunctionElement[]>()
  for (const fn of ir.functions) {
    for (const link of fn.impl_links) {
      const norm = normalizePath(link.file)
      const bucket = funcsByFile.get(norm) ?? []
      if (!bucket.some((item) => item.func_id === fn.func_id)) {
        bucket.push(fn)
      }
      funcsByFile.set(norm, bucket)
    }
  }

  // Match backend impact_analyzer.py by including transitively attributed helper files.
  const fileFuncMap = ir.code_attribution?.file_func_map
  if (fileFuncMap) {
    for (const [rawFile, funcIds] of Object.entries(fileFuncMap)) {
      if (!Array.isArray(funcIds)) {
        continue
      }
      const norm = normalizePath(rawFile)
      const bucket = funcsByFile.get(norm) ?? []
      for (const fid of funcIds) {
        const fn = funcById.get(fid)
        if (fn && !bucket.some((item) => item.func_id === fn.func_id)) {
          bucket.push(fn)
        }
      }
      funcsByFile.set(norm, bucket)
    }
  }

  const testsByFile = new Map<string, IRTestCase[]>()
  for (const tc of ir.test_cases) {
    const norm = normalizePath(tc.file)
    const bucket = testsByFile.get(norm) ?? []
    bucket.push(tc)
    testsByFile.set(norm, bucket)
  }

  const decisionsByFile = new Map<string, IRDesignDecision[]>()
  for (const dec of ir.decisions) {
    const norm = normalizePath(dec.file)
    const bucket = decisionsByFile.get(norm) ?? []
    bucket.push(dec)
    decisionsByFile.set(norm, bucket)
  }

  const reqIdsByAttachmentFile = new Map<string, string[]>()
  for (const req of ir.requirements) {
    for (const att of req.attachments ?? []) {
      const norm = normalizePath(att.path)
      const bucket = reqIdsByAttachmentFile.get(norm) ?? []
      if (!bucket.includes(req.req_id)) {
        bucket.push(req.req_id)
      }
      reqIdsByAttachmentFile.set(norm, bucket)
    }
  }

  const changedFiles = ir.provenance.git_changed_files.map(normalizePath)
  const fileStatuses: Record<string, ChangedFileStatus> = {}
  const matchedModelFiles: string[] = []
  const unmappedFiles: string[] = []
  const seedFuncIds = new Set<string>()
  const seedReqIds = new Set<string>()
  const seedUcIds = new Set<string>()
  const seedTestIds = new Set<string>()
  const seedDecisionIds = new Set<string>()
  const changedFuncIds = new Set<string>()
  const changedReqIds = new Set<string>()
  const changedTestIds = new Set<string>()
  const matchedFilesByFunc = new Map<string, string[]>()
  const matchedFilesByReq = new Map<string, string[]>()

  for (const changed of changedFiles) {
    let matched = false
    const isModel = modelFiles.has(changed)
    if (isModel) {
      matchedModelFiles.push(changed)
      matched = true
    }

    const matchingFuncs = funcsByFile.get(changed) ?? []
    const isImpl = matchingFuncs.length > 0
    if (isImpl) {
      matched = true
      for (const fn of matchingFuncs) {
        seedFuncIds.add(fn.func_id)
        changedFuncIds.add(fn.func_id)
        const files = matchedFilesByFunc.get(fn.func_id) ?? []
        if (!files.includes(changed)) {
          files.push(changed)
        }
        matchedFilesByFunc.set(fn.func_id, files)
      }
    }

    const matchingTests = testsByFile.get(changed) ?? []
    const isTest = matchingTests.length > 0
    if (isTest) {
      matched = true
      for (const tc of matchingTests) {
        seedTestIds.add(tc.test_id)
        changedTestIds.add(tc.test_id)
        for (const reqId of tc.req_ids) {
          seedReqIds.add(reqId)
        }
      }
    }

    const matchingDecisions = decisionsByFile.get(changed) ?? []
    const isDecision = matchingDecisions.length > 0
    if (isDecision) {
      matched = true
      for (const dec of matchingDecisions) {
        seedDecisionIds.add(dec.adr_id)
        for (const rid of dec.linked_req_ids) {
          seedReqIds.add(rid)
          changedReqIds.add(rid)
          const reqFiles = matchedFilesByReq.get(rid) ?? []
          if (!reqFiles.includes(changed)) {
            reqFiles.push(changed)
          }
          matchedFilesByReq.set(rid, reqFiles)
        }
        for (const fid of dec.linked_func_ids) {
          seedFuncIds.add(fid)
          changedFuncIds.add(fid)
          const fnFiles = matchedFilesByFunc.get(fid) ?? []
          if (!fnFiles.includes(changed)) {
            fnFiles.push(changed)
          }
          matchedFilesByFunc.set(fid, fnFiles)
        }
        for (const ucid of dec.linked_uc_ids) {
          seedUcIds.add(ucid)
        }
      }
    }

    const matchingAttachments = reqIdsByAttachmentFile.get(changed) ?? []
    const isAttachment = matchingAttachments.length > 0
    if (isAttachment) {
      matched = true
      for (const rid of matchingAttachments) {
        seedReqIds.add(rid)
        changedReqIds.add(rid)
        const reqFiles = matchedFilesByReq.get(rid) ?? []
        if (!reqFiles.includes(changed)) {
          reqFiles.push(changed)
        }
        matchedFilesByReq.set(rid, reqFiles)
      }
    }

    if (isModel) {
      fileStatuses[changed] = 'model'
    } else if (isDecision) {
      fileStatuses[changed] = 'decision'
    } else if (isAttachment) {
      fileStatuses[changed] = 'attachment'
    } else if (isImpl) {
      fileStatuses[changed] = 'impl'
    } else if (isTest) {
      fileStatuses[changed] = 'test'
    } else {
      fileStatuses[changed] = 'unmapped'
    }

    if (!matched) {
      unmappedFiles.push(changed)
    }
  }

  return buildImpactReport(ir, {
    mode: 'git',
    changedFiles,
    fileStatuses,
    matchedModelFiles,
    unmappedFiles,
    seedComponentIds: new Set<string>(),
    seedFuncIds,
    seedReqIds,
    seedUcIds,
    seedTestIds,
    seedDecisionIds,
    changedFuncIds,
    changedReqIds,
    changedTestIds,
    matchedFilesByFunc,
    matchedFilesByReq,
  })
}

/**
 * Simulates change impact (What-If) starting from a chosen Component, Feature, or Requirement.
 */
// @func FUNC-UI-0003
export function analyzeTargetImpact(ir: CommonIR, target: WhatIfTarget): ImpactReport {
  const { architecture } = buildFallbackArchitecture(ir)
  const partById = new Map<string, IRPartNode>(architecture.nodes.map((n) => [n.id, n]))
  const funcById = new Map<string, IRFunctionElement>(ir.functions.map((f) => [f.func_id, f]))
  const reqById = new Map<string, IRRequirement>(ir.requirements.map((r) => [r.req_id, r]))

  const seedComponentIds = new Set<string>()
  const seedFuncIds = new Set<string>()
  const seedReqIds = new Set<string>()
  const seedUcIds = new Set<string>()
  const seedTestIds = new Set<string>()
  const seedDecisionIds = new Set<string>()

  const expandReqIdIntoSeeds = (reqId: string) => {
    const stack = [reqId]
    const visited = new Set<string>()
    while (stack.length > 0) {
      const currId = stack.pop()!
      if (visited.has(currId)) {
        continue
      }
      visited.add(currId)
      const req = reqById.get(currId)
      if (!req) {
        continue
      }
      if (req.is_leaf || req.children_req_ids.length === 0) {
        seedReqIds.add(req.req_id)
        for (const fid of req.allocated_functions) {
          if (funcById.has(fid)) {
            seedFuncIds.add(fid)
          }
        }
        for (const tid of req.test_case_ids) {
          seedTestIds.add(tid)
        }
      } else {
        for (const childId of req.children_req_ids) {
          stack.push(childId)
        }
      }
    }
  }

  if (target.kind === 'component') {
    const part = partById.get(target.id)
    if (part) {
      seedComponentIds.add(part.id)
      for (const fid of part.owned_func_ids) {
        if (funcById.has(fid)) {
          seedFuncIds.add(fid)
        }
      }
      for (const rid of part.allocated_req_ids) {
        if (reqById.has(rid)) {
          seedReqIds.add(rid)
        }
      }
    }
  } else if (target.kind === 'feature') {
    const fn = funcById.get(target.id)
    if (fn) {
      seedFuncIds.add(fn.func_id)
    }
  } else if (target.kind === 'requirement') {
    expandReqIdIntoSeeds(target.id)
  } else if (target.kind === 'use_case') {
    const ucById = new Map<string, IRUseCase>(ir.use_cases.map((u) => [u.uc_id, u]))
    const activityById = new Map<string, IRActivityFlow>(ir.activities.map((a) => [a.id, a]))
    const stack = [target.id]
    const visited = new Set<string>()
    while (stack.length > 0) {
      const currUcId = stack.pop()!
      if (visited.has(currUcId)) {
        continue
      }
      visited.add(currUcId)
      const uc = ucById.get(currUcId)
      if (!uc) {
        continue
      }
      seedUcIds.add(uc.uc_id)
      for (const rid of uc.allocated_req_ids) {
        expandReqIdIntoSeeds(rid)
      }
      for (const actId of uc.activity_ids) {
        const act = activityById.get(actId)
        if (act) {
          for (const node of act.nodes) {
            if (node.func_id && funcById.has(node.func_id)) {
              seedFuncIds.add(node.func_id)
            }
          }
        }
      }
      for (const adrId of uc.decision_ids) {
        seedDecisionIds.add(adrId)
      }
      for (const incId of uc.included_uc_ids) {
        stack.push(incId)
      }
    }
  }

  return buildImpactReport(ir, {
    mode: 'whatif',
    changedFiles: [],
    fileStatuses: {},
    matchedModelFiles: [],
    unmappedFiles: [],
    seedComponentIds,
    seedFuncIds,
    seedReqIds,
    seedUcIds,
    seedTestIds,
    seedDecisionIds,
    changedFuncIds: new Set<string>(),
    changedReqIds: new Set<string>(),
    changedTestIds: new Set<string>(),
    matchedFilesByFunc: new Map<string, string[]>(),
    matchedFilesByReq: new Map<string, string[]>(),
  })
}
