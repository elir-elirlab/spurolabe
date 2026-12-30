import dagre from '@dagrejs/dagre'
import type { IRBehaviorMachine } from '../types/ir'
import type { DiagramDirection } from './overviewContext'
import type { StateFlowNodeType } from './StateFlowNode'

const STATE_NODE_WIDTH = 210
const STATE_NODE_HEIGHT = 68

/**
 * Computes initial Dagre positions once per (machine, direction) pair so dragging stays smooth.
 */
// @func FUNC-UI-0004
export function buildInitialStateNodes(
  machine: IRBehaviorMachine,
  direction: DiagramDirection = 'LR',
): StateFlowNodeType[] {
  if (machine.states.length === 0) {
    return []
  }

  const graph = new dagre.graphlib.Graph()
  graph.setDefaultEdgeLabel(() => ({}))
  graph.setGraph({
    rankdir: direction,
    nodesep: direction === 'TB' ? 54 : 42,
    ranksep: direction === 'TB' ? 74 : 90,
  })

  const stateIds = new Set(machine.states.map((s) => s.id))
  for (const st of machine.states) {
    graph.setNode(st.id, { width: STATE_NODE_WIDTH, height: STATE_NODE_HEIGHT })
  }
  for (const tr of machine.transitions) {
    if (stateIds.has(tr.from_state_id) && stateIds.has(tr.to_state_id)) {
      graph.setEdge(tr.from_state_id, tr.to_state_id)
    }
  }

  dagre.layout(graph)

  return machine.states.map((st) => {
    const pos = graph.node(st.id)
    return {
      id: st.id,
      type: 'stateNode',
      position: {
        x: (pos?.x ?? 0) - STATE_NODE_WIDTH / 2,
        y: (pos?.y ?? 0) - STATE_NODE_HEIGHT / 2,
      },
      data: { state: st },
    }
  })
}
