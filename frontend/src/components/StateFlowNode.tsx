import { memo } from 'react'
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { t } from '../i18n'
import type { IRStateNode } from '../types/ir'
import { STATUS_COLORS } from '../utils/irFormat'
import { useStateInteraction } from './overviewContext'

/**
 * Structural IR payload attached to each State node inside a behavior state machine graph.
 */
export interface StateFlowNodeData extends Record<string, unknown> {
  state: IRStateNode
}

export type StateFlowNodeType = Node<StateFlowNodeData, 'stateNode'>

/**
 * Memoized React Flow node displaying a SysML StateMachine state, initial marker, and linked FUNC ID.
 */
// @func FUNC-UI-0004
function StateFlowNodeInner({ data }: NodeProps<StateFlowNodeType>) {
  const { state } = data
  const { locale, selectedStateId, direction } = useStateInteraction()
  const isSelected = selectedStateId === state.id
  const borderColor = STATUS_COLORS[state.status]
  const targetPos = direction === 'TB' ? Position.Top : Position.Left
  const sourcePos = direction === 'TB' ? Position.Bottom : Position.Right

  return (
    <div className={`state-flow-node ${isSelected ? 'is-selected' : ''}`} style={{ borderColor }}>
      <Handle type="target" position={targetPos} className="flow-handle" />

      <div className="state-node-header">
        <span className="status-dot" style={{ backgroundColor: borderColor }} />
        <strong className="state-node-title">{state.name}</strong>
        {state.is_initial && (
          <span className="state-initial-badge">{t(locale, 'behaviors.initialBadge')}</span>
        )}
      </div>

      {state.func_id && <code className="state-func-id">{state.func_id}</code>}

      <Handle type="source" position={sourcePos} className="flow-handle" />
    </div>
  )
}

export const StateFlowNode = memo(StateFlowNodeInner)
