import { memo } from 'react'
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { t } from '../i18n'
import type { IRPartNode } from '../types/ir'
import { STATUS_COLORS } from '../utils/irFormat'
import { useImpactGraphInteraction } from './overviewContext'

/**
 * Structural IR payload for a component displayed in the 1-hop Impact Neighborhood diagram.
 */
export interface ImpactNeighborNodeData extends Record<string, unknown> {
  part: IRPartNode
  role: 'direct' | 'indirect'
}

export type ImpactNeighborFlowNode = Node<ImpactNeighborNodeData, 'impactNeighbor'>

/**
 * Memoized React Flow node distinguishing directly impacted components from 1-hop connected neighbors.
 */
// @func FUNC-UI-0003
function ImpactNeighborNodeInner({ data }: NodeProps<ImpactNeighborFlowNode>) {
  const { part, role } = data
  const { locale, selectedPartId } = useImpactGraphInteraction()
  const isSelected = selectedPartId === part.id
  const borderColor = STATUS_COLORS[part.status]

  return (
    <div
      className={`impact-neighbor-node is-${role} ${isSelected ? 'is-selected' : ''}`}
      style={{ borderColor }}
    >
      <Handle type="target" position={Position.Left} className="flow-handle" />

      <div className="impact-neighbor-head">
        <span className="status-dot" style={{ backgroundColor: borderColor }} />
        <span className={`impact-role-badge is-${role}`}>
          {t(locale, role === 'direct' ? 'impact.roleDirect' : 'impact.roleIndirect')}
        </span>
      </div>

      <strong className="impact-neighbor-name">{part.name}</strong>
      <span className="impact-neighbor-meta">
        {t(locale, 'overview.featuresCount', { count: part.owned_func_ids.length })}
      </span>

      <Handle type="source" position={Position.Right} className="flow-handle" />
    </div>
  )
}

export const ImpactNeighborNode = memo(ImpactNeighborNodeInner)
