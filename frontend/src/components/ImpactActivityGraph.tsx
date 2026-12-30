import { useCallback, useMemo, useState, type MouseEvent as ReactMouseEvent } from 'react'
import dagre from '@dagrejs/dagre'
import {
  Background,
  Controls,
  MarkerType,
  Panel,
  ReactFlow,
  type Edge,
  type NodeTypes,
  type OnNodesChange,
} from '@xyflow/react'
import { t, type Locale } from '../i18n'
import type { IRActivityFlow, IRActivityNode } from '../types/ir'
import type { Selection } from '../types/selection'
import { buildActivityImpactSubgraph, type ActivityImpactSubgraph } from '../utils/impactAnalysis'
import type { Theme } from '../utils/theme'
import { ActivityFlowNode, type ActivityFlowNodeType } from './ActivityFlowNode'
import { DiagramPicker, type DiagramPickerOption } from './DiagramPicker'
import { ActivityInteractionContext, type ActivityInteractionContextValue } from './overviewContext'

// Keep nodeTypes at module scope so React Flow never remounts custom nodes across renders.
const impactActivityNodeTypes: NodeTypes = {
  activityNode: ActivityFlowNode,
}

function getSubgraphNodeDimensions(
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
      // Slightly taller than ActivityDiagramView to accommodate the impact role badge.
      return { width: 230, height: 88 }
  }
}

function buildInitialSubgraphNodes(
  subgraph: ActivityImpactSubgraph,
  direction: 'LR' | 'TB',
): ActivityFlowNodeType[] {
  if (subgraph.nodes.length === 0) {
    return []
  }

  const graph = new dagre.graphlib.Graph()
  graph.setDefaultEdgeLabel(() => ({}))
  graph.setGraph({
    rankdir: direction,
    nodesep: direction === 'TB' ? 54 : 44,
    ranksep: direction === 'TB' ? 76 : 96,
  })

  const nodeIds = new Set(subgraph.nodes.map((n) => n.id))
  const sizeById = new Map<string, { width: number; height: number }>()
  for (const node of subgraph.nodes) {
    const dims = getSubgraphNodeDimensions(node, direction)
    sizeById.set(node.id, dims)
    graph.setNode(node.id, dims)
  }

  for (const edge of subgraph.edges) {
    if (nodeIds.has(edge.from_node_id) && nodeIds.has(edge.to_node_id)) {
      graph.setEdge(edge.from_node_id, edge.to_node_id)
    }
  }

  dagre.layout(graph)

  return subgraph.nodes.map((node) => {
    const pos = graph.node(node.id)
    const dims = sizeById.get(node.id) ?? { width: 230, height: 88 }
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

function ImpactActivityCanvas({
  subgraph,
  componentNames,
  direction,
  locale,
  theme,
  selection,
  onSelect,
}: {
  subgraph: ActivityImpactSubgraph
  componentNames: Record<string, string>
  direction: 'LR' | 'TB'
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}) {
  const [nodes, setNodes] = useState<ActivityFlowNodeType[]>(() =>
    buildInitialSubgraphNodes(subgraph, direction),
  )

  const hasDataFlow = useMemo(
    () => subgraph.edges.some((edge) => edge.edge_kind === 'flow'),
    [subgraph.edges],
  )

  const edges = useMemo<Edge[]>(() => {
    const nodeIds = new Set(subgraph.nodes.map((n) => n.id))
    const controlStroke = theme === 'dark' ? '#94a3b8' : '#475569'
    const flowStroke = theme === 'dark' ? '#60a5fa' : '#2563eb'
    const labelFill = theme === 'dark' ? '#f8fafc' : '#0f172a'
    const labelBg = theme === 'dark' ? '#1e293b' : '#ffffff'

    return subgraph.edges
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
  }, [subgraph.edges, subgraph.nodes, theme])

  const handleNodesChange: OnNodesChange<ActivityFlowNodeType> = useCallback((changes) => {
    setNodes((prevNodes) => changes.applyTo(prevNodes))
  }, [])

  const handleNodeClick = useCallback(
    (_event: ReactMouseEvent, node: ActivityFlowNodeType) => {
      const actNode = node.data.activityNode
      if (actNode.func_id) {
        onSelect({ kind: 'feature', funcId: actNode.func_id })
      } else {
        onSelect({ kind: 'activityNode', activityId: subgraph.activity.id, nodeId: actNode.id })
      }
    },
    [onSelect, subgraph.activity.id],
  )

  const interactionValue = useMemo<ActivityInteractionContextValue>(
    () => ({
      locale,
      activityId: subgraph.activity.id,
      selectedNodeId:
        selection?.kind === 'activityNode' && selection.activityId === subgraph.activity.id
          ? selection.nodeId
          : null,
      selectedFeatureId: selection?.kind === 'feature' ? selection.funcId : null,
      direction,
      componentNames,
      nodeRoles: subgraph.nodeRoles,
    }),
    [componentNames, direction, locale, selection, subgraph.activity.id, subgraph.nodeRoles],
  )

  return (
    <div className="impact-diagram-box is-activity">
      <ActivityInteractionContext.Provider value={interactionValue}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={impactActivityNodeTypes}
          className={theme}
          nodesDraggable
          onNodesChange={handleNodesChange}
          onNodeClick={handleNodeClick}
          fitView
        >
          <Background />
          <Controls />
          <Panel position="top-right">
            <div className="impact-diagram-legend">
              <span className="impact-role-badge is-direct">{t(locale, 'impact.roleDirect')}</span>
              <span className="impact-role-badge is-indirect">
                {t(locale, 'impact.roleIndirect')}
              </span>
              {hasDataFlow && (
                <span className="activity-legend-item">
                  <span className="activity-legend-line is-flow" />
                  {t(locale, 'activities.legendDataFlow')}
                </span>
              )}
            </div>
          </Panel>
        </ReactFlow>
      </ActivityInteractionContext.Provider>
    </div>
  )
}

interface ImpactActivityGraphProps {
  activities: IRActivityFlow[]
  directFuncIds: string[]
  componentNames: Record<string, string>
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}

/**
 * Interactive pruned Activity Flow viewer inside Change Impact View.
 * Shows only directly impacted functions, their 1-hop upstream/downstream neighbors,
 * and intermediate control nodes along those paths, with top flow-switcher tabs.
 */
// @func FUNC-UI-0003
export function ImpactActivityGraph({
  activities,
  directFuncIds,
  componentNames,
  locale,
  theme,
  selection,
  onSelect,
}: ImpactActivityGraphProps) {
  const subgraphs = useMemo(() => {
    const directSet = new Set(directFuncIds)
    return activities
      .map((activity) => buildActivityImpactSubgraph(activity, directSet))
      .filter((sg): sg is ActivityImpactSubgraph => sg !== null)
  }, [activities, directFuncIds])

  const [selectedActivityId, setSelectedActivityId] = useState<string | null>(null)
  const [direction, setDirection] = useState<'LR' | 'TB'>('LR')

  const pickerOptions = useMemo<DiagramPickerOption[]>(
    () =>
      subgraphs.map((sg) => ({
        id: sg.activity.id,
        label: sg.activity.name,
        meta: String(sg.directCount + sg.indirectCount),
        description: sg.activity.description,
        inferred: sg.activity.review_status === 'inferred',
        searchText: `${sg.activity.name} ${sg.activity.description ?? ''}`.toLowerCase(),
      })),
    [subgraphs],
  )

  if (subgraphs.length === 0) {
    return null
  }

  const activeSubgraph =
    subgraphs.find((sg) => sg.activity.id === selectedActivityId) ?? subgraphs[0]

  const nodeSig = activeSubgraph.nodes
    .map((n) => `${n.id}:${activeSubgraph.nodeRoles[n.id] ?? ''}:${n.status}`)
    .sort()
    .join('|')
  const edgeSig = activeSubgraph.edges
    .map((e) => `${e.from_node_id}->${e.to_node_id}:${e.edge_kind}:${e.id}`)
    .sort()
    .join('|')
  const canvasKey = `${activeSubgraph.activity.id}:${direction}:${nodeSig}::${edgeSig}`

  return (
    <div
      className="impact-activity-section"
      role="region"
      aria-label={t(locale, 'impact.indirectFunctionsTitle')}
    >
      <div className="impact-activity-toolbar">
        <div className="impact-activity-header-left">
          <span className="impact-group-label">{t(locale, 'impact.indirectFunctionsTitle')}</span>
          <DiagramPicker
            options={pickerOptions}
            value={activeSubgraph.activity.id}
            ariaLabel={t(locale, 'activities.selectFlow')}
            searchPlaceholder={t(locale, 'activities.searchPlaceholder')}
            emptySearchMessage={t(locale, 'activities.noMatchingFlows')}
            locale={locale}
            showMetaInTrigger
            onChange={setSelectedActivityId}
          />
        </div>

        <div className="filter-group">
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
      </div>

      <ImpactActivityCanvas
        key={canvasKey}
        subgraph={activeSubgraph}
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
