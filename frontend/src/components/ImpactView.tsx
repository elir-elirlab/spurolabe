import { useMemo, useState } from 'react'
import { t, type Locale, type MessageKey } from '../i18n'
import type { CommonIR } from '../types/ir'
import type { Selection } from '../types/selection'
import { buildFallbackArchitecture, DECISION_STATUS_COLORS, STATUS_COLORS } from '../utils/irFormat'
import type { Theme } from '../utils/theme'
import {
  analyzeGitImpact,
  analyzeTargetImpact,
  type ImpactedFunctionNode,
  type ImpactedRequirementNode,
  type ImpactMode,
  type WhatIfTarget,
} from '../utils/impactAnalysis'
import { ChangedFileTree } from './ChangedFileTree'
import { ImpactActivityGraph } from './ImpactActivityGraph'
import { ImpactKindBadge } from './ImpactKindBadge'
import { TestOutcomeBadges } from './TestOutcomeBadges'
import { ImpactNeighborhoodDiagram } from './ImpactNeighborhoodDiagram'
import { WhatIfTargetPicker, type WhatIfOption } from './WhatIfTargetPicker'

interface ImpactViewProps {
  ir: CommonIR
  baseIr?: CommonIR
  locale: Locale
  theme: Theme
  selection: Selection | null
  onSelect: (selection: Selection) => void
}

/**
 * Build the flat list of selectable What-If targets across components, functions, and requirements.
 */
function buildWhatIfOptions(ir: CommonIR, baseIr?: CommonIR): WhatIfOption[] {
  const options: WhatIfOption[] = []
  const { architecture } = buildFallbackArchitecture(ir)
  const basePartNameById = new Map((baseIr?.architecture.nodes ?? []).map((n) => [n.id, n.name]))
  const baseFuncTitleById = new Map((baseIr?.functions ?? []).map((f) => [f.func_id, f.title]))
  const baseReqTitleById = new Map((baseIr?.requirements ?? []).map((r) => [r.req_id, r.title]))
  const connectedIds = new Set<string>()
  for (const conn of architecture.connections) {
    connectedIds.add(conn.from_node_id)
    connectedIds.add(conn.to_node_id)
  }
  const filteredParts = architecture.nodes.filter(
    (n) => n.children_ids.length === 0 || connectedIds.has(n.id),
  )
  const visibleParts = filteredParts.length > 0 ? filteredParts : architecture.nodes
  for (const part of visibleParts) {
    const baseName = basePartNameById.get(part.id) ?? ''
    options.push({
      kind: 'component',
      id: part.id,
      title: part.name,
      searchText: `${part.name} ${baseName} ${part.id}`.toLowerCase(),
    })
  }

  for (const fn of ir.functions) {
    const baseTitle = baseFuncTitleById.get(fn.func_id) ?? ''
    options.push({
      kind: 'feature',
      id: fn.func_id,
      code: fn.func_id,
      title: fn.title,
      searchText: `${fn.func_id} ${fn.title} ${baseTitle}`.toLowerCase(),
    })
  }

  for (const req of ir.requirements) {
    const baseTitle = baseReqTitleById.get(req.req_id) ?? ''
    options.push({
      kind: 'requirement',
      id: req.req_id,
      code: req.req_id,
      title: req.title,
      searchText: `${req.req_id} ${req.title} ${baseTitle}`.toLowerCase(),
    })
  }

  const baseUcTitleById = new Map((baseIr?.use_cases ?? []).map((u) => [u.uc_id, u.title]))
  for (const uc of ir.use_cases) {
    const baseTitle = baseUcTitleById.get(uc.uc_id) ?? ''
    options.push({
      kind: 'use_case',
      id: uc.uc_id,
      code: uc.uc_id,
      title: uc.title,
      searchText: `${uc.uc_id} ${uc.title} ${baseTitle}`.toLowerCase(),
    })
  }

  return options
}

function detectInitialTarget(options: WhatIfOption[]): WhatIfTarget {
  const first = options[0]
  return first ? { kind: first.kind, id: first.id } : { kind: 'requirement', id: '' }
}

interface GitChangedSets {
  funcIds: ReadonlySet<string>
  reqIds: ReadonlySet<string>
  testIds: ReadonlySet<string>
}

function RequirementBranch({
  node,
  locale,
  selection,
  simTarget,
  gitChanged,
  onSelect,
}: {
  node: ImpactedRequirementNode
  locale: Locale
  selection: Selection | null
  simTarget: WhatIfTarget | null
  gitChanged: GitChangedSets | null
  onSelect: (selection: Selection) => void
}) {
  const { requirement: req, ancestors, testCases, matchedFiles } = node
  const isSelected = selection?.kind === 'requirement' && selection.reqId === req.req_id
  const isSimTarget =
    simTarget?.kind === 'requirement' &&
    (simTarget.id === req.req_id || ancestors.some((a) => a.req_id === simTarget.id))
  const isGitChanged = Boolean(gitChanged?.reqIds.has(req.req_id))
  const color = STATUS_COLORS[req.overall_status]
  const ancestorTrail =
    ancestors.length > 0
      ? ancestors
          .slice()
          .reverse()
          .map((a) => a.req_id)
          .join(' / ')
      : null

  return (
    <div className="impact-req-branch">
      <button
        type="button"
        className={`impact-node-btn is-req ${isSimTarget ? 'is-sim-target' : ''} ${
          isGitChanged ? 'is-git-changed' : ''
        } ${isSelected ? 'is-selected' : ''}`}
        onClick={() => onSelect({ kind: 'requirement', reqId: req.req_id })}
      >
        <span className="status-dot" style={{ backgroundColor: color }} />
        <ImpactKindBadge kind="requirement" locale={locale} />
        {isSimTarget && (
          <span className="impact-sim-badge">{t(locale, 'impact.simTargetBadge')}</span>
        )}
        {isGitChanged && (
          <span className="impact-changed-badge">{t(locale, 'impact.gitChangedBadge')}</span>
        )}
        <code className="impact-node-id">{req.req_id}</code>
        <span className="impact-node-title">{req.title}</span>
        {matchedFiles.map((file) => (
          <span key={file} className="meta-chip">
            {file}
          </span>
        ))}
        {ancestorTrail && <span className="impact-ancestor-trail">{ancestorTrail}</span>}
        <span className="status-pill compact" style={{ borderColor: color, color }}>
          {t(locale, `status.${req.overall_status}` as MessageKey)}
        </span>
      </button>

      {testCases.length > 0 && (
        <ul className="impact-children">
          {testCases.map((tc) => {
            const tcSelected = selection?.kind === 'testCase' && selection.testId === tc.test_id
            const isTestChanged = Boolean(gitChanged?.testIds.has(tc.test_id))
            return (
              <li key={`${req.req_id}:${tc.test_id}`}>
                <button
                  type="button"
                  className={`impact-node-btn is-test ${
                    isTestChanged ? 'is-git-changed' : ''
                  } ${tcSelected ? 'is-selected' : ''}`}
                  onClick={() => onSelect({ kind: 'testCase', testId: tc.test_id })}
                >
                  <ImpactKindBadge kind="test" locale={locale} />
                  {isTestChanged && (
                    <span className="impact-changed-badge">
                      {t(locale, 'impact.gitChangedBadge')}
                    </span>
                  )}
                  <code className="impact-node-id">{tc.symbol}</code>
                  <span className="impact-node-sub">{tc.file}</span>
                  <TestOutcomeBadges tc={tc} locale={locale} />
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

function FunctionBranch({
  fnNode,
  locale,
  selection,
  simTarget,
  gitChanged,
  onSelect,
}: {
  fnNode: ImpactedFunctionNode
  locale: Locale
  selection: Selection | null
  simTarget: WhatIfTarget | null
  gitChanged: GitChangedSets | null
  onSelect: (selection: Selection) => void
}) {
  const { func, matchedFiles, requirements } = fnNode
  const isSelected = selection?.kind === 'feature' && selection.funcId === func.func_id
  const isSimTarget = simTarget?.kind === 'feature' && simTarget.id === func.func_id
  const isGitChanged = Boolean(gitChanged?.funcIds.has(func.func_id))
  const color = STATUS_COLORS[func.overall_status]

  return (
    <div className="impact-func-branch">
      <button
        type="button"
        className={`impact-node-btn is-func ${isSimTarget ? 'is-sim-target' : ''} ${
          isGitChanged ? 'is-git-changed' : ''
        } ${isSelected ? 'is-selected' : ''}`}
        onClick={() => onSelect({ kind: 'feature', funcId: func.func_id })}
      >
        <span className="status-dot" style={{ backgroundColor: color }} />
        <ImpactKindBadge kind="function" locale={locale} />
        {isSimTarget && (
          <span className="impact-sim-badge">{t(locale, 'impact.simTargetBadge')}</span>
        )}
        {isGitChanged && (
          <span className="impact-changed-badge">{t(locale, 'impact.gitChangedBadge')}</span>
        )}
        <code className="impact-node-id">{func.func_id}</code>
        <span className="impact-node-title">{func.title}</span>
        {matchedFiles.map((file) => (
          <span key={file} className="meta-chip">
            {file}
          </span>
        ))}
      </button>

      {requirements.length > 0 && (
        <div className="impact-children">
          {requirements.map((reqNode) => (
            <RequirementBranch
              key={`${func.func_id}:${reqNode.requirement.req_id}`}
              node={reqNode}
              locale={locale}
              selection={selection}
              simTarget={simTarget}
              gitChanged={gitChanged}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
    </div>
  )
}

function ImpactViewContent({ ir, baseIr, locale, theme, selection, onSelect }: ImpactViewProps) {
  const gitChangedCount = ir.provenance.git_changed_files.length
  const allWhatIfOptions = useMemo(() => buildWhatIfOptions(ir, baseIr), [baseIr, ir])
  const componentNames = useMemo(() => {
    const map: Record<string, string> = {}
    for (const part of ir.architecture.nodes) {
      map[part.id] = part.name
    }
    return map
  }, [ir.architecture.nodes])
  const [mode, setMode] = useState<ImpactMode>(() => (gitChangedCount > 0 ? 'git' : 'whatif'))
  const [target, setTarget] = useState<WhatIfTarget>(() => detectInitialTarget(allWhatIfOptions))
  const activeSimTarget: WhatIfTarget | null = mode === 'whatif' ? target : null

  const report = useMemo(() => {
    if (mode === 'git') {
      return analyzeGitImpact(ir)
    }
    return analyzeTargetImpact(ir, target)
  }, [ir, mode, target])

  const activeGitChanged = useMemo<GitChangedSets | null>(() => {
    if (mode !== 'git') {
      return null
    }
    return {
      funcIds: new Set(report.changedFuncIds),
      reqIds: new Set(report.changedReqIds),
      testIds: new Set(report.changedTestIds),
    }
  }, [mode, report.changedFuncIds, report.changedReqIds, report.changedTestIds])

  return (
    <div className="panel-scroll impact-view">
      {/* Tier 1: Analysis Mode Switcher */}
      <div className="impact-toolbar">
        <div className="impact-mode-tabs">
          <button
            type="button"
            className={`filter-btn ${mode === 'git' ? 'is-active' : ''}`}
            onClick={() => setMode('git')}
          >
            {t(locale, 'impact.modeGit', { count: gitChangedCount })}
          </button>
          <button
            type="button"
            className={`filter-btn ${mode === 'whatif' ? 'is-active' : ''}`}
            onClick={() => setMode('whatif')}
          >
            {t(locale, 'impact.modeWhatIf')}
          </button>
        </div>

        {mode === 'git' && (
          <span className="meta-chip">
            {ir.provenance.git_base_ref
              ? t(locale, 'impact.gitBaseRef', { ref: ir.provenance.git_base_ref })
              : t(locale, 'impact.gitWorkingTree')}
          </span>
        )}
      </div>

      {/* Tier 2: Dedicated What-If Target Selector Panel */}
      {mode === 'whatif' && (
        <WhatIfTargetPicker
          options={allWhatIfOptions}
          value={target}
          locale={locale}
          onChange={setTarget}
        />
      )}

      {/* Changed File List / Empty Git Changes Notice */}
      {mode === 'git' && report.changedFiles.length === 0 && (
        <div className="info-banner impact-banner">{t(locale, 'impact.noGitChanges')}</div>
      )}

      {mode === 'git' && report.changedFiles.length > 0 && (
        <ChangedFileTree
          title={t(locale, 'impact.changedFilesTitle')}
          countBadge={report.changedFiles.length}
          ariaLabel={t(locale, 'impact.changedFilesTitle')}
          files={report.changedFiles}
          fileStatuses={report.fileStatuses}
          workspaceRoot={ir.workspace_root}
          locale={locale}
        />
      )}

      {/* Impact Summary Section */}
      <section className="summary-section">
        <h3 className="summary-section-title">{t(locale, 'impact.summaryTitle')}</h3>
        <div className="impact-kpi-strip">
          <div className="impact-kpi-item">
            <span className="impact-kpi-label">{t(locale, 'impact.kpiComponents')}</span>
            <strong className="impact-kpi-val">{report.counts.components}</strong>
          </div>
          <div className="impact-kpi-item">
            <span className="impact-kpi-label">{t(locale, 'impact.kpiFunctions')}</span>
            <strong className="impact-kpi-val">{report.counts.functions}</strong>
          </div>
          <div className="impact-kpi-item">
            <span className="impact-kpi-label">{t(locale, 'impact.kpiRequirements')}</span>
            <strong className="impact-kpi-val">{report.counts.requirements}</strong>
          </div>
          <div className="impact-kpi-item">
            <span className="impact-kpi-label">{t(locale, 'impact.kpiTests')}</span>
            <strong className="impact-kpi-val">{report.counts.testCases}</strong>
          </div>
          <div className="impact-kpi-item">
            <span className="impact-kpi-label">{t(locale, 'impact.kpiIndirect')}</span>
            <strong className="impact-kpi-val">{report.counts.indirectComponents}</strong>
          </div>
          {mode === 'git' && (
            <div className={`impact-kpi-item ${report.counts.unmappedFiles > 0 ? 'is-note' : ''}`}>
              <span className="impact-kpi-label">{t(locale, 'impact.kpiUnmapped')}</span>
              <strong className="impact-kpi-val">{report.counts.unmappedFiles}</strong>
            </div>
          )}
        </div>
      </section>

      {/* Model file modification notice */}
      {report.matchedModelFiles.length > 0 && (
        <div className="info-banner impact-banner">
          {t(locale, 'impact.modelFilesNotice', {
            files: report.matchedModelFiles.join(', '),
          })}
        </div>
      )}

      {/* 1. Direct Impact Hierarchy Tree */}
      <section className="summary-section">
        <h3 className="summary-section-title">{t(locale, 'impact.treeTitle')}</h3>
        {report.branches.length === 0 &&
        report.unassignedFunctions.length === 0 &&
        report.orphanRequirements.length === 0 ? (
          <p className="muted">{t(locale, 'impact.treeEmpty')}</p>
        ) : (
          <div className="impact-tree">
            {report.branches.map((branch) => {
              const comp = branch.component
              const compSelected = selection?.kind === 'component' && selection.partId === comp.id
              const isSimTarget =
                activeSimTarget?.kind === 'component' && activeSimTarget.id === comp.id
              const color = STATUS_COLORS[comp.status]
              return (
                <div key={comp.id} className="impact-branch">
                  <button
                    type="button"
                    className={`impact-node-btn is-comp ${isSimTarget ? 'is-sim-target' : ''} ${
                      compSelected ? 'is-selected' : ''
                    }`}
                    onClick={() => onSelect({ kind: 'component', partId: comp.id })}
                  >
                    <span className="status-dot" style={{ backgroundColor: color }} />
                    <ImpactKindBadge kind="component" locale={locale} />
                    {isSimTarget && (
                      <span className="impact-sim-badge">{t(locale, 'impact.simTargetBadge')}</span>
                    )}
                    <strong className="impact-node-title">{comp.name}</strong>
                    <span className="status-pill compact" style={{ borderColor: color, color }}>
                      {t(locale, `status.${comp.status}` as MessageKey)}
                    </span>
                  </button>

                  {(branch.functions.length > 0 ||
                    branch.directSatisfiedRequirements.length > 0) && (
                    <div className="impact-children">
                      {branch.functions.map((fnNode) => (
                        <FunctionBranch
                          key={`${comp.id}:${fnNode.func.func_id}`}
                          fnNode={fnNode}
                          locale={locale}
                          selection={selection}
                          simTarget={activeSimTarget}
                          gitChanged={activeGitChanged}
                          onSelect={onSelect}
                        />
                      ))}

                      {branch.directSatisfiedRequirements.length > 0 && (
                        <div className="impact-direct-satisfied">
                          <span className="impact-group-label">
                            {t(locale, 'impact.directSatisfied')}
                          </span>
                          {branch.directSatisfiedRequirements.map((reqNode) => (
                            <RequirementBranch
                              key={`${comp.id}:sat:${reqNode.requirement.req_id}`}
                              node={reqNode}
                              locale={locale}
                              selection={selection}
                              simTarget={activeSimTarget}
                              gitChanged={activeGitChanged}
                              onSelect={onSelect}
                            />
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )
            })}

            {report.unassignedFunctions.length > 0 && (
              <div className="impact-branch">
                <span className="impact-group-label">
                  {t(locale, 'impact.unassignedFunctions')}
                </span>
                <div className="impact-children">
                  {report.unassignedFunctions.map((fnNode) => (
                    <FunctionBranch
                      key={`unassigned:${fnNode.func.func_id}`}
                      fnNode={fnNode}
                      locale={locale}
                      selection={selection}
                      simTarget={activeSimTarget}
                      gitChanged={activeGitChanged}
                      onSelect={onSelect}
                    />
                  ))}
                </div>
              </div>
            )}

            {report.orphanRequirements.length > 0 && (
              <div className="impact-branch">
                <span className="impact-group-label">{t(locale, 'impact.orphanRequirements')}</span>
                <div className="impact-children">
                  {report.orphanRequirements.map((reqNode) => (
                    <RequirementBranch
                      key={`orphan:${reqNode.requirement.req_id}`}
                      node={reqNode}
                      locale={locale}
                      selection={selection}
                      simTarget={activeSimTarget}
                      gitChanged={activeGitChanged}
                      onSelect={onSelect}
                    />
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      {/* 2. Indirect Impact (1-hop Connected Components + Activity Flows + Owned State Machines) */}
      <section className="summary-section">
        <h3 className="summary-section-title">{t(locale, 'impact.indirectTitle')}</h3>
        {report.indirectComponents.length === 0 &&
        report.neighborhoodEdges.length === 0 &&
        report.indirectFunctions.length === 0 &&
        report.affectedActivities.length === 0 &&
        report.affectedBehaviors.length === 0 ? (
          <p className="muted">{t(locale, 'impact.indirectEmpty')}</p>
        ) : (
          <div className="impact-indirect-wrap">
            {(report.indirectComponents.length > 0 || report.neighborhoodEdges.length > 0) && (
              <ImpactNeighborhoodDiagram
                directComponents={report.branches.map((b) => b.component)}
                indirectComponents={report.indirectComponents}
                edges={report.neighborhoodEdges}
                locale={locale}
                theme={theme}
                selection={selection}
                onSelect={onSelect}
              />
            )}

            {report.affectedActivities.length > 0 && (
              <ImpactActivityGraph
                activities={report.affectedActivities}
                directFuncIds={report.directFuncIds}
                componentNames={componentNames}
                locale={locale}
                theme={theme}
                selection={selection}
                onSelect={onSelect}
              />
            )}

            {report.affectedBehaviors.length > 0 && (
              <div className="impact-behaviors-box">
                <span className="impact-group-label">{t(locale, 'impact.behaviorsTitle')}</span>
                <div className="pill-list">
                  {report.affectedBehaviors.map((beh) => {
                    const firstState = beh.states[0]
                    return firstState ? (
                      <button
                        key={beh.id}
                        type="button"
                        className="inline-link-pill"
                        onClick={() =>
                          onSelect({ kind: 'state', machineId: beh.id, stateId: firstState.id })
                        }
                      >
                        {beh.qname.split('::').pop()} ({beh.states.length})
                      </button>
                    ) : (
                      <span key={beh.id} className="meta-chip">
                        {beh.qname.split('::').pop()}
                      </span>
                    )
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      {/* 2b. Affected Use Cases & Actors */}
      {report.affectedUseCases.length > 0 && (
        <section className="summary-section">
          <div className="summary-section-header">
            <h3 className="summary-section-title">{t(locale, 'impact.useCasesTitle')}</h3>
            <span className="meta-chip">{report.affectedUseCases.length}</span>
          </div>
          {report.affectedActors.length > 0 && (
            <div className="pill-list uc-impact-actors">
              <span className="impact-group-label">{t(locale, 'impact.actorsLabel')}</span>
              {report.affectedActors.map((actor) => (
                <button
                  key={actor.id}
                  type="button"
                  className="inline-link-pill"
                  onClick={() => onSelect({ kind: 'actor', actorId: actor.id })}
                >
                  {actor.name}
                </button>
              ))}
            </div>
          )}
          <ul className="impact-decision-list">
            {report.affectedUseCases.map((uc) => {
              const color = STATUS_COLORS[uc.overall_status]
              const isSelected = selection?.kind === 'useCase' && selection.ucId === uc.uc_id
              return (
                <li key={uc.uc_id}>
                  <button
                    type="button"
                    className={`impact-node-btn is-uc ${isSelected ? 'is-selected' : ''}`}
                    onClick={() => onSelect({ kind: 'useCase', ucId: uc.uc_id })}
                  >
                    <span className="status-dot" style={{ backgroundColor: color }} />
                    <ImpactKindBadge kind="use_case" locale={locale} />
                    <code className="impact-node-id">{uc.uc_id}</code>
                    <span className="impact-node-title">{uc.title}</span>
                    <span className="status-pill compact" style={{ borderColor: color, color }}>
                      {t(locale, `status.${uc.overall_status}` as MessageKey)}
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {/* 3. Design Decisions (ADR) to Review */}
      {report.affectedDecisions.length > 0 && (
        <section className="summary-section">
          <div className="summary-section-header">
            <h3 className="summary-section-title">{t(locale, 'impact.decisionsTitle')}</h3>
            <span className="meta-chip">{report.affectedDecisions.length}</span>
          </div>
          <ul className="impact-decision-list">
            {report.affectedDecisions.map((adr) => {
              const statusColor = DECISION_STATUS_COLORS[adr.status]
              const isSelected = selection?.kind === 'decision' && selection.adrId === adr.adr_id
              return (
                <li key={adr.adr_id}>
                  <button
                    type="button"
                    className={`decision-link-card ${isSelected ? 'is-selected' : ''}`}
                    onClick={() => onSelect({ kind: 'decision', adrId: adr.adr_id })}
                  >
                    <span className="decision-link-head">
                      <code>{adr.adr_id}</code>
                      <span
                        className="status-pill compact"
                        style={{ borderColor: statusColor, color: statusColor }}
                      >
                        {t(locale, `decisionStatus.${adr.status}` as MessageKey)}
                      </span>
                      <strong className="decision-link-title">{adr.title}</strong>
                    </span>
                    {adr.decision && (
                      <span className="row-subtext decision-preview">{adr.decision}</span>
                    )}
                  </button>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {/* 4. Affected Tests */}
      <section className="summary-section">
        <h3 className="summary-section-title">{t(locale, 'impact.testsTitle')}</h3>
        {report.affectedTestCases.length === 0 ? (
          <p className="muted">{t(locale, 'impact.testsEmpty')}</p>
        ) : (
          <div className="impact-tests-wrap">
            {report.affectedTestFiles.length > 0 && (
              <ChangedFileTree
                title={t(locale, 'impact.testFilesHint')}
                countBadge={report.affectedTestFiles.length}
                ariaLabel={t(locale, 'impact.testFilesHint')}
                files={report.affectedTestFiles}
                workspaceRoot={ir.workspace_root}
                locale={locale}
              />
            )}
            <ul className="impact-test-list">
              {report.affectedTestCases.map((tc) => {
                const isSelected = selection?.kind === 'testCase' && selection.testId === tc.test_id
                return (
                  <li key={tc.test_id}>
                    <button
                      type="button"
                      className={`impact-node-btn is-test ${isSelected ? 'is-selected' : ''}`}
                      onClick={() => onSelect({ kind: 'testCase', testId: tc.test_id })}
                    >
                      <ImpactKindBadge kind="test" locale={locale} />
                      <code className="impact-node-id">{tc.symbol}</code>
                      <span className="impact-node-sub">
                        {tc.file}:{tc.line}
                      </span>
                      {tc.req_ids.map((rid) => (
                        <span key={rid} className="meta-chip">
                          {rid}
                        </span>
                      ))}
                      <TestOutcomeBadges tc={tc} locale={locale} />
                    </button>
                  </li>
                )
              })}
            </ul>
          </div>
        )}
      </section>
    </div>
  )
}

/**
 * Screen 2 (Impact): Change Impact View combining Git working-tree/base diffs with What-If exploration.
 */
// @func FUNC-UI-0003
export function ImpactView(props: ImpactViewProps) {
  return (
    <ImpactViewContent key={`${props.ir.workspace_root}:${props.ir.generated_at}`} {...props} />
  )
}
