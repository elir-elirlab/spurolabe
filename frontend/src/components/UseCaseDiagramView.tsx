import { useCallback, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from 'react'
import {
  Background,
  Controls,
  MarkerType,
  Panel,
  ReactFlow,
  type Edge,
  type NodeTypes,
  type OnNodeDrag,
  type OnNodesChange,
  type XYPosition,
} from '@xyflow/react'
import { t, type Locale, type MessageKey } from '../i18n'
import type { CommonIR, IRActivityFlow, IRActor, IRRequirement, IRUseCase } from '../types/ir'
import type { Selection } from '../types/selection'
import { STATUS_COLORS } from '../utils/irFormat'
import {
  clearLayoutOverrides,
  loadLayoutOverrides,
  saveLayoutOverrides,
} from '../utils/layoutStorage'
import type { Theme } from '../utils/theme'
import { DiagramPicker, type DiagramPickerOption } from './DiagramPicker'
import { UseCaseInteractionContext, type UseCaseInteractionContextValue } from './overviewContext'
import {
  ActorFlowNode,
  SystemBoundaryNode,
  UseCaseActivityFlowNode,
  UseCaseFlowNode,
  UseCaseReqFlowNode,
  type UseCaseDiagramNode,
} from './UseCaseFlowNode'

const useCaseNodeTypes: NodeTypes = {
  actorNode: ActorFlowNode,
  useCaseNode: UseCaseFlowNode,
  systemBoundary: SystemBoundaryNode,
  ucReqNode: UseCaseReqFlowNode,
  ucActivityNode: UseCaseActivityFlowNode,
}

const SYSTEM_BOUNDARY_ID = '__system_boundary__'

const ACTOR_COL_X = 24
const ACTOR_NODE_WIDTH = 152
const ACTOR_NODE_HEIGHT = 96
const ACTOR_GAP_Y = 22

const BOUNDARY_X = ACTOR_COL_X + ACTOR_NODE_WIDTH + 60
const BOUNDARY_PAD_X = 28
const BOUNDARY_PAD_TOP = 46
const BOUNDARY_PAD_BOTTOM = 26

const PRIMARY_UC_WIDTH = 296
const PRIMARY_UC_HEIGHT_BASE = 96
const PRIMARY_UC_HEIGHT_WITH_OBJ = 148
const INCLUDED_UC_HEIGHT = 86
const INCLUDE_GAP_Y = 42

const RIGHT_COL_GAP_X = 76
const RIGHT_NODE_WIDTH = 248
const RIGHT_REQ_HEIGHT = 68
const RIGHT_ACT_HEIGHT = 66
const RIGHT_GAP_Y = 14

interface BaseUseCaseLayout {
  defaultNodes: UseCaseDiagramNode[]
  defaultPositions: Map<string, XYPosition>
}

/**
 * Fits the dashed System Boundary frame tightly around all UseCase nodes in the canvas.
 * Returns the original array reference when coordinates/size are unchanged to avoid render loops.
 */
function fitSystemBoundary(nodes: UseCaseDiagramNode[]): UseCaseDiagramNode[] {
  const boundaryIdx = nodes.findIndex((node) => node.id === SYSTEM_BOUNDARY_ID)
  if (boundaryIdx < 0) {
    return nodes
  }

  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  let foundUc = false

  for (const node of nodes) {
    if (node.type !== 'useCaseNode') {
      continue
    }
    foundUc = true
    const width = node.measured?.width ?? PRIMARY_UC_WIDTH
    const fallbackHeight = node.data.isPrimary
      ? node.data.useCase.objective
        ? PRIMARY_UC_HEIGHT_WITH_OBJ
        : PRIMARY_UC_HEIGHT_BASE
      : INCLUDED_UC_HEIGHT
    const height = node.measured?.height ?? fallbackHeight

    minX = Math.min(minX, node.position.x)
    minY = Math.min(minY, node.position.y)
    maxX = Math.max(maxX, node.position.x + width)
    maxY = Math.max(maxY, node.position.y + height)
  }

  if (!foundUc) {
    return nodes
  }

  const nextX = minX - BOUNDARY_PAD_X
  const nextY = minY - BOUNDARY_PAD_TOP
  const nextWidth = maxX - minX + BOUNDARY_PAD_X * 2
  const nextHeight = maxY - minY + BOUNDARY_PAD_TOP + BOUNDARY_PAD_BOTTOM

  const boundary = nodes[boundaryIdx]
  if (
    boundary.position.x === nextX &&
    boundary.position.y === nextY &&
    boundary.style?.width === nextWidth &&
    boundary.style?.height === nextHeight
  ) {
    return nodes
  }

  const nextNodes = nodes.slice()
  nextNodes[boundaryIdx] = {
    ...boundary,
    position: { x: nextX, y: nextY },
    style: { ...boundary.style, width: nextWidth, height: nextHeight },
  }
  return nextNodes
}

/**
 * Builds the default 3-column layout centered around the single focused UseCase:
 * [Left: Actors] --> [Center: System Boundary (Primary UC + Included UCs)] --> [Right: Reqs & Flows]
 */
function buildBaseUseCaseLayout(
  activeUseCase: IRUseCase,
  activeActors: IRActor[],
  includedUcs: IRUseCase[],
  linkedReqs: IRRequirement[],
  linkedActivities: IRActivityFlow[],
  subjectLabel: string,
): BaseUseCaseLayout {
  const primaryHeight = activeUseCase.objective
    ? PRIMARY_UC_HEIGHT_WITH_OBJ
    : PRIMARY_UC_HEIGHT_BASE
  const includedTotalHeight =
    includedUcs.length > 0
      ? INCLUDE_GAP_Y +
        includedUcs.length * INCLUDED_UC_HEIGHT +
        Math.max(0, includedUcs.length - 1) * 18
      : 0

  const boundaryWidth = BOUNDARY_PAD_X * 2 + PRIMARY_UC_WIDTH
  const boundaryHeight =
    BOUNDARY_PAD_TOP + primaryHeight + includedTotalHeight + BOUNDARY_PAD_BOTTOM

  const actorsTotalHeight =
    activeActors.length * ACTOR_NODE_HEIGHT + Math.max(0, activeActors.length - 1) * ACTOR_GAP_Y

  const rightItemsCount = linkedReqs.length + linkedActivities.length
  const rightTotalHeight =
    linkedReqs.length * RIGHT_REQ_HEIGHT +
    linkedActivities.length * RIGHT_ACT_HEIGHT +
    Math.max(0, rightItemsCount - 1) * RIGHT_GAP_Y

  const canvasCenterY =
    Math.max(boundaryHeight, actorsTotalHeight, rightTotalHeight, PRIMARY_UC_HEIGHT_WITH_OBJ) / 2
  const boundaryY = canvasCenterY - boundaryHeight / 2
  const primaryUcX = BOUNDARY_X + BOUNDARY_PAD_X
  const primaryUcY = boundaryY + BOUNDARY_PAD_TOP
  const actorStartY = canvasCenterY - actorsTotalHeight / 2
  const rightX = BOUNDARY_X + boundaryWidth + RIGHT_COL_GAP_X
  const rightStartY = canvasCenterY - rightTotalHeight / 2

  const defaultPositions = new Map<string, XYPosition>()
  const primaryNodeId = `uc:${activeUseCase.uc_id}`
  defaultPositions.set(primaryNodeId, { x: primaryUcX, y: primaryUcY })

  const defaultNodes: UseCaseDiagramNode[] = [
    {
      id: SYSTEM_BOUNDARY_ID,
      type: 'systemBoundary',
      position: { x: BOUNDARY_X, y: boundaryY },
      style: { width: boundaryWidth, height: boundaryHeight, pointerEvents: 'none' },
      selectable: false,
      draggable: false,
      focusable: false,
      zIndex: -1,
      data: { label: subjectLabel },
    },
    {
      id: primaryNodeId,
      type: 'useCaseNode',
      position: { x: primaryUcX, y: primaryUcY },
      style: { width: PRIMARY_UC_WIDTH },
      data: {
        useCase: activeUseCase,
        isPrimary: true,
      },
    },
  ]

  activeActors.forEach((actor, idx) => {
    const actorNodeId = `actor:${actor.id}`
    const position = { x: ACTOR_COL_X, y: actorStartY + idx * (ACTOR_NODE_HEIGHT + ACTOR_GAP_Y) }
    defaultPositions.set(actorNodeId, position)
    defaultNodes.push({
      id: actorNodeId,
      type: 'actorNode',
      position,
      data: {
        actor,
        visibleUcCount: actor.use_case_ids.length,
      },
    })
  })

  let incY = primaryUcY + primaryHeight + INCLUDE_GAP_Y
  includedUcs.forEach((incUc) => {
    const incNodeId = `uc:${incUc.uc_id}`
    const position = { x: primaryUcX, y: incY }
    defaultPositions.set(incNodeId, position)
    defaultNodes.push({
      id: incNodeId,
      type: 'useCaseNode',
      position,
      style: { width: PRIMARY_UC_WIDTH },
      data: {
        useCase: incUc,
        isPrimary: false,
      },
    })
    incY += INCLUDED_UC_HEIGHT + 18
  })

  let currRightY = rightStartY
  linkedReqs.forEach((req) => {
    const reqNodeId = `req:${req.req_id}`
    const position = { x: rightX, y: currRightY }
    defaultPositions.set(reqNodeId, position)
    defaultNodes.push({
      id: reqNodeId,
      type: 'ucReqNode',
      position,
      style: { width: RIGHT_NODE_WIDTH },
      data: {
        requirement: req,
      },
    })
    currRightY += RIGHT_REQ_HEIGHT + RIGHT_GAP_Y
  })

  linkedActivities.forEach((act) => {
    const actNodeId = `act:${act.id}`
    const position = { x: rightX, y: currRightY }
    defaultPositions.set(actNodeId, position)
    defaultNodes.push({
      id: actNodeId,
      type: 'ucActivityNode',
      position,
      style: { width: RIGHT_NODE_WIDTH },
      data: {
        activity: act,
      },
    })
    currRightY += RIGHT_ACT_HEIGHT + RIGHT_GAP_Y
  })

  return { defaultNodes, defaultPositions }
}

interface UseCaseCanvasProps {
  workspaceRoot: string
  activeUseCase: IRUseCase
  activeActors: IRActor[]
  includedUcs: IRUseCase[]
  linkedReqs: IRRequirement[]
  linkedActivities: IRActivityFlow[]
  subjectLabel: string
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
  onFocusUseCase: (ucId: string) => void
}

/**
 * Controlled React Flow canvas for the focused UseCase with persistent drag positions and auto-fit boundary.
 */
function UseCaseCanvas({
  workspaceRoot,
  activeUseCase,
  activeActors,
  includedUcs,
  linkedReqs,
  linkedActivities,
  subjectLabel,
  locale,
  theme,
  selection,
  onSelect,
  onFocusUseCase,
}: UseCaseCanvasProps) {
  const storageKey = `${workspaceRoot}::uc::${activeUseCase.uc_id}`

  const baseLayout = useMemo(
    () =>
      buildBaseUseCaseLayout(
        activeUseCase,
        activeActors,
        includedUcs,
        linkedReqs,
        linkedActivities,
        subjectLabel,
      ),
    [activeActors, activeUseCase, includedUcs, linkedActivities, linkedReqs, subjectLabel],
  )

  const [initialOverrides] = useState<Record<string, XYPosition>>(() =>
    loadLayoutOverrides(storageKey),
  )
  // Cache latest persisted overrides in a ref (updated in callbacks only) to avoid drag-frame re-renders.
  const overridesRef = useRef<Record<string, XYPosition>>(initialOverrides)
  const [hasCustomLayout, setHasCustomLayout] = useState<boolean>(
    () => Object.keys(initialOverrides).length > 0,
  )

  const [nodes, setNodes] = useState<UseCaseDiagramNode[]>(() =>
    fitSystemBoundary(
      baseLayout.defaultNodes.map((node) => {
        if (node.id === SYSTEM_BOUNDARY_ID) {
          return node
        }
        const override = initialOverrides[node.id]
        return override ? { ...node, position: { x: override.x, y: override.y } } : node
      }),
    ),
  )

  const edges = useMemo<Edge[]>(() => {
    const builtEdges: Edge[] = []
    const actorStroke = theme === 'dark' ? '#94a3b8' : '#64748b'
    const includeStroke = theme === 'dark' ? '#60a5fa' : '#2563eb'
    const flowStroke = theme === 'dark' ? '#60a5fa' : '#2563eb'
    const labelBgFill = theme === 'dark' ? '#1e293b' : '#ffffff'

    // Left column: Actors connected to the primary UseCase left handle.
    activeActors.forEach((actor) => {
      builtEdges.push({
        id: `assoc:${actor.id}->${activeUseCase.uc_id}`,
        source: `actor:${actor.id}`,
        target: `uc:${activeUseCase.uc_id}`,
        targetHandle: 'left',
        style: { stroke: actorStroke, strokeWidth: 1.5 },
      })
    })

    // Center column (below primary): Included UseCases stacked vertically inside the boundary.
    let prevSourceId = `uc:${activeUseCase.uc_id}`
    includedUcs.forEach((incUc) => {
      const incNodeId = `uc:${incUc.uc_id}`
      builtEdges.push({
        id: `inc:${activeUseCase.uc_id}->${incUc.uc_id}`,
        source: prevSourceId,
        sourceHandle: 'bottom',
        target: incNodeId,
        targetHandle: 'top',
        label: '<<include>>',
        markerEnd: { type: MarkerType.ArrowClosed, color: includeStroke },
        style: {
          stroke: includeStroke,
          strokeWidth: 1.6,
          strokeDasharray: '5 4',
        },
        labelStyle: { fill: includeStroke, fontWeight: 600 },
        labelBgStyle: { fill: labelBgFill, fillOpacity: 0.92 },
        labelBgPadding: [4, 2] as [number, number],
        labelBgBorderRadius: 4,
      })
      prevSourceId = incNodeId
    })

    // Right column: Allocated Requirements and linked Activity Flows.
    linkedReqs.forEach((req) => {
      const reqColor = STATUS_COLORS[req.overall_status]
      builtEdges.push({
        id: `uc-req:${activeUseCase.uc_id}->${req.req_id}`,
        source: `uc:${activeUseCase.uc_id}`,
        sourceHandle: 'right',
        target: `req:${req.req_id}`,
        markerEnd: { type: MarkerType.ArrowClosed, color: reqColor },
        style: { stroke: reqColor, strokeWidth: 1.4, opacity: 0.85 },
      })
    })

    linkedActivities.forEach((act) => {
      builtEdges.push({
        id: `uc-act:${activeUseCase.uc_id}->${act.id}`,
        source: `uc:${activeUseCase.uc_id}`,
        sourceHandle: 'right',
        target: `act:${act.id}`,
        markerEnd: { type: MarkerType.ArrowClosed, color: flowStroke },
        style: {
          stroke: flowStroke,
          strokeWidth: 1.6,
          strokeDasharray: '6 4',
        },
      })
    })

    return builtEdges
  }, [activeActors, activeUseCase.uc_id, includedUcs, linkedActivities, linkedReqs, theme])

  const handleNodesChange: OnNodesChange<UseCaseDiagramNode> = useCallback(
    (changes) => {
      setNodes((prevNodes) => fitSystemBoundary(changes.applyTo(prevNodes)))

      // Persist discrete non-drag position updates (such as keyboard arrow-key movement).
      const settledChanges = changes
        .getByType('position')
        .filter(
          (change): change is typeof change & { position: XYPosition } =>
            Boolean(change.position) &&
            change.dragging === false &&
            change.id !== SYSTEM_BOUNDARY_ID,
        )
      if (settledChanges.length > 0) {
        const nextOverrides: Record<string, XYPosition> = { ...overridesRef.current }
        for (const change of settledChanges) {
          nextOverrides[change.id] = { x: change.position.x, y: change.position.y }
        }
        overridesRef.current = nextOverrides
        saveLayoutOverrides(storageKey, nextOverrides)
        setHasCustomLayout(true)
      }
    },
    [storageKey],
  )

  const handleNodeDragStop: OnNodeDrag<UseCaseDiagramNode> = useCallback(
    (_event, node, draggedNodes) => {
      const moved = (draggedNodes.length > 0 ? draggedNodes : [node]).filter(
        (movedNode) => movedNode.id !== SYSTEM_BOUNDARY_ID,
      )
      if (moved.length === 0) {
        return
      }
      const nextOverrides: Record<string, XYPosition> = { ...overridesRef.current }
      for (const movedNode of moved) {
        nextOverrides[movedNode.id] = { x: movedNode.position.x, y: movedNode.position.y }
      }
      overridesRef.current = nextOverrides
      saveLayoutOverrides(storageKey, nextOverrides)
      setHasCustomLayout(true)
    },
    [storageKey],
  )

  const handleResetLayout = useCallback(() => {
    overridesRef.current = {}
    clearLayoutOverrides(storageKey)
    setHasCustomLayout(false)
    // Preserve measured node dimensions by updating only node positions back to defaults.
    setNodes((prevNodes) =>
      fitSystemBoundary(
        prevNodes.map((node) => {
          const defaultPos = baseLayout.defaultPositions.get(node.id)
          return defaultPos ? { ...node, position: { x: defaultPos.x, y: defaultPos.y } } : node
        }),
      ),
    )
  }, [baseLayout.defaultPositions, storageKey])

  const handleNodeClick = useCallback(
    (_event: ReactMouseEvent, node: UseCaseDiagramNode) => {
      if (node.type === 'actorNode') {
        onSelect({ kind: 'actor', actorId: node.data.actor.id })
      } else if (node.type === 'useCaseNode') {
        const clickedUcId = node.data.useCase.uc_id
        onFocusUseCase(clickedUcId)
        onSelect({ kind: 'useCase', ucId: clickedUcId })
      } else if (node.type === 'ucReqNode') {
        onSelect({ kind: 'requirement', reqId: node.data.requirement.req_id })
      } else if (node.type === 'ucActivityNode') {
        const act = node.data.activity
        const firstNode = act.nodes[0]
        if (firstNode) {
          onSelect({ kind: 'activityNode', activityId: act.id, nodeId: firstNode.id })
        }
      }
    },
    [onFocusUseCase, onSelect],
  )

  const interactionValue = useMemo<UseCaseInteractionContextValue>(
    () => ({
      locale,
      selectedActorId: selection?.kind === 'actor' ? selection.actorId : null,
      selectedUcId: selection?.kind === 'useCase' ? selection.ucId : null,
      selectedReqId: selection?.kind === 'requirement' ? selection.reqId : null,
      selectedActivityId: selection?.kind === 'activityNode' ? selection.activityId : null,
    }),
    [locale, selection],
  )

  return (
    <div className="flow-wrapper">
      <UseCaseInteractionContext.Provider value={interactionValue}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={useCaseNodeTypes}
          className={theme}
          nodesDraggable
          onNodesChange={handleNodesChange}
          onNodeDragStop={handleNodeDragStop}
          onNodeClick={handleNodeClick}
          fitView
          fitViewOptions={{ padding: 0.18 }}
        >
          <Background />
          <Controls />
          <Panel position="top-right">
            <button
              type="button"
              className="ghost-btn reset-layout-btn"
              onClick={handleResetLayout}
              disabled={!hasCustomLayout}
            >
              {t(locale, 'overview.resetLayout')}
            </button>
          </Panel>
        </ReactFlow>
      </UseCaseInteractionContext.Provider>
    </div>
  )
}

interface UseCaseDiagramViewProps {
  ir: CommonIR
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}

/**
 * Interactive UseCase view with a crossing-free per-UseCase focus diagram and a filterable list.
 */
// @func FUNC-UI-0004
export function UseCaseDiagramView({
  ir,
  locale,
  theme,
  selection,
  onSelect,
}: UseCaseDiagramViewProps) {
  const [viewMode, setViewMode] = useState<'diagram' | 'list'>('diagram')
  const [selectedUcId, setSelectedUcId] = useState<string>(() => ir.use_cases[0]?.uc_id ?? '')
  const [selectedActorId, setSelectedActorId] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')

  const actorById = useMemo(
    () => new Map<string, IRActor>(ir.actors.map((actor) => [actor.id, actor])),
    [ir.actors],
  )
  const ucById = useMemo(
    () => new Map<string, IRUseCase>(ir.use_cases.map((uc) => [uc.uc_id, uc])),
    [ir.use_cases],
  )
  const reqById = useMemo(
    () => new Map<string, IRRequirement>(ir.requirements.map((req) => [req.req_id, req])),
    [ir.requirements],
  )
  const activityById = useMemo(
    () => new Map<string, IRActivityFlow>(ir.activities.map((act) => [act.id, act])),
    [ir.activities],
  )

  const pickerOptions = useMemo<DiagramPickerOption[]>(
    () =>
      ir.use_cases.map((uc) => ({
        id: uc.uc_id,
        label: `${uc.uc_id} · ${uc.title}`,
        meta: `${t(locale, 'useCases.actorsCount', { count: uc.actor_ids.length })} · ${t(locale, 'useCases.reqCount', { count: uc.allocated_req_ids.length })}`,
        description: uc.objective ?? uc.description,
        inferred: uc.review_status === 'inferred',
        searchText: [uc.uc_id, uc.title, uc.description ?? '', uc.objective ?? '']
          .join(' ')
          .toLowerCase(),
      })),
    [ir.use_cases, locale],
  )

  // Follow Inspector UseCase selections automatically (matches BehaviorDiagramView pattern).
  const preferredUcId =
    selection?.kind === 'useCase' && ucById.has(selection.ucId) ? selection.ucId : selectedUcId
  const activeUseCase = ucById.get(preferredUcId) ?? ir.use_cases[0] ?? null

  const filteredUseCases = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    return ir.use_cases.filter((uc) => {
      if (selectedActorId && !uc.actor_ids.includes(selectedActorId)) {
        return false
      }
      if (!q) {
        return true
      }
      const haystack = [uc.uc_id, uc.title, uc.description ?? '', uc.objective ?? '']
        .join('\n')
        .toLowerCase()
      return haystack.includes(q)
    })
  }, [ir.use_cases, searchQuery, selectedActorId])

  const fallbackSubjectName = ir.architecture.nodes[0]?.name ?? null

  const activeActors = useMemo(
    () =>
      activeUseCase
        ? activeUseCase.actor_ids
            .map((aid) => actorById.get(aid))
            .filter((actor): actor is IRActor => Boolean(actor))
        : [],
    [activeUseCase, actorById],
  )
  const includedUcs = useMemo(
    () =>
      activeUseCase
        ? activeUseCase.included_uc_ids
            .map((uid) => ucById.get(uid))
            .filter((uc): uc is IRUseCase => uc !== undefined && uc.uc_id !== activeUseCase.uc_id)
        : [],
    [activeUseCase, ucById],
  )
  const linkedReqs = useMemo(
    () =>
      activeUseCase
        ? activeUseCase.allocated_req_ids
            .map((rid) => reqById.get(rid))
            .filter((req): req is IRRequirement => Boolean(req))
        : [],
    [activeUseCase, reqById],
  )
  const linkedActivities = useMemo(
    () =>
      activeUseCase
        ? activeUseCase.activity_ids
            .map((aid) => activityById.get(aid))
            .filter((act): act is IRActivityFlow => Boolean(act))
        : [],
    [activeUseCase, activityById],
  )

  const handlePickerChange = useCallback(
    (nextUcId: string) => {
      setSelectedUcId(nextUcId)
      onSelect({ kind: 'useCase', ucId: nextUcId })
    },
    [onSelect],
  )

  const handleFocusDiagram = useCallback(
    (ucId: string) => {
      setSelectedUcId(ucId)
      setViewMode('diagram')
      onSelect({ kind: 'useCase', ucId })
    },
    [onSelect],
  )

  if (ir.use_cases.length === 0 || !activeUseCase) {
    return <div className="empty-state">{t(locale, 'useCases.empty')}</div>
  }

  const subjectLabel =
    activeUseCase.subject_name ??
    fallbackSubjectName ??
    t(locale, 'useCases.systemBoundaryFallback')

  return (
    <div className="uc-view-container">
      <div className="uc-toolbar">
        {viewMode === 'diagram' ? (
          <DiagramPicker
            options={pickerOptions}
            value={activeUseCase.uc_id}
            ariaLabel={t(locale, 'useCases.selectUseCase')}
            searchPlaceholder={t(locale, 'useCases.searchPlaceholder')}
            emptySearchMessage={t(locale, 'useCases.noMatchingUseCases')}
            locale={locale}
            onChange={handlePickerChange}
          />
        ) : (
          <div className="uc-list-filters">
            <input
              type="search"
              className="uc-search-input"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder={t(locale, 'useCases.searchPlaceholder')}
              aria-label={t(locale, 'useCases.searchPlaceholder')}
            />
            <label className="uc-filter-field">
              <span className="uc-filter-label">{t(locale, 'useCases.actorFilterLabel')}</span>
              <select
                className={`uc-actor-select ${selectedActorId !== null ? 'is-filtered' : ''}`}
                aria-label={t(locale, 'useCases.filterActor')}
                value={selectedActorId ?? ''}
                onChange={(event) => setSelectedActorId(event.target.value || null)}
              >
                <option value="">
                  {t(locale, 'useCases.allActors', { count: ir.use_cases.length })}
                </option>
                {ir.actors.map((actor) => {
                  const count = ir.use_cases.filter((uc) => uc.actor_ids.includes(actor.id)).length
                  return (
                    <option key={actor.id} value={actor.id}>
                      {actor.name} ({count})
                    </option>
                  )
                })}
              </select>
            </label>
          </div>
        )}

        <div className="uc-toolbar-right">
          {viewMode === 'diagram' && (
            <div className="uc-meta-chips">
              <span className="meta-chip">
                {t(locale, 'useCases.actorsCount', { count: activeUseCase.actor_ids.length })}
              </span>
              <span className="meta-chip">
                {t(locale, 'useCases.reqCount', { count: activeUseCase.allocated_req_ids.length })}
              </span>
              {activeUseCase.activity_ids.length > 0 && (
                <span className="meta-chip">
                  {t(locale, 'useCases.flowCount', { count: activeUseCase.activity_ids.length })}
                </span>
              )}
            </div>
          )}

          <div className="subview-toggle" role="group" aria-label={t(locale, 'useCases.viewMode')}>
            <button
              type="button"
              className={`ghost-btn compact ${viewMode === 'diagram' ? 'is-active' : ''}`}
              onClick={() => setViewMode('diagram')}
            >
              {t(locale, 'useCases.modeDiagram')}
            </button>
            <button
              type="button"
              className={`ghost-btn compact ${viewMode === 'list' ? 'is-active' : ''}`}
              onClick={() => setViewMode('list')}
            >
              {t(locale, 'useCases.modeList')}
            </button>
          </div>
        </div>
      </div>

      {viewMode === 'diagram' ? (
        <UseCaseCanvas
          key={`${ir.workspace_root}:${ir.generated_at}:${activeUseCase.uc_id}:${locale}`}
          workspaceRoot={ir.workspace_root}
          activeUseCase={activeUseCase}
          activeActors={activeActors}
          includedUcs={includedUcs}
          linkedReqs={linkedReqs}
          linkedActivities={linkedActivities}
          subjectLabel={subjectLabel}
          locale={locale}
          theme={theme}
          selection={selection}
          onSelect={onSelect}
          onFocusUseCase={setSelectedUcId}
        />
      ) : filteredUseCases.length === 0 ? (
        <div className="empty-state">{t(locale, 'useCases.noMatches')}</div>
      ) : (
        <div className="panel-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>{t(locale, 'useCases.colId')}</th>
                <th>{t(locale, 'useCases.colStatus')}</th>
                <th>{t(locale, 'useCases.colTitle')}</th>
                <th>{t(locale, 'useCases.colActors')}</th>
                <th>{t(locale, 'useCases.colReqs')}</th>
                <th>{t(locale, 'useCases.colFlows')}</th>
                <th>{t(locale, 'useCases.colAction')}</th>
              </tr>
            </thead>
            <tbody>
              {filteredUseCases.map((uc) => {
                const statusColor = STATUS_COLORS[uc.overall_status]
                const isSelected = selection?.kind === 'useCase' && selection.ucId === uc.uc_id
                return (
                  <tr
                    key={uc.uc_id}
                    className={`clickable-row ${isSelected ? 'is-selected' : ''}`}
                    onClick={() => onSelect({ kind: 'useCase', ucId: uc.uc_id })}
                  >
                    <td>
                      <code>{uc.uc_id}</code>
                    </td>
                    <td>
                      <span
                        className="status-pill compact"
                        style={{ borderColor: statusColor, color: statusColor }}
                      >
                        {t(locale, `status.${uc.overall_status}` as MessageKey)}
                      </span>
                    </td>
                    <td>
                      <div className="req-title-cell">
                        <strong>
                          {uc.title}
                          {uc.review_status === 'inferred' && (
                            <span className="inferred-badge compact uc-inline-badge">
                              {t(locale, 'review.inferredBadge')}
                            </span>
                          )}
                        </strong>
                        {uc.objective && <span className="row-subtext">{uc.objective}</span>}
                      </div>
                    </td>
                    <td>
                      <div className="uc-table-actors">
                        {uc.actor_ids.map((aid) => (
                          <span key={aid} className="meta-chip compact">
                            {actorById.get(aid)?.name ?? aid.split('::').pop()}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td>{uc.allocated_req_ids.length}</td>
                    <td>{uc.activity_ids.length}</td>
                    <td>
                      <button
                        type="button"
                        className="ghost-btn compact uc-focus-btn"
                        onClick={(event) => {
                          event.stopPropagation()
                          handleFocusDiagram(uc.uc_id)
                        }}
                      >
                        {t(locale, 'useCases.focusDiagram')}
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
