import { useCallback, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from 'react'
import dagre from '@dagrejs/dagre'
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
import { t, type Locale } from '../i18n'
import type { CommonIR, IRArchitectureGraph, IRFunctionElement, IRPartNode } from '../types/ir'
import type { Selection } from '../types/selection'
import { buildFallbackArchitecture } from '../utils/irFormat'
import {
  clearLayoutOverrides,
  loadLayoutOverrides,
  saveLayoutOverrides,
} from '../utils/layoutStorage'
import type { Theme } from '../utils/theme'
import { ActivityDiagramView } from './ActivityDiagramView'
import { BehaviorDiagramView } from './BehaviorDiagramView'
import { ComponentNode, type ComponentFlowNode } from './ComponentNode'
import { OverviewInteractionContext, type OverviewInteractionContextValue } from './overviewContext'
import { UseCaseDiagramView } from './UseCaseDiagramView'

const NODE_WIDTH = 270

// Keep nodeTypes at module scope so React Flow never remounts nodes across renders.
const nodeTypes: NodeTypes = {
  component: ComponentNode,
}

export type OverviewSubView = 'useCases' | 'components' | 'activities' | 'behaviors'

interface SystemOverviewViewProps {
  ir: CommonIR
  locale: Locale
  theme: Theme
  selection: Selection | null
  requestedSubView?: { view: OverviewSubView; tick: number } | null
  onSelect: (selection: Selection) => void
}

interface BaseLayoutData {
  displayNodes: IRPartNode[]
  featuresByNode: Map<string, IRFunctionElement[]>
  dagrePositions: Map<string, XYPosition>
  visibleIds: Set<string>
}

function estimateWrappedLines(text: string, unitsPerLine: number): number {
  let units = 0
  for (const ch of text) {
    units += ch.charCodeAt(0) > 0x7f ? 1.75 : 1
  }
  return Math.max(1, Math.ceil(units / unitsPerLine))
}

function estimateNodeHeight(part: IRPartNode, features: IRFunctionElement[]): number {
  const descExtra = part.description ? 8 + estimateWrappedLines(part.description, 28) * 18 : 0
  let featuresHeight = 0
  for (const feat of features) {
    // 2-row pill: top ID row + gap + wrapped title lines + vertical padding + list gap.
    featuresHeight += 37 + estimateWrappedLines(feat.title, 26) * 18
  }
  return 68 + descExtra + featuresHeight
}

/**
 * Computes default Dagre positions once per IR graph so node dragging never re-runs layout.
 */
function buildBaseLayout(
  architecture: IRArchitectureGraph,
  functions: IRFunctionElement[],
): BaseLayoutData {
  const rawNodes = architecture.nodes
  if (rawNodes.length === 0) {
    return {
      displayNodes: [],
      featuresByNode: new Map(),
      dagrePositions: new Map(),
      visibleIds: new Set(),
    }
  }

  const connectedIds = new Set<string>()
  for (const conn of architecture.connections) {
    connectedIds.add(conn.from_node_id)
    connectedIds.add(conn.to_node_id)
  }

  // Prefer concrete leaf/connected components over pure wrapper containers.
  const filtered = rawNodes.filter(
    (node) => node.children_ids.length === 0 || connectedIds.has(node.id),
  )
  const displayNodes = filtered.length > 0 ? filtered : rawNodes
  const visibleIds = new Set(displayNodes.map((n) => n.id))

  const funcById = new Map<string, IRFunctionElement>(functions.map((f) => [f.func_id, f]))

  const graph = new dagre.graphlib.Graph()
  graph.setDefaultEdgeLabel(() => ({}))
  graph.setGraph({ rankdir: 'LR', nodesep: 48, ranksep: 88 })

  const featuresByNode = new Map<string, IRFunctionElement[]>()
  for (const part of displayNodes) {
    const owned = part.owned_func_ids
      .map((fid) => funcById.get(fid))
      .filter((f): f is IRFunctionElement => Boolean(f))
    featuresByNode.set(part.id, owned)
    graph.setNode(part.id, {
      width: NODE_WIDTH,
      height: estimateNodeHeight(part, owned),
    })
  }

  for (const conn of architecture.connections) {
    if (visibleIds.has(conn.from_node_id) && visibleIds.has(conn.to_node_id)) {
      graph.setEdge(conn.from_node_id, conn.to_node_id)
    }
  }

  dagre.layout(graph)

  const dagrePositions = new Map<string, XYPosition>()
  for (const part of displayNodes) {
    const owned = featuresByNode.get(part.id) ?? []
    const estHeight = estimateNodeHeight(part, owned)
    const dagrePos = graph.node(part.id)
    dagrePositions.set(part.id, {
      x: (dagrePos?.x ?? 0) - NODE_WIDTH / 2,
      y: (dagrePos?.y ?? 0) - estHeight / 2,
    })
  }

  return { displayNodes, featuresByNode, dagrePositions, visibleIds }
}

/**
 * Screen 1 (Architecture): Switches between Component interconnection view and State Machine diagrams.
 */
// @func FUNC-UI-0004
export function SystemOverviewView(props: SystemOverviewViewProps) {
  const [subView, setSubView] = useState<OverviewSubView>(() =>
    props.requestedSubView ? props.requestedSubView.view : 'components',
  )
  const [lastRequestTick, setLastRequestTick] = useState<number>(
    () => props.requestedSubView?.tick ?? 0,
  )

  if (props.requestedSubView && props.requestedSubView.tick !== lastRequestTick) {
    setLastRequestTick(props.requestedSubView.tick)
    setSubView(props.requestedSubView.view)
  }

  const componentCount = useMemo(() => {
    const { architecture } = buildFallbackArchitecture(props.ir)
    const connectedIds = new Set<string>()
    for (const conn of architecture.connections) {
      connectedIds.add(conn.from_node_id)
      connectedIds.add(conn.to_node_id)
    }
    const filtered = architecture.nodes.filter(
      (node) => node.children_ids.length === 0 || connectedIds.has(node.id),
    )
    return filtered.length > 0 ? filtered.length : architecture.nodes.length
  }, [props.ir])

  return (
    <div className="architecture-view-shell">
      <div className="architecture-subbar">
        <button
          type="button"
          className={`subtab-btn ${subView === 'useCases' ? 'is-active' : ''}`}
          onClick={() => setSubView('useCases')}
        >
          {t(props.locale, 'overview.subUseCases', { count: props.ir.use_cases.length })}
        </button>
        <button
          type="button"
          className={`subtab-btn ${subView === 'components' ? 'is-active' : ''}`}
          onClick={() => setSubView('components')}
        >
          {t(props.locale, 'overview.subComponents', { count: componentCount })}
        </button>
        <button
          type="button"
          className={`subtab-btn ${subView === 'activities' ? 'is-active' : ''}`}
          onClick={() => setSubView('activities')}
        >
          {t(props.locale, 'overview.subActivities', { count: props.ir.activities.length })}
        </button>
        <button
          type="button"
          className={`subtab-btn ${subView === 'behaviors' ? 'is-active' : ''}`}
          onClick={() => setSubView('behaviors')}
        >
          {t(props.locale, 'overview.subBehaviors', { count: props.ir.behaviors.length })}
        </button>
      </div>

      {subView === 'useCases' ? (
        <UseCaseDiagramView
          ir={props.ir}
          locale={props.locale}
          theme={props.theme}
          selection={props.selection}
          onSelect={props.onSelect}
        />
      ) : subView === 'activities' ? (
        <ActivityDiagramView
          ir={props.ir}
          locale={props.locale}
          theme={props.theme}
          selection={props.selection}
          onSelect={props.onSelect}
        />
      ) : subView === 'behaviors' ? (
        <BehaviorDiagramView
          ir={props.ir}
          locale={props.locale}
          theme={props.theme}
          selection={props.selection}
          onSelect={props.onSelect}
        />
      ) : (
        <SystemOverviewCanvas
          key={`${props.ir.workspace_root}:${props.ir.generated_at}:${props.locale}`}
          {...props}
        />
      )}
    </div>
  )
}

/**
 * Interactive React Flow + Dagre component graph with flicker-free controlled dragging.
 */
function SystemOverviewCanvas({ ir, locale, theme, selection, onSelect }: SystemOverviewViewProps) {
  const { architecture, isFallback } = useMemo(() => buildFallbackArchitecture(ir), [ir])
  const baseLayout = useMemo(
    () => buildBaseLayout(architecture, ir.functions),
    [architecture, ir.functions],
  )

  const [initialOverrides] = useState<Record<string, XYPosition>>(() =>
    loadLayoutOverrides(ir.workspace_root),
  )
  // Cache latest persisted overrides in a ref (updated in callbacks only) to avoid drag-frame re-renders.
  const overridesRef = useRef<Record<string, XYPosition>>(initialOverrides)
  const [hasCustomLayout, setHasCustomLayout] = useState<boolean>(
    () => Object.keys(initialOverrides).length > 0,
  )

  const [nodes, setNodes] = useState<ComponentFlowNode[]>(() =>
    baseLayout.displayNodes.map((part) => {
      const override = initialOverrides[part.id]
      const dagrePos = baseLayout.dagrePositions.get(part.id) ?? { x: 0, y: 0 }
      return {
        id: part.id,
        type: 'component',
        position: override ? { x: override.x, y: override.y } : { x: dagrePos.x, y: dagrePos.y },
        data: {
          part,
          features: baseLayout.featuresByNode.get(part.id) ?? [],
        },
      }
    }),
  )

  const edges = useMemo<Edge[]>(
    () =>
      architecture.connections
        .filter(
          (conn) =>
            baseLayout.visibleIds.has(conn.from_node_id) &&
            baseLayout.visibleIds.has(conn.to_node_id),
        )
        .map((conn) => ({
          id: conn.id,
          source: conn.from_node_id,
          target: conn.to_node_id,
          label: conn.label ?? undefined,
          markerEnd: { type: MarkerType.ArrowClosed },
          style: { stroke: theme === 'dark' ? '#94a3b8' : '#64748b', strokeWidth: 1.5 },
        })),
    [architecture.connections, baseLayout.visibleIds, theme],
  )

  const handleNodesChange: OnNodesChange<ComponentFlowNode> = useCallback(
    (changes) => {
      // Apply React Flow changes directly so measured node dimensions stay intact during drag.
      setNodes((prevNodes) => changes.applyTo(prevNodes))

      // Persist discrete non-drag position updates (such as keyboard arrow-key movement).
      const settledChanges = changes
        .getByType('position')
        .filter(
          (change): change is typeof change & { position: XYPosition } =>
            Boolean(change.position) && change.dragging === false,
        )
      if (settledChanges.length > 0) {
        const nextOverrides: Record<string, XYPosition> = { ...overridesRef.current }
        for (const change of settledChanges) {
          nextOverrides[change.id] = { x: change.position.x, y: change.position.y }
        }
        overridesRef.current = nextOverrides
        saveLayoutOverrides(ir.workspace_root, nextOverrides)
        setHasCustomLayout(true)
      }
    },
    [ir.workspace_root],
  )

  const handleNodeDragStop: OnNodeDrag<ComponentFlowNode> = useCallback(
    (_event, node, draggedNodes) => {
      const moved = draggedNodes.length > 0 ? draggedNodes : [node]
      const nextOverrides: Record<string, XYPosition> = { ...overridesRef.current }
      for (const movedNode of moved) {
        nextOverrides[movedNode.id] = { x: movedNode.position.x, y: movedNode.position.y }
      }
      overridesRef.current = nextOverrides
      saveLayoutOverrides(ir.workspace_root, nextOverrides)
      setHasCustomLayout(true)
    },
    [ir.workspace_root],
  )

  const handleResetLayout = useCallback(() => {
    overridesRef.current = {}
    clearLayoutOverrides(ir.workspace_root)
    setHasCustomLayout(false)
    // Preserve measured node dimensions by updating only node positions back to Dagre defaults.
    setNodes((prevNodes) =>
      prevNodes.map((node) => {
        const dagrePos = baseLayout.dagrePositions.get(node.id)
        return dagrePos ? { ...node, position: { x: dagrePos.x, y: dagrePos.y } } : node
      }),
    )
  }, [baseLayout.dagrePositions, ir.workspace_root])

  const handleNodeClick = useCallback(
    (_event: ReactMouseEvent, node: ComponentFlowNode) => {
      onSelect({ kind: 'component', partId: node.id })
    },
    [onSelect],
  )

  const handleSelectFeature = useCallback(
    (funcId: string) => {
      onSelect({ kind: 'feature', funcId })
    },
    [onSelect],
  )

  const interactionContextValue = useMemo<OverviewInteractionContextValue>(
    () => ({
      locale,
      selectedPartId: selection?.kind === 'component' ? selection.partId : null,
      selectedFeatureId: selection?.kind === 'feature' ? selection.funcId : null,
      onSelectFeature: handleSelectFeature,
    }),
    [handleSelectFeature, locale, selection],
  )

  return (
    <div className="overview-container">
      {isFallback && <div className="info-banner">{t(locale, 'overview.fallbackBanner')}</div>}
      {nodes.length === 0 ? (
        <div className="empty-state">{t(locale, 'overview.empty')}</div>
      ) : (
        <div className="flow-wrapper">
          <OverviewInteractionContext.Provider value={interactionContextValue}>
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              className={theme}
              nodesDraggable
              onNodesChange={handleNodesChange}
              onNodeDragStop={handleNodeDragStop}
              onNodeClick={handleNodeClick}
              fitView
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
          </OverviewInteractionContext.Provider>
        </div>
      )}
    </div>
  )
}
