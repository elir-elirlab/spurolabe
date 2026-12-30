import { useCallback, useMemo, useState, type MouseEvent as ReactMouseEvent } from 'react'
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
import type { CommonIR, IRBehaviorMachine } from '../types/ir'
import type { Selection } from '../types/selection'
import { getLocalizedBehaviorName } from '../utils/localization'
import type { Theme } from '../utils/theme'
import { buildInitialStateNodes } from './behaviorLayout'
import { DiagramPicker, type DiagramPickerOption } from './DiagramPicker'
import {
  StateInteractionContext,
  type DiagramDirection,
  type StateInteractionContextValue,
} from './overviewContext'
import { StateFlowNode, type StateFlowNodeType } from './StateFlowNode'

// Keep nodeTypes at module scope so React Flow never remounts state nodes across renders.
const stateNodeTypes: NodeTypes = {
  stateNode: StateFlowNode,
}

interface BehaviorDiagramViewProps {
  ir: CommonIR
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}

function BehaviorCanvas({
  machine,
  direction,
  locale,
  theme,
  selection,
  onSelect,
}: {
  machine: IRBehaviorMachine
  direction: DiagramDirection
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}) {
  const [nodes, setNodes] = useState<StateFlowNodeType[]>(() =>
    buildInitialStateNodes(machine, direction),
  )

  const edges = useMemo<Edge[]>(() => {
    const stateIds = new Set(machine.states.map((s) => s.id))
    return machine.transitions
      .filter((tr) => stateIds.has(tr.from_state_id) && stateIds.has(tr.to_state_id))
      .map((tr, index) => ({
        id: `${tr.id || 'tr'}-${index}`,
        source: tr.from_state_id,
        target: tr.to_state_id,
        label: tr.trigger ?? tr.name ?? undefined,
        markerEnd: { type: MarkerType.ArrowClosed },
        style: { stroke: theme === 'dark' ? '#94a3b8' : '#64748b', strokeWidth: 1.5 },
      }))
  }, [machine.states, machine.transitions, theme])

  const handleNodesChange: OnNodesChange<StateFlowNodeType> = useCallback((changes) => {
    setNodes((prevNodes) => changes.applyTo(prevNodes))
  }, [])

  const handleNodeClick = useCallback(
    (_event: ReactMouseEvent, node: StateFlowNodeType) => {
      onSelect({ kind: 'state', machineId: machine.id, stateId: node.id })
    },
    [machine.id, onSelect],
  )

  const interactionValue = useMemo<StateInteractionContextValue>(
    () => ({
      locale,
      machineId: machine.id,
      selectedStateId:
        selection?.kind === 'state' && selection.machineId === machine.id
          ? selection.stateId
          : null,
      direction,
    }),
    [direction, locale, machine.id, selection],
  )

  return (
    <div className="flow-wrapper">
      <StateInteractionContext.Provider value={interactionValue}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={stateNodeTypes}
          className={theme}
          nodesDraggable
          onNodesChange={handleNodesChange}
          onNodeClick={handleNodeClick}
          fitView
        >
          <Background />
          <Controls />
        </ReactFlow>
      </StateInteractionContext.Provider>
    </div>
  )
}

function BehaviorDiagramContent({
  ir,
  locale,
  theme,
  selection,
  onSelect,
}: BehaviorDiagramViewProps) {
  const [selectedMachineId, setSelectedMachineId] = useState<string>(
    () => ir.behaviors[0]?.id ?? '',
  )
  const [direction, setDirection] = useState<DiagramDirection>('LR')

  const pickerOptions = useMemo<DiagramPickerOption[]>(
    () =>
      ir.behaviors.map((machine) => {
        const displayName = getLocalizedBehaviorName(ir, locale, machine)
        return {
          id: machine.id,
          label: displayName,
          meta: t(locale, 'behaviors.statesCount', { count: machine.states.length }),
          searchText: `${displayName} ${machine.qname}`.toLowerCase(),
        }
      }),
    [ir, locale],
  )

  if (ir.behaviors.length === 0) {
    return <div className="empty-state">{t(locale, 'behaviors.empty')}</div>
  }

  // If user selected a state from Inspector belonging to a specific machine, follow it automatically.
  const preferredId =
    selection?.kind === 'state' && ir.behaviors.some((b) => b.id === selection.machineId)
      ? selection.machineId
      : selectedMachineId
  const activeMachine = ir.behaviors.find((b) => b.id === preferredId) ?? ir.behaviors[0]

  return (
    <div className="behavior-container">
      <div className="behavior-toolbar">
        <DiagramPicker
          options={pickerOptions}
          value={activeMachine.id}
          ariaLabel={t(locale, 'behaviors.selectMachine')}
          searchPlaceholder={t(locale, 'behaviors.searchPlaceholder')}
          emptySearchMessage={t(locale, 'behaviors.noMatchingMachines')}
          locale={locale}
          onChange={setSelectedMachineId}
        />
        <div className="behavior-toolbar-right">
          <div
            className="behavior-dir-toggle"
            role="group"
            aria-label={t(locale, 'behaviors.layoutDirection')}
          >
            <button
              type="button"
              className={`filter-btn ${direction === 'LR' ? 'is-active' : ''}`}
              aria-pressed={direction === 'LR'}
              onClick={() => setDirection('LR')}
            >
              {t(locale, 'behaviors.layoutLR')}
            </button>
            <button
              type="button"
              className={`filter-btn ${direction === 'TB' ? 'is-active' : ''}`}
              aria-pressed={direction === 'TB'}
              onClick={() => setDirection('TB')}
            >
              {t(locale, 'behaviors.layoutTB')}
            </button>
          </div>

          <div className="behavior-meta">
            <span className="meta-chip">
              {t(locale, 'behaviors.statesCount', { count: activeMachine.states.length })}
            </span>
            <span className="meta-chip">
              {t(locale, 'behaviors.transitionsCount', { count: activeMachine.transitions.length })}
            </span>
          </div>
        </div>
      </div>

      <BehaviorCanvas
        key={`${ir.workspace_root}:${ir.generated_at}:${activeMachine.id}:${direction}:${locale}`}
        machine={activeMachine}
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
 * Interactive React Flow + Dagre visualization of extracted SysML StateMachines (`behaviors[]`).
 */
// @func FUNC-UI-0004
export function BehaviorDiagramView(props: BehaviorDiagramViewProps) {
  return (
    <BehaviorDiagramContent
      key={`${props.ir.workspace_root}:${props.ir.generated_at}`}
      {...props}
    />
  )
}
