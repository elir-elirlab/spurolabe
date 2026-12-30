import { useCallback, useMemo, useState, type MouseEvent as ReactMouseEvent } from 'react'
import dagre from '@dagrejs/dagre'
import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  type Edge,
  type NodeTypes,
  type OnNodesChange,
} from '@xyflow/react'
import { t, type Locale } from '../i18n'
import type { CommonIR, IRActivityFlow, IRActivityNode } from '../types/ir'
import type { Selection } from '../types/selection'
import type { Theme } from '../utils/theme'
import { ActivityFlowNode, type ActivityFlowNodeType } from './ActivityFlowNode'
import { DiagramPicker, type DiagramPickerOption } from './DiagramPicker'
import { ActivityInteractionContext, type ActivityInteractionContextValue } from './overviewContext'

// Keep nodeTypes at module scope so React Flow never remounts custom nodes across renders.
const activityNodeTypes: NodeTypes = {
  activityNode: ActivityFlowNode,
}

function getNodeDimensions(
  node: IRActivityNode,
  direction: 'LR' | 'TB',
): { width: number; height: number } {
  switch (node.node_kind) {
    case 'start':
    case 'end':
      return { width: 34, height: 34 }
    case 'decision':
    case 'merge':
      return { width: 76, height: 76 }
    case 'fork':
    case 'join':
      return direction === 'TB' ? { width: 96, height: 22 } : { width: 22, height: 96 }
    default:
      return { width: 230, height: 74 }
  }
}

/**
 * Computes initial Dagre positions once per (activity, direction) pair so dragging stays smooth.
 */
function buildInitialActivityNodes(
  activity: IRActivityFlow,
  direction: 'LR' | 'TB',
): ActivityFlowNodeType[] {
  if (activity.nodes.length === 0) {
    return []
  }

  const graph = new dagre.graphlib.Graph()
  graph.setDefaultEdgeLabel(() => ({}))
  graph.setGraph({
    rankdir: direction,
    nodesep: direction === 'TB' ? 54 : 46,
    ranksep: direction === 'TB' ? 74 : 92,
  })

  const nodeIds = new Set(activity.nodes.map((n) => n.id))
  const sizeById = new Map<string, { width: number; height: number }>()
  for (const node of activity.nodes) {
    const dims = getNodeDimensions(node, direction)
    sizeById.set(node.id, dims)
    graph.setNode(node.id, dims)
  }

  // Feed control edges first to establish primary layout flow; add data edges only if valid.
  for (const edge of activity.edges) {
    if (nodeIds.has(edge.from_node_id) && nodeIds.has(edge.to_node_id)) {
      graph.setEdge(edge.from_node_id, edge.to_node_id)
    }
  }

  dagre.layout(graph)

  return activity.nodes.map((node) => {
    const pos = graph.node(node.id)
    const dims = sizeById.get(node.id) ?? { width: 220, height: 70 }
    return {
      id: node.id,
      type: 'activityNode',
      position: {
        x: (pos?.x ?? 0) - dims.width / 2,
        y: (pos?.y ?? 0) - dims.height / 2,
      },
      data: { activityNode: node },
    }
  })
}

function ActivityCanvas({
  activity,
  componentNames,
  direction,
  locale,
  theme,
  selection,
  onSelect,
}: {
  activity: IRActivityFlow
  componentNames: Record<string, string>
  direction: 'LR' | 'TB'
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}) {
  const [nodes, setNodes] = useState<ActivityFlowNodeType[]>(() =>
    buildInitialActivityNodes(activity, direction),
  )

  const edges = useMemo<Edge[]>(() => {
    const nodeIds = new Set(activity.nodes.map((n) => n.id))
    const controlStroke = theme === 'dark' ? '#94a3b8' : '#475569'
    const flowStroke = theme === 'dark' ? '#60a5fa' : '#2563eb'
    const labelFill = theme === 'dark' ? '#f8fafc' : '#0f172a'
    const labelBg = theme === 'dark' ? '#1e293b' : '#ffffff'

    return activity.edges
      .filter((edge) => nodeIds.has(edge.from_node_id) && nodeIds.has(edge.to_node_id))
      .map((edge, idx) => {
        const isDataFlow = edge.edge_kind === 'flow'
        const strokeColor = isDataFlow ? flowStroke : controlStroke
        const label = isDataFlow
          ? (edge.item_label ?? undefined)
          : edge.guard
            ? `[${edge.guard}]`
            : undefined

        return {
          id: `${edge.id || 'edge'}-${idx}`,
          source: edge.from_node_id,
          target: edge.to_node_id,
          label,
          type: 'smoothstep',
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: strokeColor,
          },
          style: {
            stroke: strokeColor,
            strokeWidth: isDataFlow ? 2 : 1.6,
            strokeDasharray: isDataFlow ? '6 4' : undefined,
          },
          labelStyle: {
            fill: isDataFlow ? flowStroke : labelFill,
            fontWeight: isDataFlow ? 600 : 500,
          },
          labelBgStyle: {
            fill: labelBg,
            fillOpacity: 0.92,
            stroke: strokeColor,
            strokeWidth: isDataFlow ? 1 : 0.6,
          },
          labelBgPadding: [6, 3] as [number, number],
          labelBgBorderRadius: 4,
        }
      })
  }, [activity.edges, activity.nodes, theme])

  const handleNodesChange: OnNodesChange<ActivityFlowNodeType> = useCallback((changes) => {
    setNodes((prevNodes) => changes.applyTo(prevNodes))
  }, [])

  const handleNodeClick = useCallback(
    (_event: ReactMouseEvent, node: ActivityFlowNodeType) => {
      const actNode = node.data.activityNode
      // Open the linked Feature Inspector when backed by a FUNC so code snippets and tests appear directly.
      if (actNode.func_id) {
        onSelect({ kind: 'feature', funcId: actNode.func_id })
      } else {
        onSelect({ kind: 'activityNode', activityId: activity.id, nodeId: actNode.id })
      }
    },
    [activity.id, onSelect],
  )

  const interactionValue = useMemo<ActivityInteractionContextValue>(
    () => ({
      locale,
      activityId: activity.id,
      selectedNodeId:
        selection?.kind === 'activityNode' && selection.activityId === activity.id
          ? selection.nodeId
          : null,
      selectedFeatureId: selection?.kind === 'feature' ? selection.funcId : null,
      direction,
      componentNames,
    }),
    [activity.id, componentNames, direction, locale, selection],
  )

  return (
    <div className="flow-wrapper">
      <ActivityInteractionContext.Provider value={interactionValue}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={activityNodeTypes}
          className={theme}
          nodesDraggable
          onNodesChange={handleNodesChange}
          onNodeClick={handleNodeClick}
          fitView
        >
          <Background />
          <Controls />
        </ReactFlow>
      </ActivityInteractionContext.Provider>
    </div>
  )
}

interface ActivityDiagramViewProps {
  ir: CommonIR
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}

function ActivityDiagramContent({
  ir,
  locale,
  theme,
  selection,
  onSelect,
}: ActivityDiagramViewProps) {
  const [selectedActivityId, setSelectedActivityId] = useState<string>(
    () => ir.activities[0]?.id ?? '',
  )
  const [direction, setDirection] = useState<'LR' | 'TB'>('LR')

  const componentNames = useMemo<Record<string, string>>(() => {
    const map: Record<string, string> = {}
    for (const node of ir.architecture.nodes) {
      map[node.id] = node.name
    }
    return map
  }, [ir.architecture.nodes])

  const pickerOptions = useMemo<DiagramPickerOption[]>(
    () =>
      ir.activities.map((activity) => ({
        id: activity.id,
        label: activity.name,
        meta: t(locale, 'activities.nodesCount', { count: activity.nodes.length }),
        description: activity.description,
        inferred: activity.review_status === 'inferred',
        searchText:
          `${activity.name} ${activity.description ?? ''} ${activity.qname}`.toLowerCase(),
      })),
    [ir.activities, locale],
  )

  if (ir.activities.length === 0) {
    return <div className="empty-state">{t(locale, 'activities.empty')}</div>
  }

  // Follow selection automatically when jumping to a node inside another activity flow.
  const preferredId =
    selection?.kind === 'activityNode' && ir.activities.some((a) => a.id === selection.activityId)
      ? selection.activityId
      : selectedActivityId
  const activeActivity = ir.activities.find((a) => a.id === preferredId) ?? ir.activities[0]

  return (
    <div className="activity-container">
      <div className="activity-toolbar">
        <DiagramPicker
          options={pickerOptions}
          value={activeActivity.id}
          ariaLabel={t(locale, 'activities.selectFlow')}
          searchPlaceholder={t(locale, 'activities.searchPlaceholder')}
          emptySearchMessage={t(locale, 'activities.noMatchingFlows')}
          locale={locale}
          onChange={setSelectedActivityId}
        />

        <div className="activity-toolbar-right">
          <div className="activity-legend" aria-label="Edge legend">
            <span className="legend-item">
              <span className="legend-line is-control" />
              {t(locale, 'activities.legendControl')}
            </span>
            <span className="legend-item">
              <span className="legend-line is-dataflow" />
              {t(locale, 'activities.legendDataFlow')}
            </span>
          </div>

          <div className="activity-dir-toggle" role="group" aria-label="Layout direction">
            <button
              type="button"
              className={`filter-btn ${direction === 'LR' ? 'is-active' : ''}`}
              onClick={() => setDirection('LR')}
            >
              {t(locale, 'activities.layoutLR')}
            </button>
            <button
              type="button"
              className={`filter-btn ${direction === 'TB' ? 'is-active' : ''}`}
              onClick={() => setDirection('TB')}
            >
              {t(locale, 'activities.layoutTB')}
            </button>
          </div>

          <div className="activity-meta">
            <span className="meta-chip">
              {t(locale, 'activities.nodesCount', { count: activeActivity.nodes.length })}
            </span>
            <span className="meta-chip">
              {t(locale, 'activities.edgesCount', { count: activeActivity.edges.length })}
            </span>
          </div>
        </div>
      </div>

      {activeActivity.description && (
        <div className="activity-description-bar">
          {activeActivity.review_status === 'inferred' && (
            <span className="inferred-badge">{t(locale, 'review.inferredBadge')}</span>
          )}
          <span>{activeActivity.description}</span>
        </div>
      )}

      <ActivityCanvas
        key={`${ir.workspace_root}:${ir.generated_at}:${activeActivity.id}:${direction}:${locale}`}
        activity={activeActivity}
        componentNames={componentNames}
        direction={direction}
        locale={locale}
        theme={theme}
        selection={selection}
        onSelect={onSelect}
      />
    </div>
  )
}

/**
 * Interactive React Flow + Dagre visualization of Level-2 SysML Activity Flows (`activities[]`).
 */
// @func FUNC-UI-0004
export function ActivityDiagramView(props: ActivityDiagramViewProps) {
  return (
    <ActivityDiagramContent
      key={`${props.ir.workspace_root}:${props.ir.generated_at}`}
      {...props}
    />
  )
}
