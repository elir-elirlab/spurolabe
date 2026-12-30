import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { t, type MessageKey } from '../i18n'
import type { IRActivityFlow, IRActor, IRRequirement, IRUseCase } from '../types/ir'
import { STATUS_COLORS } from '../utils/irFormat'
import { useUseCaseInteraction } from './overviewContext'

export type ActorFlowNodeData = {
  actor: IRActor
  visibleUcCount: number
}

export type UseCaseFlowNodeData = {
  useCase: IRUseCase
  isPrimary?: boolean
}

export type SystemBoundaryNodeData = {
  label: string
}

export type UseCaseReqFlowNodeData = {
  requirement: IRRequirement
}

export type UseCaseActivityFlowNodeData = {
  activity: IRActivityFlow
}

export type ActorFlowNodeType = Node<ActorFlowNodeData, 'actorNode'>
export type UseCaseFlowNodeType = Node<UseCaseFlowNodeData, 'useCaseNode'>
export type SystemBoundaryNodeType = Node<SystemBoundaryNodeData, 'systemBoundary'>
export type UseCaseReqFlowNodeType = Node<UseCaseReqFlowNodeData, 'ucReqNode'>
export type UseCaseActivityFlowNodeType = Node<UseCaseActivityFlowNodeData, 'ucActivityNode'>
export type UseCaseDiagramNode =
  | ActorFlowNodeType
  | UseCaseFlowNodeType
  | SystemBoundaryNodeType
  | UseCaseReqFlowNodeType
  | UseCaseActivityFlowNodeType

/**
 * Self-contained stick-figure Actor node for the per-UseCase focus diagram.
 */
// @func FUNC-UI-0004
export function ActorFlowNode({ data }: NodeProps<ActorFlowNodeType>) {
  const { actor, visibleUcCount } = data
  const { locale, selectedActorId } = useUseCaseInteraction()
  const selected = selectedActorId === actor.id
  return (
    <div className={`uc-actor-node ${selected ? 'is-selected' : ''}`}>
      <svg
        className="uc-actor-icon"
        viewBox="0 0 24 28"
        width={24}
        height={28}
        aria-hidden="true"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <circle cx="12" cy="5.5" r="3.5" />
        <path d="M12 9v9" />
        <path d="M5 13h14" />
        <path d="M12 18l-5 8" />
        <path d="M12 18l5 8" />
      </svg>
      <strong className="uc-actor-name">{actor.name}</strong>
      <span className="uc-actor-count">
        {t(locale, 'useCases.actorUcCount', { count: visibleUcCount })}
      </span>
      <Handle type="source" position={Position.Right} className="port-handle" />
    </div>
  )
}

/**
 * Rounded UseCase card node showing UC ID, V&V status, title, optional objective, and counts.
 */
// @func FUNC-UI-0004
export function UseCaseFlowNode({ data }: NodeProps<UseCaseFlowNodeType>) {
  const { useCase, isPrimary = false } = data
  const { locale, selectedUcId } = useUseCaseInteraction()
  const selected = selectedUcId === useCase.uc_id
  const statusColor = STATUS_COLORS[useCase.overall_status]
  const statusLabel = t(locale, `status.${useCase.overall_status}` as MessageKey)

  return (
    <div
      className={`uc-card-node ${isPrimary ? 'is-primary' : 'is-included'} ${selected ? 'is-selected' : ''} ${useCase.review_status === 'inferred' ? 'is-inferred' : ''}`}
      style={{ borderLeftColor: statusColor }}
    >
      <Handle id="left" type="target" position={Position.Left} className="port-handle" />
      <Handle id="top" type="target" position={Position.Top} className="port-handle" />
      <div className="uc-card-top">
        <code className="uc-card-id">{useCase.uc_id}</code>
        <span className="uc-card-badges">
          {useCase.review_status === 'inferred' && (
            <span className="inferred-badge compact">{t(locale, 'review.inferredBadge')}</span>
          )}
          <span
            className="status-dot"
            style={{ backgroundColor: statusColor }}
            title={statusLabel}
            aria-label={statusLabel}
          />
        </span>
      </div>
      <div className="uc-card-title">{useCase.title}</div>
      {isPrimary && useCase.objective && (
        <div className="uc-card-objective">{useCase.objective}</div>
      )}
      <div className="uc-card-meta">
        <span>{t(locale, 'useCases.reqCount', { count: useCase.allocated_req_ids.length })}</span>
        {useCase.activity_ids.length > 0 && (
          <span>{t(locale, 'useCases.flowCount', { count: useCase.activity_ids.length })}</span>
        )}
      </div>
      <Handle id="right" type="source" position={Position.Right} className="port-handle" />
      <Handle id="bottom" type="source" position={Position.Bottom} className="port-handle" />
    </div>
  )
}

/**
 * Labeled dashed boundary frame grouping the focused UseCase and its included UseCases.
 */
// @func FUNC-UI-0004
export function SystemBoundaryNode({ data }: NodeProps<SystemBoundaryNodeType>) {
  return (
    <div className="uc-system-boundary" aria-hidden="true">
      <span className="uc-system-boundary-label">{data.label}</span>
    </div>
  )
}

/**
 * Compact linked Requirement node placed in the right column of the UseCase focus diagram.
 */
// @func FUNC-UI-0004
export function UseCaseReqFlowNode({ data }: NodeProps<UseCaseReqFlowNodeType>) {
  const { requirement } = data
  const { locale, selectedReqId } = useUseCaseInteraction()
  const selected = selectedReqId === requirement.req_id
  const statusColor = STATUS_COLORS[requirement.overall_status]
  const statusLabel = t(locale, `status.${requirement.overall_status}` as MessageKey)

  return (
    <div
      className={`uc-req-node ${selected ? 'is-selected' : ''}`}
      style={{ borderLeftColor: statusColor }}
    >
      <Handle type="target" position={Position.Left} className="port-handle" />
      <div className="uc-node-head">
        <span className="uc-node-badge is-req">{t(locale, 'useCases.reqBadge')}</span>
        <code className="uc-card-id">{requirement.req_id}</code>
        <span
          className="status-dot"
          style={{ backgroundColor: statusColor }}
          title={statusLabel}
          aria-label={statusLabel}
        />
      </div>
      <div className="uc-node-title">{requirement.title}</div>
    </div>
  )
}

/**
 * Compact linked Activity Flow node placed in the right column of the UseCase focus diagram.
 */
// @func FUNC-UI-0004
export function UseCaseActivityFlowNode({ data }: NodeProps<UseCaseActivityFlowNodeType>) {
  const { activity } = data
  const { locale, selectedActivityId } = useUseCaseInteraction()
  const selected = selectedActivityId === activity.id

  return (
    <div className={`uc-activity-node ${selected ? 'is-selected' : ''}`}>
      <Handle type="target" position={Position.Left} className="port-handle" />
      <div className="uc-node-head">
        <span className="uc-node-badge is-flow">
          <svg
            width="11"
            height="11"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <circle cx="3" cy="8" r="2" />
            <circle cx="13" cy="8" r="2" />
            <path d="M5 8h6" />
          </svg>
          {t(locale, 'useCases.flowBadge')}
        </span>
        <span className="uc-card-id">
          {t(locale, 'activities.nodesCount', { count: activity.nodes.length })}
        </span>
      </div>
      <div className="uc-node-title">{activity.name}</div>
    </div>
  )
}
