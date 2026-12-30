import { memo } from 'react'
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { t } from '../i18n'
import type { IRFunctionElement, IRPartNode } from '../types/ir'
import { STATUS_COLORS } from '../utils/irFormat'
import { useOverviewInteraction } from './overviewContext'

/**
 * Structural IR payload attached to each Component node.
 * Transient UI state (selection, locale) lives in OverviewInteractionContext so nodes stay stable.
 */
export interface ComponentNodeData extends Record<string, unknown> {
  part: IRPartNode
  features: IRFunctionElement[]
}

export type ComponentFlowNode = Node<ComponentNodeData, 'component'>

/**
 * Custom React Flow node rendering a coarse-grained Component and its owned Features.
 */
// @func FUNC-UI-0004
function ComponentNodeInner({ data }: NodeProps<ComponentFlowNode>) {
  const { part, features } = data
  const { locale, selectedPartId, selectedFeatureId, onSelectFeature } = useOverviewInteraction()
  const isSelected = selectedPartId === part.id
  const borderColor = STATUS_COLORS[part.status]

  return (
    <div className={`component-node ${isSelected ? 'is-selected' : ''}`} style={{ borderColor }}>
      <Handle type="target" position={Position.Left} className="flow-handle" />

      <div className="component-node-header">
        <span className="status-dot" style={{ backgroundColor: borderColor }} />
        <strong className="component-node-title">{part.name}</strong>
        {part.ports.length > 0 && (
          <span className="component-port-count">
            {t(locale, 'overview.portsCount', { count: part.ports.length })}
          </span>
        )}
      </div>

      {part.description && <p className="component-node-desc">{part.description}</p>}

      {features.length > 0 && (
        <ul className="component-feature-list">
          {features.map((feat) => {
            const featColor = STATUS_COLORS[feat.overall_status]
            const featSelected = selectedFeatureId === feat.func_id
            return (
              <li key={feat.func_id}>
                <button
                  type="button"
                  className={`feature-pill nodrag ${featSelected ? 'is-selected' : ''}`}
                  title={feat.title}
                  onClick={(event) => {
                    // Prevent React Flow node click from overriding feature selection.
                    event.stopPropagation()
                    onSelectFeature(feat.func_id)
                  }}
                >
                  <span className="feature-pill-head">
                    <span className="status-dot" style={{ backgroundColor: featColor }} />
                    <code className="feature-id">{feat.func_id}</code>
                    {feat.kind === 'part' && (
                      <span className="direct-badge">{t(locale, 'overview.directBadge')}</span>
                    )}
                  </span>
                  <span className="feature-title">{feat.title}</span>
                </button>
              </li>
            )
          })}
        </ul>
      )}

      <Handle type="source" position={Position.Right} className="flow-handle" />
    </div>
  )
}

// Memoize custom node so React Flow avoids re-rendering unchanged component cards during drag.
export const ComponentNode = memo(ComponentNodeInner)
