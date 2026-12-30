import { useMemo } from 'react'
import type { DashboardMode } from '../data/irLoader'
import { t, type Locale, type MessageKey } from '../i18n'
import type { CommonIR, IRDesignDecision, IRReviewStatus, IRUseCase } from '../types/ir'
import type { Selection } from '../types/selection'
import {
  buildFallbackArchitecture,
  DECISION_STATUS_COLORS,
  formatDurationMs,
  getDecisionsForComponent,
  getDecisionsForFunction,
  getDecisionsForRequirement,
  getDecisionsForUseCase,
  getUseCasesForActivity,
  getUseCasesForActor,
  getUseCasesForRequirement,
  MODEL_CHECK_COLORS,
  MODEL_VERIF_COLORS,
  STATUS_COLORS,
} from '../utils/irFormat'
import { getStaleInfo, type StaleTranslationInfo } from '../utils/localization'
import { CodeSnippetCard } from './CodeSnippetCard'
import { useEditorLink } from './editorLinkContext'
import { RequirementAttachmentsSection } from './RequirementAttachmentsSection'

function parseSourceRef(source: string): { file: string; line: number } | null {
  const trimmed = source.trim()
  if (!trimmed || trimmed.includes(' ') || trimmed.includes('://')) {
    return null
  }
  const match = /^(.+?):(\d+)$/.exec(trimmed)
  if (match) {
    return { file: match[1], line: Math.max(1, Number(match[2])) }
  }
  if (trimmed.includes('/') || trimmed.includes('.')) {
    return { file: trimmed, line: 1 }
  }
  return null
}

function InferredReviewBanner({
  reviewStatus,
  inferredSource,
  workspaceRoot,
  locale,
}: {
  reviewStatus: IRReviewStatus
  inferredSource: string | null
  workspaceRoot: string
  locale: Locale
}) {
  const { buildUri, editorLabel } = useEditorLink()
  if (reviewStatus !== 'inferred') {
    return null
  }
  const sourceRef = inferredSource ? parseSourceRef(inferredSource) : null
  return (
    <div className="inferred-banner" role="note">
      <div className="inferred-banner-head">
        <span className="inferred-badge">{t(locale, 'review.inferredBadge')}</span>
        <span>{t(locale, 'review.bannerTitle')}</span>
      </div>
      <p className="inferred-banner-hint">{t(locale, 'review.bannerHint')}</p>
      {inferredSource && (
        <div className="inferred-source-row">
          <span>{t(locale, 'review.inferredSource')}:</span>
          <code>{inferredSource}</code>
          {sourceRef && (
            <a
              className="vscode-link"
              href={buildUri(workspaceRoot, sourceRef.file, sourceRef.line)}
            >
              {t(locale, 'snippet.openEditor', { editor: editorLabel })}
            </a>
          )}
        </div>
      )}
    </div>
  )
}

function RelatedDecisionsSection({
  decisions,
  locale,
  onSelect,
}: {
  decisions: IRDesignDecision[]
  locale: Locale
  onSelect: (selection: Selection) => void
}) {
  if (decisions.length === 0) {
    return null
  }
  return (
    <section className="drawer-section">
      <h3>{t(locale, 'drawer.relatedDecisions')}</h3>
      <div className="decision-link-list">
        {decisions.map((adr) => {
          const adrColor = DECISION_STATUS_COLORS[adr.status]
          return (
            <button
              key={adr.adr_id}
              type="button"
              className="decision-link-card"
              onClick={() => onSelect({ kind: 'decision', adrId: adr.adr_id })}
            >
              <span className="decision-link-head">
                <code>{adr.adr_id}</code>
                <span
                  className="status-pill compact"
                  style={{ borderColor: adrColor, color: adrColor }}
                >
                  {t(locale, `decisionStatus.${adr.status}` as MessageKey)}
                </span>
              </span>
              <span className="decision-link-title">{adr.title}</span>
            </button>
          )
        })}
      </div>
    </section>
  )
}

function UpstreamUseCasesSection({
  useCases,
  locale,
  onSelect,
}: {
  useCases: IRUseCase[]
  locale: Locale
  onSelect: (selection: Selection) => void
}) {
  if (useCases.length === 0) {
    return null
  }
  return (
    <section className="drawer-section">
      <h3>{t(locale, 'drawer.upstreamUseCases')}</h3>
      <div className="decision-link-list">
        {useCases.map((uc) => {
          const ucColor = STATUS_COLORS[uc.overall_status]
          return (
            <button
              key={uc.uc_id}
              type="button"
              className="decision-link-card"
              onClick={() => onSelect({ kind: 'useCase', ucId: uc.uc_id })}
            >
              <span className="decision-link-head">
                <code>{uc.uc_id}</code>
                <span
                  className="status-pill compact"
                  style={{ borderColor: ucColor, color: ucColor }}
                >
                  {t(locale, `status.${uc.overall_status}` as MessageKey)}
                </span>
              </span>
              <span className="decision-link-title">{uc.title}</span>
            </button>
          )
        })}
      </div>
    </section>
  )
}

function StaleTranslationBanner({
  info,
  locale,
}: {
  info: StaleTranslationInfo | null
  locale: Locale
}) {
  if (!info?.stale) {
    return null
  }
  return (
    <div className="stale-translation-banner" role="note">
      <div className="stale-translation-head">
        <span className="stale-badge">{t(locale, 'localization.staleBadge')}</span>
        <span>{t(locale, 'localization.staleBannerTitle', { lang: info.baseLanguage })}</span>
      </div>
      <p className="stale-translation-hint">{t(locale, 'localization.staleBannerHint')}</p>
      <div className="stale-translation-source">
        <span className="stale-translation-source-label">
          {t(locale, 'localization.baseTextLabel', { lang: info.baseLanguage })}
        </span>
        <strong>{info.baseTitle}</strong>
        {info.baseDescription && (
          <p className="stale-translation-source-desc">{info.baseDescription}</p>
        )}
      </div>
    </div>
  )
}

interface InspectorDrawerProps {
  id?: string
  ir: CommonIR
  baseIr?: CommonIR
  mode?: DashboardMode
  locale: Locale
  selection: Selection | null
  onSelect: (selection: Selection) => void
  onClose?: () => void
}

/**
 * Right docked inspector panel displaying details and paired Impl/Test code snippets.
 */
// @func FUNC-UI-0001
export function InspectorDrawer({
  id = 'inspector-drawer',
  ir,
  baseIr,
  mode = 'snapshot',
  locale,
  selection,
  onSelect,
  onClose,
}: InspectorDrawerProps) {
  const { buildUri, editorLabel } = useEditorLink()
  const { architecture } = useMemo(() => buildFallbackArchitecture(ir), [ir])

  const partById = useMemo(
    () => new Map(architecture.nodes.map((node) => [node.id, node])),
    [architecture.nodes],
  )
  const funcById = useMemo(
    () => new Map(ir.functions.map((fn) => [fn.func_id, fn])),
    [ir.functions],
  )
  const reqById = useMemo(
    () => new Map(ir.requirements.map((req) => [req.req_id, req])),
    [ir.requirements],
  )
  const testById = useMemo(
    () => new Map(ir.test_cases.map((tc) => [tc.test_id, tc])),
    [ir.test_cases],
  )
  const decisionById = useMemo(
    () => new Map(ir.decisions.map((d) => [d.adr_id, d])),
    [ir.decisions],
  )
  const useCaseById = useMemo(() => new Map(ir.use_cases.map((u) => [u.uc_id, u])), [ir.use_cases])
  const actorById = useMemo(() => new Map(ir.actors.map((a) => [a.id, a])), [ir.actors])
  const activityById = useMemo(() => new Map(ir.activities.map((a) => [a.id, a])), [ir.activities])

  const renderBody = () => {
    if (!selection) {
      return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
    }

    if (selection.kind === 'component') {
      const part = partById.get(selection.partId)
      if (!part) {
        return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
      }

      const ownedFeatures = part.owned_func_ids
        .map((fid) => funcById.get(fid))
        .filter((f): f is NonNullable<typeof f> => Boolean(f))
      const ownedBehaviors = ir.behaviors.filter((b) => b.owner_component_id === part.id)
      const relatedDecisions = getDecisionsForComponent(ir.decisions, part)
      const implLinks = ownedFeatures.flatMap((f) => f.impl_links)
      const statusColor = STATUS_COLORS[part.status]

      return (
        <>
          <div className="drawer-header">
            <span className="drawer-kind">{t(locale, 'drawer.typeComponent')}</span>
            <span
              className="status-pill compact"
              style={{ borderColor: statusColor, color: statusColor }}
            >
              {t(locale, `status.${part.status}` as MessageKey)}
            </span>
          </div>
          <h2 className="drawer-title">{part.name}</h2>
          <div className="drawer-meta-row">
            <code className="drawer-qname">{part.qname}</code>
            <a
              className="vscode-link"
              href={buildUri(ir.workspace_root, part.location.file, part.location.line)}
            >
              {t(locale, 'snippet.openEditor', { editor: editorLabel })}
            </a>
          </div>

          <InferredReviewBanner
            reviewStatus={part.review_status}
            inferredSource={part.inferred_source}
            workspaceRoot={ir.workspace_root}
            locale={locale}
          />

          <StaleTranslationBanner
            info={baseIr ? getStaleInfo(baseIr, locale, 'component', part.id) : null}
            locale={locale}
          />

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.description')}</h3>
            <p>{part.description ?? t(locale, 'drawer.noDescription')}</p>
          </section>

          {part.ports.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.ports')}</h3>
              <div className="pill-list">
                {part.ports.map((port) => (
                  <span key={port.id} className="meta-chip">
                    {port.name}
                    {port.direction ? ` (${port.direction})` : ''}
                  </span>
                ))}
              </div>
            </section>
          )}

          {ownedFeatures.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.ownedFeatures')}</h3>
              <div className="pill-list">
                {ownedFeatures.map((feat) => (
                  <button
                    key={feat.func_id}
                    type="button"
                    className="inline-link-pill"
                    onClick={() => onSelect({ kind: 'feature', funcId: feat.func_id })}
                  >
                    {feat.func_id}: {feat.title}
                  </button>
                ))}
              </div>
            </section>
          )}

          {part.allocated_req_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.allocatedReqs')}</h3>
              <div className="pill-list">
                {part.allocated_req_ids.map((reqId) => (
                  <button
                    key={reqId}
                    type="button"
                    className="inline-link-pill"
                    onClick={() => onSelect({ kind: 'requirement', reqId })}
                  >
                    {reqId}
                  </button>
                ))}
              </div>
            </section>
          )}

          {ownedBehaviors.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.ownedBehaviors')}</h3>
              <div className="pill-list">
                {ownedBehaviors.map((beh) =>
                  beh.states.map((st) => (
                    <button
                      key={`${beh.id}:${st.id}`}
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect({ kind: 'state', machineId: beh.id, stateId: st.id })}
                    >
                      {beh.qname.split('::').pop()}: {st.name}
                    </button>
                  )),
                )}
              </div>
            </section>
          )}

          <RelatedDecisionsSection
            decisions={relatedDecisions}
            locale={locale}
            onSelect={onSelect}
          />

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.implSnippets')}</h3>
            {implLinks.length === 0 ? (
              <p className="muted">{t(locale, 'drawer.noImplSnippets')}</p>
            ) : (
              <div className="snippet-stack">
                {implLinks.map((link) => (
                  <CodeSnippetCard
                    key={`${link.func_id}-${link.file}-${link.line}`}
                    workspaceRoot={ir.workspace_root}
                    file={link.file}
                    line={link.line}
                    symbol={link.symbol}
                    snippet={link.snippet}
                    snippetTruncated={link.snippet_truncated}
                    mode={mode}
                    locale={locale}
                  />
                ))}
              </div>
            )}
          </section>
        </>
      )
    }

    if (selection.kind === 'state') {
      const machine = ir.behaviors.find((b) => b.id === selection.machineId)
      const state = machine?.states.find((s) => s.id === selection.stateId)
      if (!machine || !state) {
        return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
      }

      const statusColor = STATUS_COLORS[state.status]
      const linkedFunc = state.func_id ? funcById.get(state.func_id) : undefined

      return (
        <>
          <div className="drawer-header">
            <span className="drawer-kind">{t(locale, 'drawer.typeState')}</span>
            <span
              className="status-pill compact"
              style={{ borderColor: statusColor, color: statusColor }}
            >
              {t(locale, `status.${state.status}` as MessageKey)}
            </span>
          </div>
          <h2 className="drawer-title">{state.name}</h2>
          <div className="drawer-qname-row">
            <code className="drawer-qname">{state.qname}</code>
            <a
              className="vscode-link"
              href={buildUri(ir.workspace_root, state.location.file, state.location.line)}
            >
              {t(locale, 'snippet.openEditor', { editor: editorLabel })}
            </a>
          </div>

          <StaleTranslationBanner
            info={baseIr ? getStaleInfo(baseIr, locale, 'state', state.id, machine.id) : null}
            locale={locale}
          />

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.behaviorMachine')}</h3>
            <div className="pill-list">
              <span className="meta-chip">{machine.qname}</span>
              {state.is_initial && (
                <span className="state-initial-badge">{t(locale, 'behaviors.initialBadge')}</span>
              )}
            </div>
          </section>

          {state.func_id && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.linkedFeature')}</h3>
              <div className="pill-list">
                <button
                  type="button"
                  className="inline-link-pill"
                  onClick={() => onSelect({ kind: 'feature', funcId: state.func_id! })}
                >
                  {state.func_id}
                  {linkedFunc ? `: ${linkedFunc.title}` : ''}
                </button>
              </div>
            </section>
          )}

          {state.allocated_req_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.allocatedReqs')}</h3>
              <div className="pill-list">
                {state.allocated_req_ids.map((reqId) => (
                  <button
                    key={reqId}
                    type="button"
                    className="inline-link-pill"
                    onClick={() => onSelect({ kind: 'requirement', reqId })}
                  >
                    {reqId}
                  </button>
                ))}
              </div>
            </section>
          )}
        </>
      )
    }

    if (selection.kind === 'activityNode') {
      const activity = ir.activities.find((a) => a.id === selection.activityId)
      const actNode = activity?.nodes.find((n) => n.id === selection.nodeId)
      if (!activity || !actNode) {
        return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
      }

      const nodeById = new Map(activity.nodes.map((n) => [n.id, n]))
      const incomingEdges = activity.edges.filter((e) => e.to_node_id === actNode.id)
      const outgoingEdges = activity.edges.filter((e) => e.from_node_id === actNode.id)
      const kindLabel = t(locale, `activities.nodeKind.${actNode.node_kind}` as MessageKey)

      const renderEdgePill = (
        otherId: string,
        edge: (typeof activity.edges)[number],
        dirPrefix: string,
      ) => {
        const other = nodeById.get(otherId)
        if (!other) {
          return null
        }
        const badgeParts = [
          edge.edge_kind === 'flow'
            ? (edge.item_label ?? t(locale, 'activities.legendDataFlow'))
            : null,
          edge.guard ? `[${edge.guard}]` : null,
        ].filter(Boolean)
        const label = `${dirPrefix} ${other.name}${badgeParts.length ? ` (${badgeParts.join(' ')})` : ''}`
        return (
          <button
            key={`${edge.id}:${otherId}`}
            type="button"
            className="inline-link-pill"
            onClick={() =>
              other.func_id
                ? onSelect({ kind: 'feature', funcId: other.func_id })
                : onSelect({ kind: 'activityNode', activityId: activity.id, nodeId: other.id })
            }
          >
            {label}
          </button>
        )
      }

      return (
        <>
          <div className="drawer-header">
            <span className="drawer-kind">
              {t(locale, 'drawer.typeActivityNode')} · {kindLabel}
            </span>
          </div>
          <h2 className="drawer-title">{actNode.name}</h2>
          <div className="drawer-meta-row">
            <code className="drawer-qname">{actNode.qname}</code>
            {actNode.location && (
              <a
                className="vscode-link"
                href={buildUri(ir.workspace_root, actNode.location.file, actNode.location.line)}
              >
                {t(locale, 'snippet.openEditor', { editor: editorLabel })}
              </a>
            )}
          </div>

          <InferredReviewBanner
            reviewStatus={activity.review_status}
            inferredSource={activity.inferred_source}
            workspaceRoot={ir.workspace_root}
            locale={locale}
          />

          <StaleTranslationBanner
            info={baseIr ? getStaleInfo(baseIr, locale, 'activity', activity.id) : null}
            locale={locale}
          />

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.activityFlow')}</h3>
            <p>
              <strong>{activity.name}</strong>
            </p>
            {activity.description && <p className="muted">{activity.description}</p>}
          </section>

          {incomingEdges.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.incomingFlows')}</h3>
              <div className="pill-list">
                {incomingEdges.map((edge) => renderEdgePill(edge.from_node_id, edge, '←'))}
              </div>
            </section>
          )}

          {outgoingEdges.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.outgoingFlows')}</h3>
              <div className="pill-list">
                {outgoingEdges.map((edge) => renderEdgePill(edge.to_node_id, edge, '→'))}
              </div>
            </section>
          )}

          <UpstreamUseCasesSection
            useCases={getUseCasesForActivity(ir, activity.id)}
            locale={locale}
            onSelect={onSelect}
          />
        </>
      )
    }

    if (selection.kind === 'useCase') {
      const uc = useCaseById.get(selection.ucId)
      if (!uc) {
        return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
      }
      const statusColor = STATUS_COLORS[uc.overall_status]
      const relatedDecisions = getDecisionsForUseCase(ir.decisions, uc.uc_id)
      const subjectNode = uc.subject_id ? partById.get(uc.subject_id) : undefined

      return (
        <>
          <div className="drawer-header">
            <span className="drawer-kind">{t(locale, 'drawer.typeUseCase')}</span>
            <span
              className="status-pill compact"
              style={{ borderColor: statusColor, color: statusColor }}
            >
              <span className="status-dot" style={{ backgroundColor: statusColor }} />
              {t(locale, `status.${uc.overall_status}` as MessageKey)}
            </span>
          </div>
          <h2 className="drawer-title">
            <code>{uc.uc_id}</code> {uc.title}
          </h2>
          <div className="drawer-meta-row">
            <code className="drawer-qname">{uc.qname}</code>
            <a
              className="vscode-link"
              href={buildUri(ir.workspace_root, uc.location.file, uc.location.line)}
            >
              {t(locale, 'snippet.openEditor', { editor: editorLabel })}
            </a>
          </div>

          <InferredReviewBanner
            reviewStatus={uc.review_status}
            inferredSource={uc.inferred_source}
            workspaceRoot={ir.workspace_root}
            locale={locale}
          />

          <StaleTranslationBanner
            info={baseIr ? getStaleInfo(baseIr, locale, 'useCase', uc.uc_id) : null}
            locale={locale}
          />

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.description')}</h3>
            <p>{uc.description ?? t(locale, 'drawer.noDescription')}</p>
          </section>

          {uc.objective && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.ucObjective')}</h3>
              <p className="decision-prose">{uc.objective}</p>
            </section>
          )}

          {uc.subject_name && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.ucSubject')}</h3>
              <div className="pill-list">
                {subjectNode ? (
                  <button
                    type="button"
                    className="inline-link-pill"
                    onClick={() => onSelect({ kind: 'component', partId: subjectNode.id })}
                  >
                    {subjectNode.name}
                  </button>
                ) : (
                  <span className="meta-chip">{uc.subject_name}</span>
                )}
              </div>
            </section>
          )}

          {uc.actor_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.ucActors')}</h3>
              <div className="pill-list">
                {uc.actor_ids.map((aid) => {
                  const actor = actorById.get(aid)
                  return (
                    <button
                      key={aid}
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect({ kind: 'actor', actorId: aid })}
                    >
                      {actor?.name ?? aid.split('::').pop()}
                    </button>
                  )
                })}
              </div>
            </section>
          )}

          {uc.included_uc_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.ucIncludes')}</h3>
              <div className="pill-list">
                {uc.included_uc_ids.map((incId) => {
                  const incUc = useCaseById.get(incId)
                  return (
                    <button
                      key={incId}
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect({ kind: 'useCase', ucId: incId })}
                    >
                      {incId} {incUc ? `· ${incUc.title}` : ''}
                    </button>
                  )
                })}
              </div>
            </section>
          )}

          {uc.allocated_req_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.allocatedReqs')}</h3>
              <div className="decision-link-list">
                {uc.allocated_req_ids.map((reqId) => {
                  const linkedReq = reqById.get(reqId)
                  const reqColor = linkedReq
                    ? STATUS_COLORS[linkedReq.overall_status]
                    : STATUS_COLORS.none
                  return (
                    <button
                      key={reqId}
                      type="button"
                      className="decision-link-card"
                      onClick={() => onSelect({ kind: 'requirement', reqId })}
                    >
                      <span className="decision-link-head">
                        <code>{reqId}</code>
                        {linkedReq && (
                          <span
                            className="status-pill compact"
                            style={{ borderColor: reqColor, color: reqColor }}
                          >
                            {t(locale, `status.${linkedReq.overall_status}` as MessageKey)}
                          </span>
                        )}
                      </span>
                      <span className="decision-link-title">{linkedReq?.title ?? reqId}</span>
                    </button>
                  )
                })}
              </div>
            </section>
          )}

          {uc.activity_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.ucActivities')}</h3>
              <div className="pill-list">
                {uc.activity_ids.map((actId) => {
                  const act = activityById.get(actId)
                  const firstNode = act?.nodes[0]
                  return act && firstNode ? (
                    <button
                      key={actId}
                      type="button"
                      className="inline-link-pill"
                      onClick={() =>
                        onSelect({ kind: 'activityNode', activityId: act.id, nodeId: firstNode.id })
                      }
                    >
                      {act.name}
                    </button>
                  ) : (
                    <span key={actId} className="meta-chip">
                      {actId.split('::').pop()}
                    </span>
                  )
                })}
              </div>
            </section>
          )}

          <RelatedDecisionsSection
            decisions={relatedDecisions}
            locale={locale}
            onSelect={onSelect}
          />
        </>
      )
    }

    if (selection.kind === 'actor') {
      const actor = actorById.get(selection.actorId)
      if (!actor) {
        return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
      }
      const actorUseCases = getUseCasesForActor(ir, actor.id)

      return (
        <>
          <div className="drawer-header">
            <span className="drawer-kind">{t(locale, 'drawer.typeActor')}</span>
            <span className="meta-chip">
              {t(locale, 'useCases.actorUcCount', { count: actorUseCases.length })}
            </span>
          </div>
          <h2 className="drawer-title">{actor.name}</h2>
          <div className="drawer-meta-row">
            <code className="drawer-qname">{actor.qname}</code>
            {actor.location && (
              <a
                className="vscode-link"
                href={buildUri(ir.workspace_root, actor.location.file, actor.location.line)}
              >
                {t(locale, 'snippet.openEditor', { editor: editorLabel })}
              </a>
            )}
          </div>

          <StaleTranslationBanner
            info={baseIr ? getStaleInfo(baseIr, locale, 'actor', actor.id) : null}
            locale={locale}
          />

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.description')}</h3>
            <p>{actor.description ?? t(locale, 'drawer.noDescription')}</p>
          </section>

          <UpstreamUseCasesSection useCases={actorUseCases} locale={locale} onSelect={onSelect} />
        </>
      )
    }

    if (selection.kind === 'decision') {
      const adr = decisionById.get(selection.adrId)
      if (!adr) {
        return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
      }

      const statusColor = DECISION_STATUS_COLORS[adr.status]
      const hasProse = Boolean(adr.context || adr.decision || adr.consequences)

      return (
        <>
          <div className="drawer-header">
            <span className="drawer-kind">{t(locale, 'drawer.typeDecision')}</span>
            <span
              className="status-pill compact"
              style={{ borderColor: statusColor, color: statusColor }}
            >
              {t(locale, `decisionStatus.${adr.status}` as MessageKey)}
            </span>
          </div>
          <h2 className="drawer-title">
            <code>{adr.adr_id}</code> {adr.title}
          </h2>
          <div className="drawer-meta-row">
            <code className="drawer-qname">{adr.file}</code>
            <div className="pill-list">
              {adr.date && <span className="meta-chip">{adr.date}</span>}
              <a className="vscode-link" href={buildUri(ir.workspace_root, adr.file, adr.line)}>
                {t(locale, 'snippet.openEditor', { editor: editorLabel })}
              </a>
            </div>
          </div>

          <StaleTranslationBanner
            info={baseIr ? getStaleInfo(baseIr, locale, 'decision', adr.adr_id) : null}
            locale={locale}
          />

          {adr.superseded_by && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.decisionSupersededBy')}</h3>
              <div className="pill-list">
                {decisionById.has(adr.superseded_by) ? (
                  <button
                    type="button"
                    className="inline-link-pill"
                    onClick={() => onSelect({ kind: 'decision', adrId: adr.superseded_by! })}
                  >
                    {adr.superseded_by}
                  </button>
                ) : (
                  <span className="meta-chip">{adr.superseded_by}</span>
                )}
              </div>
            </section>
          )}

          {adr.linked_req_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.decisionLinkedReqs')}</h3>
              <div className="pill-list">
                {adr.linked_req_ids.map((reqId) =>
                  reqById.has(reqId) ? (
                    <button
                      key={reqId}
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect({ kind: 'requirement', reqId })}
                    >
                      {reqId}
                    </button>
                  ) : (
                    <span key={reqId} className="meta-chip">
                      {reqId}
                    </span>
                  ),
                )}
              </div>
            </section>
          )}

          {adr.linked_func_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.decisionLinkedFuncs')}</h3>
              <div className="pill-list">
                {adr.linked_func_ids.map((funcId) =>
                  funcById.has(funcId) ? (
                    <button
                      key={funcId}
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect({ kind: 'feature', funcId })}
                    >
                      {funcId}
                    </button>
                  ) : (
                    <span key={funcId} className="meta-chip">
                      {funcId}
                    </span>
                  ),
                )}
              </div>
            </section>
          )}

          {adr.linked_uc_ids.length > 0 && (
            <UpstreamUseCasesSection
              useCases={adr.linked_uc_ids
                .map((ucId) => useCaseById.get(ucId))
                .filter((u): u is IRUseCase => Boolean(u))}
              locale={locale}
              onSelect={onSelect}
            />
          )}

          {!hasProse ? (
            <p className="muted">{t(locale, 'drawer.decisionNoBody')}</p>
          ) : (
            <>
              {adr.context && (
                <section className="drawer-section">
                  <h3>{t(locale, 'drawer.decisionContext')}</h3>
                  <p className="decision-prose">{adr.context}</p>
                </section>
              )}
              {adr.decision && (
                <section className="drawer-section">
                  <h3>{t(locale, 'drawer.decisionBody')}</h3>
                  <p className="decision-prose">{adr.decision}</p>
                </section>
              )}
              {adr.consequences && (
                <section className="drawer-section">
                  <h3>{t(locale, 'drawer.decisionConsequences')}</h3>
                  <p className="decision-prose">{adr.consequences}</p>
                </section>
              )}
            </>
          )}
        </>
      )
    }

    if (selection.kind === 'feature') {
      const feat = funcById.get(selection.funcId)
      if (!feat) {
        return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
      }

      const statusColor = STATUS_COLORS[feat.overall_status]
      const relatedDecisions = getDecisionsForFunction(ir.decisions, feat.func_id)

      return (
        <>
          <div className="drawer-header">
            <span className="drawer-kind">
              {t(locale, 'drawer.typeFeature')} · {feat.kind}
            </span>
            <span
              className="status-pill compact"
              style={{ borderColor: statusColor, color: statusColor }}
            >
              {t(locale, `status.${feat.overall_status}` as MessageKey)}
            </span>
          </div>
          <h2 className="drawer-title">
            <code>{feat.func_id}</code> {feat.title}
          </h2>
          <div className="drawer-meta-row">
            <code className="drawer-qname">{feat.qname}</code>
            <a
              className="vscode-link"
              href={buildUri(ir.workspace_root, feat.location.file, feat.location.line)}
            >
              {t(locale, 'snippet.openEditor', { editor: editorLabel })}
            </a>
          </div>

          <InferredReviewBanner
            reviewStatus={feat.review_status}
            inferredSource={feat.inferred_source}
            workspaceRoot={ir.workspace_root}
            locale={locale}
          />

          <StaleTranslationBanner
            info={baseIr ? getStaleInfo(baseIr, locale, 'function', feat.func_id) : null}
            locale={locale}
          />

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.description')}</h3>
            <p>{feat.description ?? t(locale, 'drawer.noDescription')}</p>
          </section>

          {feat.allocated_req_ids.length > 0 && (
            <section className="drawer-section">
              <h3>{t(locale, 'drawer.allocatedReqs')}</h3>
              <div className="pill-list">
                {feat.allocated_req_ids.map((reqId) => (
                  <button
                    key={reqId}
                    type="button"
                    className="inline-link-pill"
                    onClick={() => onSelect({ kind: 'requirement', reqId })}
                  >
                    {reqId}
                  </button>
                ))}
              </div>
            </section>
          )}

          {(() => {
            const memberships = ir.activities
              .map((activity) => {
                const matchingNodes = activity.nodes.filter((n) => n.func_id === feat.func_id)
                if (matchingNodes.length === 0) {
                  return null
                }
                const nodeById = new Map(activity.nodes.map((n) => [n.id, n]))
                const incoming: { id: string; label: string; target: Selection }[] = []
                const outgoing: { id: string; label: string; target: Selection }[] = []
                for (const node of matchingNodes) {
                  for (const edge of activity.edges) {
                    if (edge.to_node_id === node.id) {
                      const src = nodeById.get(edge.from_node_id)
                      if (src) {
                        const extra = edge.item_label
                          ? ` (${edge.item_label})`
                          : edge.guard
                            ? ` [${edge.guard}]`
                            : ''
                        incoming.push({
                          id: `${activity.id}:${edge.id}:in`,
                          label: `← ${src.name}${extra}`,
                          target: src.func_id
                            ? { kind: 'feature', funcId: src.func_id }
                            : { kind: 'activityNode', activityId: activity.id, nodeId: src.id },
                        })
                      }
                    }
                    if (edge.from_node_id === node.id) {
                      const tgt = nodeById.get(edge.to_node_id)
                      if (tgt) {
                        const extra = edge.item_label
                          ? ` (${edge.item_label})`
                          : edge.guard
                            ? ` [${edge.guard}]`
                            : ''
                        outgoing.push({
                          id: `${activity.id}:${edge.id}:out`,
                          label: `→ ${tgt.name}${extra}`,
                          target: tgt.func_id
                            ? { kind: 'feature', funcId: tgt.func_id }
                            : { kind: 'activityNode', activityId: activity.id, nodeId: tgt.id },
                        })
                      }
                    }
                  }
                }
                return { activity, incoming, outgoing }
              })
              .filter((item): item is NonNullable<typeof item> => item !== null)

            if (memberships.length === 0) {
              return null
            }
            return (
              <section className="drawer-section">
                <h3>{t(locale, 'drawer.activityFlow')}</h3>
                <div className="drawer-flow-list">
                  {memberships.map(({ activity, incoming, outgoing }) => (
                    <div key={activity.id} className="drawer-flow-item">
                      <span className="meta-chip">{activity.name}</span>
                      <div className="pill-list">
                        {[...incoming, ...outgoing].map((item) => (
                          <button
                            key={item.id}
                            type="button"
                            className="inline-link-pill"
                            onClick={() => onSelect(item.target)}
                          >
                            {item.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )
          })()}

          <RelatedDecisionsSection
            decisions={relatedDecisions}
            locale={locale}
            onSelect={onSelect}
          />

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.implSnippets')}</h3>
            {feat.impl_links.length === 0 ? (
              <p className="muted">{t(locale, 'drawer.noImplSnippets')}</p>
            ) : (
              <div className="snippet-stack">
                {feat.impl_links.map((link) => (
                  <CodeSnippetCard
                    key={`${link.func_id}-${link.file}-${link.line}`}
                    workspaceRoot={ir.workspace_root}
                    file={link.file}
                    line={link.line}
                    symbol={link.symbol}
                    snippet={link.snippet}
                    snippetTruncated={link.snippet_truncated}
                    mode={mode}
                    locale={locale}
                  />
                ))}
              </div>
            )}
          </section>
        </>
      )
    }

    if (selection.kind === 'testCase') {
      const tc = testById.get(selection.testId)
      if (!tc) {
        return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
      }

      return (
        <>
          <div className="drawer-header">
            <span className="drawer-kind">{t(locale, 'drawer.typeTestCase')}</span>
            <span
              className={`exec-pill ${tc.execution_status === 'executed' ? 'is-executed' : 'is-unrun'}`}
            >
              {t(
                locale,
                tc.execution_status === 'executed'
                  ? 'verification.executed'
                  : 'verification.notExecuted',
              )}
            </span>
          </div>
          <h2 className="drawer-title">{tc.symbol}</h2>
          <code className="drawer-qname">{tc.test_id}</code>

          <section className="drawer-section">
            <h3>{t(locale, 'verification.colReqs')}</h3>
            <div className="pill-list">
              {tc.req_ids.map((reqId) => (
                <button
                  key={reqId}
                  type="button"
                  className="inline-link-pill"
                  onClick={() => onSelect({ kind: 'requirement', reqId })}
                >
                  {reqId}
                </button>
              ))}
            </div>
          </section>

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.testResults')}</h3>
            {tc.results.length === 0 ? (
              <p className="muted">{t(locale, 'drawer.testNotExecuted')}</p>
            ) : (
              <ul className="result-detail-list">
                {tc.results.map((res, idx) => {
                  const statusKey: Record<'pass' | 'fail' | 'error' | 'skip', MessageKey> = {
                    pass: 'verification.outcomePass',
                    fail: 'verification.outcomeFail',
                    error: 'verification.outcomeError',
                    skip: 'verification.outcomeSkip',
                  }
                  return (
                    <li
                      key={`${res.name}-${idx}`}
                      className={`result-detail-item is-${res.status}`}
                    >
                      <div className="result-detail-head">
                        <code>{res.name}</code>
                        <span>
                          {t(locale, statusKey[res.status])} · {formatDurationMs(res.duration_ms)}
                        </span>
                      </div>
                      {res.message && <pre className="failure-trace">{res.message}</pre>}
                    </li>
                  )
                })}
              </ul>
            )}
          </section>

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.testSnippets')}</h3>
            <CodeSnippetCard
              workspaceRoot={ir.workspace_root}
              file={tc.file}
              line={tc.line}
              symbol={tc.symbol}
              snippet={tc.snippet}
              snippetTruncated={tc.snippet_truncated}
              mode={mode}
              locale={locale}
            />
          </section>
        </>
      )
    }

    // Requirement selection: show status, 3 evidence badges, constraints, warnings, and paired Impl/Test snippets.
    const req = reqById.get(selection.reqId)
    if (!req) {
      return <p className="muted">{t(locale, 'drawer.emptyHint')}</p>
    }

    const statusColor = STATUS_COLORS[req.overall_status]
    const hasModel = req.allocated_functions.length > 0
    const hasImpl = req.impl_links.length > 0
    const hasTest = req.test_case_ids.length > 0
    const linkedTests = req.test_case_ids
      .map((tid) => testById.get(tid))
      .filter((tc): tc is NonNullable<typeof tc> => Boolean(tc))
    const relatedDecisions = getDecisionsForRequirement(ir.decisions, req.req_id)

    return (
      <>
        <div className="drawer-header">
          <span className="drawer-kind">{t(locale, 'drawer.typeRequirement')}</span>
          <span
            className="status-pill compact"
            style={{ borderColor: statusColor, color: statusColor }}
          >
            <span className="status-dot" style={{ backgroundColor: statusColor }} />
            {t(locale, `status.${req.overall_status}` as MessageKey)}
          </span>
        </div>
        <h2 className="drawer-title">
          <code>{req.req_id}</code> {req.title}
        </h2>
        <div className="drawer-meta-row">
          <code className="drawer-qname">{req.qname}</code>
          <a
            className="vscode-link"
            href={buildUri(ir.workspace_root, req.location.file, req.location.line)}
          >
            {t(locale, 'snippet.openEditor', { editor: editorLabel })}
          </a>
        </div>

        <div className="evidence-badges">
          <span className={`ev-badge ${hasModel ? 'is-present' : 'is-missing'}`}>
            {t(locale, 'requirements.badgeModel')}
          </span>
          <span className={`ev-badge ${hasImpl ? 'is-present' : 'is-missing'}`}>
            {t(locale, 'requirements.badgeImpl')}
          </span>
          <span className={`ev-badge ${hasTest ? 'is-present' : 'is-missing'}`}>
            {t(locale, 'requirements.badgeTest')}
          </span>
        </div>

        <InferredReviewBanner
          reviewStatus={req.review_status}
          inferredSource={req.inferred_source}
          workspaceRoot={ir.workspace_root}
          locale={locale}
        />

        <StaleTranslationBanner
          info={baseIr ? getStaleInfo(baseIr, locale, 'requirement', req.req_id) : null}
          locale={locale}
        />

        <section className="drawer-section">
          <h3>{t(locale, 'drawer.description')}</h3>
          <p>{req.description ?? t(locale, 'drawer.noDescription')}</p>
        </section>

        {req.constraints.length > 0 && (
          <section className="drawer-section">
            <div className="drawer-section-head">
              <h3>{t(locale, 'drawer.constraints')}</h3>
              <span
                className="status-pill compact"
                style={{
                  borderColor: MODEL_CHECK_COLORS[req.model_check_status],
                  color: MODEL_CHECK_COLORS[req.model_check_status],
                }}
              >
                {t(locale, 'drawer.modelCheck')}:{' '}
                {t(locale, `modelCheck.${req.model_check_status}` as MessageKey)}
              </span>
            </div>
            <ul className="constraint-list">
              {req.constraints.map((expr, idx) => (
                <li key={idx}>
                  <code>{expr}</code>
                </li>
              ))}
            </ul>
          </section>
        )}

        {req.model_verifications.length > 0 && (
          <section className="drawer-section">
            <h3>{t(locale, 'drawer.modelVerifications')}</h3>
            <ul className="constraint-list">
              {req.model_verifications.map((mv, idx) => {
                const verdictColor = MODEL_VERIF_COLORS[mv.verdict]
                const metaParts = [mv.engine, mv.strength].filter(Boolean)
                return (
                  <li key={`${mv.case_qname}-${idx}`} className="model-verif-item">
                    <div className="model-verif-head">
                      <code>{mv.case_qname}</code>
                      <span
                        className="status-pill compact"
                        style={{ borderColor: verdictColor, color: verdictColor }}
                      >
                        {t(locale, `modelVerif.${mv.verdict}` as MessageKey)}
                      </span>
                    </div>
                    {(metaParts.length > 0 || mv.location) && (
                      <div className="model-verif-meta">
                        <span>{metaParts.join(' · ')}</span>
                        {mv.location && (
                          <a
                            className="vscode-link"
                            href={buildUri(ir.workspace_root, mv.location.file, mv.location.line)}
                          >
                            {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                          </a>
                        )}
                      </div>
                    )}
                  </li>
                )
              })}
            </ul>
          </section>
        )}

        {req.warning_reasons.length > 0 && (
          <section className="drawer-section">
            <h3>{t(locale, 'drawer.warnings')}</h3>
            <ul className="warning-list">
              {req.warning_reasons.map((reason) => (
                <li key={reason}>{t(locale, `warning.${reason}` as MessageKey)}</li>
              ))}
            </ul>
          </section>
        )}

        <UpstreamUseCasesSection
          useCases={getUseCasesForRequirement(ir, req.req_id)}
          locale={locale}
          onSelect={onSelect}
        />

        <RelatedDecisionsSection decisions={relatedDecisions} locale={locale} onSelect={onSelect} />

        <RequirementAttachmentsSection
          attachments={req.attachments ?? []}
          workspaceRoot={ir.workspace_root}
          mode={mode}
          locale={locale}
        />

        <div className="paired-snippets">
          <section className="drawer-section">
            <h3>{t(locale, 'drawer.implSnippets')}</h3>
            {req.impl_links.length === 0 ? (
              <p className="muted">{t(locale, 'drawer.noImplSnippets')}</p>
            ) : (
              <div className="snippet-stack">
                {req.impl_links.map((link) => (
                  <CodeSnippetCard
                    key={`${link.func_id}-${link.file}-${link.line}`}
                    workspaceRoot={ir.workspace_root}
                    file={link.file}
                    line={link.line}
                    symbol={link.symbol}
                    snippet={link.snippet}
                    snippetTruncated={link.snippet_truncated}
                    mode={mode}
                    locale={locale}
                  />
                ))}
              </div>
            )}
          </section>

          <section className="drawer-section">
            <h3>{t(locale, 'drawer.testSnippets')}</h3>
            {linkedTests.length === 0 ? (
              <p className="muted">{t(locale, 'drawer.noTestSnippets')}</p>
            ) : (
              <div className="snippet-stack">
                {linkedTests.map((tc) => (
                  <div key={tc.test_id} className="test-snippet-group">
                    <CodeSnippetCard
                      workspaceRoot={ir.workspace_root}
                      file={tc.file}
                      line={tc.line}
                      symbol={tc.symbol}
                      snippet={tc.snippet}
                      snippetTruncated={tc.snippet_truncated}
                      mode={mode}
                      locale={locale}
                    />
                    {tc.results.some((r) => r.status === 'fail' || r.status === 'error') && (
                      <pre className="failure-trace">
                        {tc.results
                          .filter((r) => r.status === 'fail' || r.status === 'error')
                          .map((r) => `${r.name}: ${r.message ?? r.status}`)
                          .join('\n')}
                      </pre>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </>
    )
  }

  return (
    <aside id={id} className="inspector-drawer" aria-label="Inspector">
      <div className="drawer-topbar">
        <span className="drawer-topbar-title">{t(locale, 'drawer.emptyTitle')}</span>
        {onClose && (
          <button
            type="button"
            className="drawer-close-btn"
            onClick={onClose}
            aria-label={t(locale, 'drawer.close')}
            title={t(locale, 'drawer.close')}
          >
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" fill="none">
              <path
                d="M3.5 3.5L10.5 10.5M10.5 3.5L3.5 10.5"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
              />
            </svg>
          </button>
        )}
      </div>
      <div className="drawer-body">{renderBody()}</div>
    </aside>
  )
}
