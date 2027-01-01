import { useMemo, useState } from 'react'
import { t, type Locale, type MessageKey } from '../i18n'
import type { CommonIR, IRStatus } from '../types/ir'
import type { DashboardTab, Selection } from '../types/selection'
import {
  DECISION_STATUS_COLORS,
  formatTimestamp,
  shortCommit,
  STATUS_COLORS,
} from '../utils/irFormat'
import {
  buildComponentHealthCards,
  buildNextActions,
  computeDevelopmentHealth,
  type DevelopmentHealthMetrics,
  type NextActionItem,
} from '../utils/summaryMetrics'
import { BaselineDiffPanel } from './BaselineDiffPanel'
import type { AttributionFilter } from './VerificationView'

interface SummaryViewProps {
  ir: CommonIR
  locale: Locale
  selection: Selection | null
  onSelect: (selection: Selection) => void
  onNavigateTab: (tab: DashboardTab) => void
  onJumpToHealth: () => void
  onJumpToAttribution: (filter?: AttributionFilter) => void
  onJumpToUseCases?: () => void
  onJumpToInferred: (selection?: Selection) => void
}

interface DonutArc {
  key: IRStatus
  color: string
  dashArray: string
  dashOffset: number
}

const DEFAULT_VISIBLE_ACTIONS = 8
const DONUT_RADIUS = 48
const DONUT_CIRCUMFERENCE = 2 * Math.PI * DONUT_RADIUS

function buildDonutArcs(metrics: DevelopmentHealthMetrics): DonutArc[] {
  if (metrics.leafTotal <= 0) {
    return []
  }

  const segments: Array<{ key: IRStatus; count: number; color: string }> = [
    { key: 'pass', count: metrics.pass, color: STATUS_COLORS.pass },
    { key: 'warn', count: metrics.warn, color: STATUS_COLORS.warn },
    { key: 'fail', count: metrics.fail, color: STATUS_COLORS.fail },
    { key: 'unlinked', count: metrics.unlinked, color: STATUS_COLORS.unlinked },
  ]

  const arcs: DonutArc[] = []
  let accumulatedOffset = 0
  for (const seg of segments) {
    if (seg.count <= 0) {
      continue
    }
    const arcLen = (seg.count / metrics.leafTotal) * DONUT_CIRCUMFERENCE
    arcs.push({
      key: seg.key,
      color: seg.color,
      dashArray: `${arcLen} ${Math.max(0, DONUT_CIRCUMFERENCE - arcLen)}`,
      dashOffset: -accumulatedOffset,
    })
    accumulatedOffset += arcLen
  }
  return arcs
}

/**
 * Pure SVG segmented ring chart visualizing leaf-requirement status breakdown.
 */
function VerificationDonut({
  metrics,
  locale,
}: {
  metrics: DevelopmentHealthMetrics
  locale: Locale
}) {
  const arcs = useMemo(() => buildDonutArcs(metrics), [metrics])

  return (
    <div className="summary-donut-wrap">
      <svg
        className="summary-donut-svg"
        viewBox="0 0 120 120"
        role="img"
        aria-label={`${t(locale, 'summary.verifiedRateLabel')} ${metrics.verifiedPct}%`}
      >
        <circle
          cx="60"
          cy="60"
          r={DONUT_RADIUS}
          fill="none"
          stroke="var(--border-default)"
          strokeWidth="12"
        />
        <g transform="rotate(-90 60 60)">
          {arcs.map((arc) => (
            <circle
              key={arc.key}
              cx="60"
              cy="60"
              r={DONUT_RADIUS}
              fill="none"
              stroke={arc.color}
              strokeWidth="12"
              strokeDasharray={arc.dashArray}
              strokeDashoffset={arc.dashOffset}
            />
          ))}
        </g>
      </svg>
      <div className="summary-donut-center">
        <strong className="summary-donut-pct">{metrics.verifiedPct}%</strong>
        <span className="summary-donut-sub">
          {metrics.pass}/{metrics.leafTotal}
        </span>
      </div>
    </div>
  )
}

function formatActionHeadline(action: NextActionItem, locale: Locale): string {
  switch (action.kind) {
    case 'model_error':
      return t(locale, 'summary.actionModelError', { code: action.refId ?? 'ERROR' })
    case 'req_fail':
      return t(
        locale,
        action.modelCheckFailed ? 'summary.actionReqFailModel' : 'summary.actionReqFailTest',
        { id: action.refId ?? '' },
      )
    case 'req_unlinked':
      return t(locale, 'summary.actionReqUnlinked', { id: action.refId ?? '' })
    case 'req_warn':
      return t(locale, 'summary.actionReqWarn', { id: action.refId ?? '' })
    case 'orphan_links':
      return t(locale, 'summary.actionOrphanLinks', { count: action.count ?? 0 })
    case 'model_warning':
      return t(locale, 'summary.actionModelWarnings', { count: action.count ?? 0 })
    case 'unmodeled_code':
      return t(locale, 'summary.actionUnmodeledCode', { count: action.count ?? 0 })
    case 'uncovered_behavior':
      return t(locale, 'summary.actionUncoveredBehavior', { count: action.count ?? 0 })
    case 'inferred_review':
      return t(locale, 'summary.actionInferredReview', { count: action.count ?? 0 })
  }
}

function formatActionDetail(action: NextActionItem, locale: Locale): string {
  if (action.kind === 'req_warn' && action.warningReason) {
    const warnKey = `warning.${action.warningReason}` as MessageKey
    return `${action.title} — ${t(locale, warnKey)}`
  }
  if (action.kind === 'unmodeled_code' && action.attributionBreakdown) {
    return t(locale, 'summary.actionUnmodeledDetail', action.attributionBreakdown)
  }
  if (action.kind === 'uncovered_behavior') {
    return t(locale, 'summary.actionUncoveredDetail', { count: action.count ?? 0 })
  }
  if (action.kind === 'inferred_review' && action.inferredBreakdown) {
    return t(locale, 'summary.actionInferredDetail', action.inferredBreakdown)
  }
  return action.title
}

/**
 * Landing Summary view combining health ring, KPI bars, prioritized next actions, and component cards.
 */
// @func FUNC-UI-0001
export function SummaryView({
  ir,
  locale,
  selection,
  onSelect,
  onNavigateTab,
  onJumpToHealth,
  onJumpToAttribution,
  onJumpToUseCases,
  onJumpToInferred,
}: SummaryViewProps) {
  const [showAllActions, setShowAllActions] = useState<boolean>(false)

  const metrics = useMemo(() => computeDevelopmentHealth(ir), [ir])
  const actions = useMemo(() => buildNextActions(ir), [ir])
  const { cards: componentCards, isFallback } = useMemo(() => buildComponentHealthCards(ir), [ir])

  const visibleActions =
    showAllActions || actions.length <= DEFAULT_VISIBLE_ACTIONS
      ? actions
      : actions.slice(0, DEFAULT_VISIBLE_ACTIONS)

  const overallColor = STATUS_COLORS[metrics.overallStatus]
  const overallLabelKey = `status.${metrics.overallStatus}` as MessageKey
  const execDenom = Math.max(1, metrics.executionsTotal)
  const gateStateClass = !metrics.ciGatePassed
    ? 'is-blocked'
    : metrics.unlinked > 0
      ? 'is-partial'
      : 'is-ready'
  const gateLabel = !metrics.ciGatePassed
    ? t(locale, 'summary.gateBlocked')
    : metrics.unlinked > 0
      ? t(locale, 'summary.gatePassedWithUnlinked', { count: metrics.unlinked })
      : t(locale, 'summary.gateReady')

  return (
    <div className="panel-scroll summary-view">
      {/* 1. Hero Strip: Donut verification ring + CI gate & provenance */}
      <section className="summary-hero">
        <VerificationDonut metrics={metrics} locale={locale} />

        <div className="summary-hero-body">
          <div className="summary-hero-badges">
            <span className={`gate-badge ${gateStateClass}`}>{gateLabel}</span>
            <span
              className="status-pill"
              style={{ borderColor: overallColor, color: overallColor }}
            >
              <span className="status-dot" style={{ backgroundColor: overallColor }} />
              {t(locale, overallLabelKey)}
            </span>
          </div>

          <div className="summary-provenance-row">
            <span className={`meta-chip ${metrics.modelValid ? '' : 'is-danger'}`}>
              {t(locale, metrics.modelValid ? 'summary.modelValid' : 'summary.modelInvalid')}
            </span>
            <span className="meta-chip" title={metrics.gitCommit ?? undefined}>
              git: {shortCommit(metrics.gitCommit, metrics.gitDirty)} (
              {t(locale, metrics.gitDirty ? 'summary.gitDirty' : 'summary.gitClean')})
            </span>
            <span className="meta-chip">
              {t(locale, 'header.testsAt')}:{' '}
              {metrics.hasTestReport
                ? formatTimestamp(metrics.testReportTimestamp)
                : t(locale, 'summary.noTestReport')}
            </span>
            {metrics.diff && (
              <span className="meta-chip">
                {t(locale, 'summary.baselineDelta', {
                  regressions: metrics.diff.vv_transitions.regressions.length,
                  improvements: metrics.diff.vv_transitions.improvements.length,
                })}
              </span>
            )}
            {metrics.inferredTotal > 0 && (
              <button type="button" className="inferred-chip" onClick={() => onJumpToInferred()}>
                {t(locale, 'review.heroChip', { count: metrics.inferredTotal })}
              </button>
            )}
          </div>

          <div className="summary-hero-actions">
            <button
              type="button"
              className="ghost-btn"
              onClick={() => onNavigateTab('requirements')}
            >
              {t(locale, 'summary.openRequirements')}
            </button>
            <button
              type="button"
              className="ghost-btn"
              onClick={() => onNavigateTab('verification')}
            >
              {t(locale, 'summary.openVerification')}
            </button>
          </div>
        </div>
      </section>

      {metrics.diff && (
        <BaselineDiffPanel diff={metrics.diff} locale={locale} onSelect={onSelect} />
      )}

      {/* 2. KPI Card Grid: top-down (Use Cases → Requirements → Implementation → Health) then bottom-up (Code Tracking → Tests → Line Coverage) */}
      <section className="summary-kpi-grid">
        {metrics.useCasesTotal > 0 && (
          <button
            type="button"
            className="summary-kpi-card is-interactive"
            onClick={() => (onJumpToUseCases ? onJumpToUseCases() : onNavigateTab('overview'))}
          >
            <span className="summary-kpi-label">{t(locale, 'summary.kpiUseCases')}</span>
            <strong className="summary-kpi-value">{metrics.useCasesTotal}</strong>
            <span className="summary-kpi-sub">
              {t(locale, 'summary.kpiUseCasesSub', {
                actors: metrics.actorsTotal,
                pass: metrics.useCasesPass,
                total: metrics.useCasesTotal,
              })}
            </span>
          </button>
        )}

        <div className="summary-kpi-card">
          <span className="summary-kpi-label">{t(locale, 'summary.kpiVerified')}</span>
          <strong className="summary-kpi-value">{metrics.verifiedPct}%</strong>
          <div className="stacked-bar" aria-hidden="true">
            {metrics.leafTotal > 0 && (
              <>
                <span
                  className="stacked-seg"
                  style={{
                    width: `${(metrics.pass / metrics.leafTotal) * 100}%`,
                    backgroundColor: STATUS_COLORS.pass,
                  }}
                />
                <span
                  className="stacked-seg"
                  style={{
                    width: `${(metrics.warn / metrics.leafTotal) * 100}%`,
                    backgroundColor: STATUS_COLORS.warn,
                  }}
                />
                <span
                  className="stacked-seg"
                  style={{
                    width: `${(metrics.fail / metrics.leafTotal) * 100}%`,
                    backgroundColor: STATUS_COLORS.fail,
                  }}
                />
                <span
                  className="stacked-seg"
                  style={{
                    width: `${(metrics.unlinked / metrics.leafTotal) * 100}%`,
                    backgroundColor: STATUS_COLORS.unlinked,
                  }}
                />
              </>
            )}
          </div>
          <span className="summary-kpi-sub">
            {t(locale, 'summary.kpiVerifiedSub', {
              pass: metrics.pass,
              total: metrics.leafTotal,
            })}
          </span>
        </div>

        <div className="summary-kpi-card">
          <span className="summary-kpi-label">{t(locale, 'summary.kpiImplemented')}</span>
          <strong className="summary-kpi-value">{metrics.implementedPct}%</strong>
          <div className="stacked-bar" aria-hidden="true">
            <span
              className="stacked-seg"
              style={{
                width: `${metrics.implementedPct}%`,
                backgroundColor: 'var(--tab-accent)',
              }}
            />
          </div>
          <span className="summary-kpi-sub">
            {t(locale, 'summary.kpiImplementedSub', {
              count: metrics.implementedCount,
              total: metrics.leafTotal,
            })}
          </span>
          <span className="summary-kpi-sub">
            {t(locale, 'summary.kpiModelAllocated', {
              pct: metrics.modelAllocatedPct,
              count: metrics.modelAllocatedCount,
              total: metrics.leafTotal,
            })}
          </span>
        </div>

        <button type="button" className="summary-kpi-card is-interactive" onClick={onJumpToHealth}>
          <span className="summary-kpi-label">{t(locale, 'summary.kpiHealth')}</span>
          <strong
            className="summary-kpi-value"
            style={{
              color: metrics.totalAlerts === 0 ? STATUS_COLORS.pass : STATUS_COLORS.warn,
            }}
          >
            {metrics.totalAlerts === 0
              ? t(locale, 'summary.kpiHealthOk')
              : t(locale, 'summary.kpiHealthIssues', { count: metrics.totalAlerts })}
          </strong>
          <span className="summary-kpi-sub">
            {t(locale, 'summary.kpiHealthSub', {
              errors: metrics.errorDiagnosticsCount,
              warnings: metrics.warningDiagnosticsCount,
              orphans: metrics.orphanLinksCount,
            })}
          </span>
        </button>

        {metrics.hasCodeAttribution && metrics.attributionPct !== null && (
          <button
            type="button"
            className="summary-kpi-card is-interactive"
            onClick={() => onJumpToAttribution('all')}
          >
            <span className="summary-kpi-label">{t(locale, 'summary.kpiAttribution')}</span>
            <strong
              className="summary-kpi-value"
              style={{
                color:
                  metrics.unmodeledFindingsCount === 0
                    ? STATUS_COLORS.pass
                    : metrics.attributionEnforcement === 'fail'
                      ? STATUS_COLORS.fail
                      : STATUS_COLORS.warn,
              }}
            >
              {metrics.attributionPct}%
            </strong>
            <div className="stacked-bar" aria-hidden="true">
              {metrics.totalExecutableSymbols > 0 && (
                <>
                  <span
                    className="stacked-seg"
                    style={{
                      width: `${(metrics.attributedSymbolsCount / metrics.totalExecutableSymbols) * 100}%`,
                      backgroundColor: STATUS_COLORS.pass,
                    }}
                  />
                  <span
                    className="stacked-seg"
                    style={{
                      width: `${(metrics.ignoredSymbolsCount / metrics.totalExecutableSymbols) * 100}%`,
                      backgroundColor: 'var(--text-muted)',
                    }}
                  />
                  <span
                    className="stacked-seg"
                    style={{
                      width: `${
                        (Math.max(
                          0,
                          metrics.totalExecutableSymbols -
                            metrics.attributedSymbolsCount -
                            metrics.ignoredSymbolsCount,
                        ) /
                          metrics.totalExecutableSymbols) *
                        100
                      }%`,
                      backgroundColor:
                        metrics.attributionEnforcement === 'fail'
                          ? STATUS_COLORS.fail
                          : STATUS_COLORS.warn,
                    }}
                  />
                </>
              )}
            </div>
            <span className="summary-kpi-sub">
              {metrics.unmodeledFindingsCount === 0
                ? t(locale, 'summary.kpiAttributionClear')
                : t(locale, 'summary.kpiAttributionUnmodeled', {
                    entrypoints: metrics.unmodeledEntrypointsCount,
                    files: metrics.unmodeledFilesCount,
                    functions: metrics.unmodeledFunctionsCount,
                  })}
            </span>
            <span className="summary-kpi-sub">
              {t(locale, 'summary.kpiAttributionIgnored', {
                count: metrics.ignoredOverridesCount,
              })}
            </span>
          </button>
        )}

        <div className="summary-kpi-card">
          <span className="summary-kpi-label">{t(locale, 'summary.kpiTests')}</span>
          <strong className="summary-kpi-value">{metrics.testExecPct}%</strong>
          <div className="stacked-bar" aria-hidden="true">
            {metrics.executionsTotal > 0 && (
              <>
                <span
                  className="stacked-seg"
                  style={{
                    width: `${(metrics.executionsPass / execDenom) * 100}%`,
                    backgroundColor: STATUS_COLORS.pass,
                  }}
                />
                <span
                  className="stacked-seg"
                  style={{
                    width: `${((metrics.executionsFail + metrics.executionsError) / execDenom) * 100}%`,
                    backgroundColor: STATUS_COLORS.fail,
                  }}
                />
                <span
                  className="stacked-seg"
                  style={{
                    width: `${(metrics.executionsSkip / execDenom) * 100}%`,
                    backgroundColor: STATUS_COLORS.warn,
                  }}
                />
              </>
            )}
          </div>
          <span className="summary-kpi-sub">
            {t(locale, 'summary.kpiTestsSub', {
              executed: metrics.executedTestCases,
              total: metrics.testCasesTotal,
            })}
          </span>
          <span className="summary-kpi-sub">
            {t(locale, 'summary.kpiExecBreakdown', {
              pass: metrics.executionsPass,
              fail: metrics.executionsFail,
              error: metrics.executionsError,
              skip: metrics.executionsSkip,
            })}
          </span>
        </div>

        {metrics.dynamicCoverageEnabled && metrics.lineRatePct !== null && (
          <button
            type="button"
            className="summary-kpi-card is-interactive"
            onClick={() =>
              onJumpToAttribution(metrics.uncoveredBehaviorCount > 0 ? 'uncovered_behavior' : 'all')
            }
          >
            <span className="summary-kpi-label">{t(locale, 'summary.kpiCoverage')}</span>
            <strong
              className="summary-kpi-value"
              style={{
                color:
                  metrics.uncoveredBehaviorCount === 0
                    ? STATUS_COLORS.pass
                    : metrics.coverageEnforcement === 'fail'
                      ? STATUS_COLORS.fail
                      : STATUS_COLORS.warn,
              }}
            >
              {metrics.lineRatePct}%
            </strong>
            <div className="stacked-bar" aria-hidden="true">
              {metrics.linesTotal > 0 && (
                <span
                  className="stacked-seg"
                  style={{
                    width: `${metrics.lineRatePct}%`,
                    backgroundColor:
                      metrics.uncoveredBehaviorCount === 0
                        ? STATUS_COLORS.pass
                        : metrics.coverageEnforcement === 'fail'
                          ? STATUS_COLORS.fail
                          : STATUS_COLORS.warn,
                  }}
                />
              )}
            </div>
            <span className="summary-kpi-sub">
              {t(locale, 'summary.kpiCoverageLines', {
                covered: metrics.linesCovered,
                total: metrics.linesTotal,
              })}
            </span>
            <span className="summary-kpi-sub">
              {metrics.uncoveredBehaviorCount === 0
                ? t(locale, 'summary.kpiCoverageClear')
                : t(locale, 'summary.kpiCoverageUncovered', {
                    count: metrics.uncoveredBehaviorCount,
                  })}
            </span>
          </button>
        )}
      </section>

      {/* 3. Prioritized Next Actions */}
      <section className="summary-section">
        <div className="summary-section-header">
          <h3 className="summary-section-title">{t(locale, 'summary.nextActionsTitle')}</h3>
          <span className="meta-chip">
            {t(locale, 'summary.nextActionsCount', { count: actions.length })}
          </span>
        </div>

        {actions.length === 0 ? (
          <div className="summary-all-clear">{t(locale, 'summary.nextActionsEmpty')}</div>
        ) : (
          <>
            <ul className="summary-actions-list">
              {visibleActions.map((action) => (
                <li key={action.id}>
                  <button
                    type="button"
                    className="action-row"
                    onClick={() => {
                      if (action.focusInferred) {
                        onJumpToInferred(action.selection)
                      } else if (action.focusAttribution) {
                        onJumpToAttribution(
                          action.kind === 'uncovered_behavior' ? 'uncovered_behavior' : 'all',
                        )
                      } else if (action.focusHealth) {
                        onJumpToHealth()
                      } else if (action.selection) {
                        onSelect(action.selection)
                      } else {
                        onNavigateTab(action.targetTab)
                      }
                    }}
                  >
                    <span className={`priority-pill ${action.priority.toLowerCase()}`}>
                      {action.priority}
                    </span>
                    <span className="action-content">
                      <span className="action-headline">
                        {formatActionHeadline(action, locale)}
                      </span>
                      <span className="action-detail">{formatActionDetail(action, locale)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>

            {actions.length > DEFAULT_VISIBLE_ACTIONS && (
              <div className="summary-actions-footer">
                <button
                  type="button"
                  className="ghost-btn"
                  onClick={() => setShowAllActions((prev) => !prev)}
                >
                  {showAllActions
                    ? t(locale, 'summary.showLessActions', { count: DEFAULT_VISIBLE_ACTIONS })
                    : t(locale, 'summary.showAllActions', { count: actions.length })}
                </button>
              </div>
            )}
          </>
        )}
      </section>

      {/* 4. System Architecture Component Health Cards */}
      <section className="summary-section">
        <div className="summary-section-header">
          <div className="summary-section-title-group">
            <h3 className="summary-section-title">{t(locale, 'summary.componentsTitle')}</h3>
            <span className="meta-chip">{componentCards.length}</span>
          </div>
          <button type="button" className="ghost-btn" onClick={() => onNavigateTab('overview')}>
            {t(locale, 'summary.openArchitecture')}
          </button>
        </div>

        {isFallback && (
          <div className="info-banner summary-fallback-banner">
            {t(locale, 'overview.fallbackBanner')}
          </div>
        )}

        {componentCards.length === 0 ? (
          <div className="empty-state">{t(locale, 'summary.componentsEmpty')}</div>
        ) : (
          <div className="summary-component-grid">
            {componentCards.map((card) => {
              const color = STATUS_COLORS[card.part.status]
              const isSelected =
                selection?.kind === 'component' && selection.partId === card.part.id
              return (
                <button
                  key={card.part.id}
                  type="button"
                  className={`component-health-card ${isSelected ? 'is-selected' : ''}`}
                  onClick={() => onSelect({ kind: 'component', partId: card.part.id })}
                >
                  <div className="component-card-head">
                    <span className="status-dot" style={{ backgroundColor: color }} />
                    <strong className="component-card-name">{card.part.name}</strong>
                  </div>

                  {card.part.description && (
                    <p className="component-card-desc">{card.part.description}</p>
                  )}

                  <div className="component-card-meta">
                    <span className="meta-chip">
                      {t(locale, 'overview.featuresCount', { count: card.featureCount })}
                    </span>
                    {card.portCount > 0 && (
                      <span className="meta-chip">
                        {t(locale, 'overview.portsCount', { count: card.portCount })}
                      </span>
                    )}
                    {card.inferredCount > 0 && (
                      <span className="inferred-badge">
                        {t(locale, 'review.componentChip', { count: card.inferredCount })}
                      </span>
                    )}
                  </div>

                  <div className="component-card-progress">
                    <div className="stacked-bar compact" aria-hidden="true">
                      {card.leafReqTotal > 0 && (
                        <>
                          <span
                            className="stacked-seg"
                            style={{
                              width: `${(card.leafReqPass / card.leafReqTotal) * 100}%`,
                              backgroundColor: STATUS_COLORS.pass,
                            }}
                          />
                          <span
                            className="stacked-seg"
                            style={{
                              width: `${(card.leafReqWarn / card.leafReqTotal) * 100}%`,
                              backgroundColor: STATUS_COLORS.warn,
                            }}
                          />
                          <span
                            className="stacked-seg"
                            style={{
                              width: `${(card.leafReqFail / card.leafReqTotal) * 100}%`,
                              backgroundColor: STATUS_COLORS.fail,
                            }}
                          />
                          <span
                            className="stacked-seg"
                            style={{
                              width: `${(card.leafReqUnlinked / card.leafReqTotal) * 100}%`,
                              backgroundColor: STATUS_COLORS.unlinked,
                            }}
                          />
                        </>
                      )}
                    </div>
                    <span className="component-card-reqs">
                      {card.leafReqTotal > 0
                        ? t(locale, 'summary.componentReqs', {
                            pass: card.leafReqPass,
                            total: card.leafReqTotal,
                          })
                        : t(locale, 'summary.componentNoReqs')}
                    </span>
                  </div>
                </button>
              )
            })}
          </div>
        )}
      </section>

      {/* 5. Model Localization (only when sidecar locales are configured) */}
      {ir.localization && Object.keys(ir.localization.locales).length > 0 && (
        <section className="summary-section">
          <div className="summary-section-header">
            <div className="summary-section-title-group">
              <h3 className="summary-section-title">{t(locale, 'localization.summaryTitle')}</h3>
              <span className="meta-chip">
                {t(locale, 'localization.baseLabel', { lang: ir.localization.base_language })}
              </span>
            </div>
          </div>
          <div className="locale-status-grid">
            {Object.entries(ir.localization.locales).map(([locCode, catalog]) => {
              const { total, translated, missing, stale, orphan } = catalog.stats
              const pct = total > 0 ? Math.round((translated / total) * 100) : 100
              return (
                <div key={locCode} className="locale-status-card">
                  <div className="locale-card-head">
                    <code className="locale-card-code">{locCode}</code>
                    <span className="row-subtext">
                      {t(locale, 'localization.translatedCount', { translated, total })} ({pct}%)
                    </span>
                  </div>
                  <div className="locale-card-progress" aria-hidden="true">
                    <div
                      className="locale-card-progress-fill"
                      style={{
                        width: `${pct}%`,
                        backgroundColor:
                          missing === 0 && stale === 0 ? STATUS_COLORS.pass : STATUS_COLORS.warn,
                      }}
                    />
                  </div>
                  <div className="locale-card-chips">
                    <span className="meta-chip">
                      {t(locale, 'localization.missingChip', { count: missing })}
                    </span>
                    <span className="meta-chip">
                      {t(locale, 'localization.staleChip', { count: stale })}
                    </span>
                    <span className="meta-chip">
                      {t(locale, 'localization.orphanChip', { count: orphan })}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* 6. Design Decisions (ADR) */}
      {ir.decisions.length > 0 && (
        <section className="summary-section">
          <div className="summary-section-header">
            <div className="summary-section-title-group">
              <h3 className="summary-section-title">{t(locale, 'summary.decisionsTitle')}</h3>
              <span className="meta-chip">{ir.decisions.length}</span>
            </div>
          </div>
          <div className="summary-decision-grid">
            {ir.decisions.map((adr) => {
              const statusColor = DECISION_STATUS_COLORS[adr.status]
              const isSelected = selection?.kind === 'decision' && selection.adrId === adr.adr_id
              return (
                <button
                  key={adr.adr_id}
                  type="button"
                  className={`decision-summary-card ${isSelected ? 'is-selected' : ''}`}
                  onClick={() => onSelect({ kind: 'decision', adrId: adr.adr_id })}
                >
                  <div className="decision-card-head">
                    <code>{adr.adr_id}</code>
                    <span
                      className="status-pill compact"
                      style={{ borderColor: statusColor, color: statusColor }}
                    >
                      {t(locale, `decisionStatus.${adr.status}` as MessageKey)}
                    </span>
                  </div>
                  <strong className="decision-card-title">{adr.title}</strong>
                  <div className="decision-card-meta">
                    {adr.date && <span className="meta-chip">{adr.date}</span>}
                    <span className="row-subtext">
                      {t(locale, 'summary.decisionLinksCount', {
                        reqs: adr.linked_req_ids.length,
                        funcs: adr.linked_func_ids.length,
                      })}
                    </span>
                  </div>
                </button>
              )
            })}
          </div>
        </section>
      )}
    </div>
  )
}
