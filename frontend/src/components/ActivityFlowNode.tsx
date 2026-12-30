import { memo } from 'react'
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { t, type MessageKey } from '../i18n'
import type { IRActivityNode } from '../types/ir'
import { STATUS_COLORS } from '../utils/irFormat'
import { useActivityInteraction } from './overviewContext'

/**
 * Structural IR payload attached to each node inside an Activity Flow graph.
 */
export interface ActivityFlowNodeData extends Record<string, unknown> {
  activityNode: IRActivityNode
}

export type ActivityFlowNodeType = Node<ActivityFlowNodeData, 'activityNode'>

/**
 * Memoized React Flow node rendering all 7 SysML v2 Level-2 activity node kinds:
 * - action: Rounded card with component badge, optional FUNC-ID, title, and V&V status dot
 * - decision / merge: Diamond shape for conditional branching and merging
 * - fork / join: Synchronization bar for parallel split/join
 * - start / end: Filled start circle / double-ring terminal circle
 */
// @func FUNC-UI-0004
function ActivityFlowNodeInner({ data }: NodeProps<ActivityFlowNodeType>) {
  const { activityNode } = data
  const { locale, selectedNodeId, selectedFeatureId, direction, componentNames, nodeRoles } =
    useActivityInteraction()

  const isSelected =
    selectedNodeId === activityNode.id ||
    (activityNode.func_id !== null && selectedFeatureId === activityNode.func_id)
  const targetPos = direction === 'TB' ? Position.Top : Position.Left
  const sourcePos = direction === 'TB' ? Position.Bottom : Position.Right

  if (activityNode.node_kind === 'start') {
    return (
      <div
        className={`activity-node activity-node-start ${isSelected ? 'is-selected' : ''}`}
        title={t(locale, 'activities.nodeKind.start')}
      >
        <div className="activity-start-circle" />
        <Handle type="source" position={sourcePos} className="flow-handle" />
      </div>
    )
  }

  if (activityNode.node_kind === 'end') {
    return (
      <div
        className={`activity-node activity-node-end ${isSelected ? 'is-selected' : ''}`}
        title={t(locale, 'activities.nodeKind.end')}
      >
        <Handle type="target" position={targetPos} className="flow-handle" />
        <div className="activity-end-outer">
          <div className="activity-end-inner" />
        </div>
      </div>
    )
  }

  if (activityNode.node_kind === 'decision' || activityNode.node_kind === 'merge') {
    const kindLabel = t(locale, `activities.nodeKind.${activityNode.node_kind}` as MessageKey)
    return (
      <div
        className={`activity-node activity-node-diamond activity-node-${activityNode.node_kind} ${
          isSelected ? 'is-selected' : ''
        }`}
        title={`${kindLabel}: ${activityNode.name}`}
      >
        <Handle type="target" position={targetPos} className="flow-handle" />
        <svg className="activity-diamond-svg" viewBox="0 0 100 100" aria-hidden="true">
          <polygon points="50,4 96,50 50,96 4,50" className="activity-diamond-shape" />
          {activityNode.node_kind === 'decision' ? (
            <text x="50" y="56" textAnchor="middle" className="activity-diamond-glyph">
              ?
            </text>
          ) : (
            <text x="50" y="56" textAnchor="middle" className="activity-diamond-glyph">
              +
            </text>
          )}
        </svg>
        <span className="activity-node-caption">{activityNode.name}</span>
        <Handle type="source" position={sourcePos} className="flow-handle" />
      </div>
    )
  }

  if (activityNode.node_kind === 'fork' || activityNode.node_kind === 'join') {
    const kindLabel = t(locale, `activities.nodeKind.${activityNode.node_kind}` as MessageKey)
    return (
      <div
        className={`activity-node activity-node-bar is-${direction.toLowerCase()} ${
          isSelected ? 'is-selected' : ''
        }`}
        title={`${kindLabel}: ${activityNode.name}`}
      >
        <Handle type="target" position={targetPos} className="flow-handle" />
        <div className="activity-sync-bar" />
        <span className="activity-node-caption">{activityNode.name}</span>
        <Handle type="source" position={sourcePos} className="flow-handle" />
      </div>
    )
  }

  // Standard action node (linked to an existing FUNC or a local untagged action).
  const borderColor = STATUS_COLORS[activityNode.status]
  const impactRole = nodeRoles?.[activityNode.id]
  const compName = activityNode.owner_component_id
    ? (componentNames[activityNode.owner_component_id] ??
      activityNode.owner_component_id.split('::').pop())
    : null

  return (
    <div
      className={`activity-node activity-node-action ${
        impactRole ? `is-impact-${impactRole}` : ''
      } ${isSelected ? 'is-selected' : ''}`}
      style={{ borderColor }}
    >
      <Handle type="target" position={targetPos} className="flow-handle" />

      <div className="activity-action-top">
        <span className="status-dot" style={{ backgroundColor: borderColor }} />
        {impactRole && (
          <span
            className={`impact-role-badge ${impactRole === 'direct' ? 'is-direct' : 'is-indirect'}`}
          >
            {t(
              locale,
              impactRole === 'direct'
                ? 'impact.roleDirect'
                : impactRole === 'upstream'
                  ? 'impact.roleIndirectUpstream'
                  : 'impact.roleIndirectDownstream',
            )}
          </span>
        )}
        {compName && <span className="activity-comp-badge">{compName}</span>}
        {activityNode.func_id && <code className="activity-func-id">{activityNode.func_id}</code>}
      </div>
      <div className="activity-action-title">{activityNode.name}</div>

      <Handle type="source" position={sourcePos} className="flow-handle" />
    </div>
  )
}

export const ActivityFlowNode = memo(ActivityFlowNodeInner)
