import { createContext, useContext } from 'react'
import type { Locale } from '../i18n'
import type { ActivityImpactRole } from '../utils/impactAnalysis'

/**
 * UI interaction state shared with System Overview custom nodes.
 * Keeping locale and selection in Context avoids recreating React Flow node arrays on UI clicks.
 */
export interface OverviewInteractionContextValue {
  locale: Locale
  selectedPartId: string | null
  selectedFeatureId: string | null
  onSelectFeature: (funcId: string) => void
}

export const OverviewInteractionContext = createContext<OverviewInteractionContextValue>({
  locale: 'en',
  selectedPartId: null,
  selectedFeatureId: null,
  onSelectFeature: () => {},
})

/**
 * Reads current locale, selection, and feature-selection callback inside a custom node.
 */
// @func FUNC-UI-0004
export function useOverviewInteraction(): OverviewInteractionContextValue {
  return useContext(OverviewInteractionContext)
}

/**
 * Layout direction for directed React Flow diagrams (left-to-right or top-to-bottom).
 */
export type DiagramDirection = 'LR' | 'TB'

/**
 * UI interaction state shared with State Machine diagram custom nodes.
 */
export interface StateInteractionContextValue {
  locale: Locale
  machineId: string | null
  selectedStateId: string | null
  direction: DiagramDirection
}

export const StateInteractionContext = createContext<StateInteractionContextValue>({
  locale: 'en',
  machineId: null,
  selectedStateId: null,
  direction: 'LR',
})

/**
 * Reads current locale, direction, and active state selection inside a StateFlowNode.
 */
export function useStateInteraction(): StateInteractionContextValue {
  return useContext(StateInteractionContext)
}

/**
 * UI interaction state shared with Impact Neighborhood diagram custom nodes.
 */
export interface ImpactGraphContextValue {
  locale: Locale
  selectedPartId: string | null
}

export const ImpactGraphContext = createContext<ImpactGraphContextValue>({
  locale: 'en',
  selectedPartId: null,
})

/**
 * Reads current locale and selected component ID inside an ImpactNeighborNode.
 */
// @func FUNC-UI-0003
export function useImpactGraphInteraction(): ImpactGraphContextValue {
  return useContext(ImpactGraphContext)
}

/**
 * UI interaction state shared with Activity Flow diagram custom nodes.
 */
export interface ActivityInteractionContextValue {
  locale: Locale
  activityId: string | null
  selectedNodeId: string | null
  selectedFeatureId: string | null
  direction: DiagramDirection
  componentNames: Record<string, string>
  nodeRoles?: Record<string, ActivityImpactRole>
}

export const ActivityInteractionContext = createContext<ActivityInteractionContextValue>({
  locale: 'en',
  activityId: null,
  selectedNodeId: null,
  selectedFeatureId: null,
  direction: 'LR',
  componentNames: {},
})

/**
 * Reads current locale, selection, direction, and component names inside an ActivityFlowNode.
 */
export function useActivityInteraction(): ActivityInteractionContextValue {
  return useContext(ActivityInteractionContext)
}

/**
 * UI interaction state shared with Use Case diagram custom nodes.
 * Keeping locale and selection in Context avoids recreating React Flow node arrays on UI clicks.
 */
export interface UseCaseInteractionContextValue {
  locale: Locale
  selectedActorId: string | null
  selectedUcId: string | null
  selectedReqId: string | null
  selectedActivityId: string | null
}

export const UseCaseInteractionContext = createContext<UseCaseInteractionContextValue>({
  locale: 'en',
  selectedActorId: null,
  selectedUcId: null,
  selectedReqId: null,
  selectedActivityId: null,
})

/**
 * Reads current locale and active selection IDs inside Use Case diagram custom nodes.
 */
// @func FUNC-UI-0004
export function useUseCaseInteraction(): UseCaseInteractionContextValue {
  return useContext(UseCaseInteractionContext)
}
