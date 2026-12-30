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
import type { IRConnectionEdge, IRPartNode } from '../types/ir'
import type { Selection } from '../types/selection'
import type { IndirectComponentImpact } from '../utils/impactAnalysis'
import type { Theme } from '../utils/theme'
import { ImpactGraphContext, type ImpactGraphContextValue } from './overviewContext'
import { ImpactNeighborNode, type ImpactNeighborFlowNode } from './ImpactNeighborNode'

const NODE_WIDTH = 220
const NODE_HEIGHT = 76

// Keep nodeTypes at module scope so React Flow never remounts nodes across renders.
const impactNodeTypes: NodeTypes = {
  impactNeighbor: ImpactNeighborNode,
}

interface ParticipatingPart {
  part: IRPartNode
  role: 'direct' | 'indirect'
}

interface ImpactNeighborhoodDiagramProps {
  directComponents: IRPartNode[]
  indirectComponents: IndirectComponentImpact[]
  edges: IRConnectionEdge[]
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}

function buildInitialNodes(
  participants: ParticipatingPart[],
  edges: IRConnectionEdge[],
): ImpactNeighborFlowNode[] {
  if (participants.length === 0) {
    return []
  }

  const graph = new dagre.graphlib.Graph()
  graph.setDefaultEdgeLabel(() => ({}))
  graph.setGraph({ rankdir: 'LR', nodesep: 40, ranksep: 96 })

  const visibleIds = new Set(participants.map((p) => p.part.id))
  for (const item of participants) {
    graph.setNode(item.part.id, { width: NODE_WIDTH, height: NODE_HEIGHT })
  }
  for (const conn of edges) {
    if (visibleIds.has(conn.from_node_id) && visibleIds.has(conn.to_node_id)) {
      graph.setEdge(conn.from_node_id, conn.to_node_id)
    }
  }

  dagre.layout(graph)

  return participants.map((item) => {
    const pos = graph.node(item.part.id)
    return {
      id: item.part.id,
      type: 'impactNeighbor',
      position: {
        x: (pos?.x ?? 0) - NODE_WIDTH / 2,
        y: (pos?.y ?? 0) - NODE_HEIGHT / 2,
      },
      data: {
        part: item.part,
        role: item.role,
      },
    }
  })
}

function ImpactNeighborhoodCanvas({
  participants,
  directIdSet,
  edges,
  locale,
  theme,
  selection,
  onSelect,
}: {
  participants: ParticipatingPart[]
  directIdSet: Set<string>
  edges: IRConnectionEdge[]
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}) {
  const [nodes, setNodes] = useState<ImpactNeighborFlowNode[]>(() =>
    buildInitialNodes(participants, edges),
  )

  const flowEdges = useMemo<Edge[]>(() => {
    const visibleIds = new Set(participants.map((p) => p.part.id))
    const strokeColor = theme === 'dark' ? '#94a3b8' : '#64748b'
    return edges
      .filter((conn) => visibleIds.has(conn.from_node_id) && visibleIds.has(conn.to_node_id))
      .map((conn, idx) => {
        const bothDirect = directIdSet.has(conn.from_node_id) && directIdSet.has(conn.to_node_id)
        return {
          id: `${conn.id || 'conn'}-${idx}`,
          source: conn.from_node_id,
          target: conn.to_node_id,
          label: conn.label ?? undefined,
          markerEnd: { type: MarkerType.ArrowClosed },
          style: bothDirect
            ? { stroke: strokeColor, strokeWidth: 2 }
            : { stroke: strokeColor, strokeWidth: 1.5, strokeDasharray: '5 4' },
        }
      })
  }, [directIdSet, edges, participants, theme])

  const handleNodesChange: OnNodesChange<ImpactNeighborFlowNode> = useCallback((changes) => {
    setNodes((prevNodes) => changes.applyTo(prevNodes))
  }, [])

  const handleNodeClick = useCallback(
    (_event: ReactMouseEvent, node: ImpactNeighborFlowNode) => {
      onSelect({ kind: 'component', partId: node.id })
    },
    [onSelect],
  )

  const contextValue = useMemo<ImpactGraphContextValue>(
    () => ({
      locale,
      selectedPartId: selection?.kind === 'component' ? selection.partId : null,
    }),
    [locale, selection],
  )

  return (
    <div className="impact-diagram-box">
      <ImpactGraphContext.Provider value={contextValue}>
        <ReactFlow
          nodes={nodes}
          edges={flowEdges}
          nodeTypes={impactNodeTypes}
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
            </div>
          </Panel>
        </ReactFlow>
      </ImpactGraphContext.Provider>
    </div>
  )
}

/**
 * Interactive 1-hop neighborhood diagram rendering directly impacted components and connected neighbors.
 */
// @func FUNC-UI-0003
export function ImpactNeighborhoodDiagram({
  directComponents,
  indirectComponents,
  edges,
  locale,
  theme,
  selection,
  onSelect,
}: ImpactNeighborhoodDiagramProps) {
  const { participants, directIdSet, graphKey } = useMemo(() => {
    const directIds = new Set(directComponents.map((c) => c.id))
    const list: ParticipatingPart[] = directComponents.map((part) => ({
      part,
      role: 'direct',
    }))
    const seen = new Set<string>(directIds)

    for (const item of indirectComponents) {
      if (!seen.has(item.component.id)) {
        seen.add(item.component.id)
        list.push({ part: item.component, role: 'indirect' })
      }
    }

    const nodeSig = list
      .map((p) => `${p.role}:${p.part.id}:${p.part.status}`)
      .sort()
      .join('|')
    const edgeSig = edges
      .map((e) => `${e.from_node_id}->${e.to_node_id}:${e.id}`)
      .sort()
      .join('|')

    return {
      participants: list,
      directIdSet: directIds,
      graphKey: `${nodeSig}::${edgeSig}`,
    }
  }, [directComponents, edges, indirectComponents])

  if (participants.length === 0) {
    return null
  }

  return (
    <ImpactNeighborhoodCanvas
      key={graphKey}
      participants={participants}
      directIdSet={directIdSet}
      edges={edges}
      locale={locale}
      theme={theme}
      selection={selection}
      onSelect={onSelect}
    />
  )
}
