import { t, type Locale } from '../i18n'
import type { IRDiffSection } from '../types/ir'
import type { Selection } from '../types/selection'
import { formatTimestamp, STATUS_COLORS } from '../utils/irFormat'

interface BaselineDiffPanelProps {
  diff: IRDiffSection
  locale: Locale
  onSelect: (selection: Selection) => void
}

function formatSigned(value: number): string {
  if (value > 0) {
    return `+${value}`
  }
  return String(value)
}

function deltaToneClass(value: number, goodWhenPositive: boolean): string {
  if (value === 0) {
    return ''
  }
  const positive = value > 0
  return (positive && goodWhenPositive) || (!positive && !goodWhenPositive)
    ? 'is-improved'
    : 'is-regressed'
}

/**
 * Renders --baseline semantic Diff details inside the Summary dashboard view.
 */
// @func FUNC-UI-0001
export function BaselineDiffPanel({ diff, locale, onSelect }: BaselineDiffPanelProps) {
  const {
    summary_delta: delta,
    requirements,
    use_cases: useCasesDiff,
    vv_transitions: vv,
    architecture,
    behaviors,
    code_attribution: caDiff,
  } = diff

  const addedUncovered = caDiff?.added_uncovered ?? []
  const resolvedUncovered = caDiff?.resolved_uncovered ?? []
  const lineRateDelta = caDiff?.line_rate_delta ?? null
  const hasCaDiff = Boolean(
    caDiff &&
    (caDiff.added_unmodeled.length > 0 ||
      caDiff.resolved_unmodeled.length > 0 ||
      addedUncovered.length > 0 ||
      resolvedUncovered.length > 0 ||
      caDiff.added_ignored.length > 0 ||
      caDiff.removed_ignored.length > 0 ||
      (lineRateDelta !== null && lineRateDelta !== 0)),
  )

  const hasAnyDetail =
    vv.regressions.length > 0 ||
    vv.improvements.length > 0 ||
    requirements.added.length > 0 ||
    requirements.removed.length > 0 ||
    requirements.modified.length > 0 ||
    diff.functions.added.length > 0 ||
    diff.functions.removed.length > 0 ||
    useCasesDiff.added.length > 0 ||
    useCasesDiff.removed.length > 0 ||
    useCasesDiff.modified.length > 0 ||
    diff.test_cases.added.length > 0 ||
    diff.test_cases.removed.length > 0 ||
    architecture.added_nodes.length > 0 ||
    architecture.removed_nodes.length > 0 ||
    architecture.added_connections.length > 0 ||
    architecture.removed_connections.length > 0 ||
    behaviors.added_states.length > 0 ||
    behaviors.removed_states.length > 0 ||
    behaviors.added_transitions.length > 0 ||
    behaviors.removed_transitions.length > 0 ||
    hasCaDiff

  return (
    <section className="summary-section diff-panel" aria-label={t(locale, 'diff.title')}>
      <div className="summary-section-header">
        <h3 className="summary-section-title">{t(locale, 'diff.title')}</h3>
        <span className="meta-chip">
          {t(locale, 'diff.baselineAt', {
            timestamp: formatTimestamp(diff.baseline_generated_at),
          })}
        </span>
      </div>

      <div className="diff-delta-row">
        <span className="diff-delta-chip">
          {t(locale, 'diff.deltaTotal', { delta: formatSigned(delta.leaf_requirements_total) })}
        </span>
        <span className={`diff-delta-chip ${deltaToneClass(delta.pass, true)}`}>
          {t(locale, 'diff.deltaPass', { delta: formatSigned(delta.pass) })}
        </span>
        <span className={`diff-delta-chip ${deltaToneClass(delta.warn, false)}`}>
          {t(locale, 'diff.deltaWarn', { delta: formatSigned(delta.warn) })}
        </span>
        <span className={`diff-delta-chip ${deltaToneClass(delta.fail, false)}`}>
          {t(locale, 'diff.deltaFail', { delta: formatSigned(delta.fail) })}
        </span>
        <span className={`diff-delta-chip ${deltaToneClass(delta.unlinked, false)}`}>
          {t(locale, 'diff.deltaUnlinked', { delta: formatSigned(delta.unlinked) })}
        </span>
      </div>

      {!hasAnyDetail ? (
        <p className="muted diff-empty">{t(locale, 'diff.noChanges')}</p>
      ) : (
        <div className="diff-details-grid">
          {vv.regressions.length > 0 && (
            <div className="diff-subsection">
              <strong className="diff-subhead is-regressed">
                {t(locale, 'diff.regressionsTitle', { count: vv.regressions.length })}
              </strong>
              <ul className="diff-transition-list">
                {vv.regressions.map((item) => (
                  <li key={`reg:${item.req_id}`}>
                    <button
                      type="button"
                      className="diff-transition-row is-regression"
                      onClick={() => onSelect({ kind: 'requirement', reqId: item.req_id })}
                    >
                      <code>{item.req_id}</code>
                      <span>
                        <span style={{ color: STATUS_COLORS[item.from_status] }}>
                          {item.from_status}
                        </span>{' '}
                        →{' '}
                        <span style={{ color: STATUS_COLORS[item.to_status] }}>
                          {item.to_status}
                        </span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {vv.improvements.length > 0 && (
            <div className="diff-subsection">
              <strong className="diff-subhead is-improved">
                {t(locale, 'diff.improvementsTitle', { count: vv.improvements.length })}
              </strong>
              <ul className="diff-transition-list">
                {vv.improvements.map((item) => (
                  <li key={`imp:${item.req_id}`}>
                    <button
                      type="button"
                      className="diff-transition-row is-improvement"
                      onClick={() => onSelect({ kind: 'requirement', reqId: item.req_id })}
                    >
                      <code>{item.req_id}</code>
                      <span>
                        <span style={{ color: STATUS_COLORS[item.from_status] }}>
                          {item.from_status}
                        </span>{' '}
                        →{' '}
                        <span style={{ color: STATUS_COLORS[item.to_status] }}>
                          {item.to_status}
                        </span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {(requirements.added.length > 0 ||
            requirements.removed.length > 0 ||
            requirements.modified.length > 0) && (
            <div className="diff-subsection">
              <strong className="diff-subhead">{t(locale, 'diff.reqChangesTitle')}</strong>
              <div className="diff-req-groups">
                {requirements.added.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label">
                      {t(locale, 'diff.reqAdded', { count: requirements.added.length })}
                    </span>
                    {requirements.added.map((reqId) => (
                      <button
                        key={`add:${reqId}`}
                        type="button"
                        className="inline-link-pill"
                        onClick={() => onSelect({ kind: 'requirement', reqId })}
                      >
                        + {reqId}
                      </button>
                    ))}
                  </div>
                )}

                {requirements.removed.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label">
                      {t(locale, 'diff.reqRemoved', { count: requirements.removed.length })}
                    </span>
                    {requirements.removed.map((reqId) => (
                      <span key={`rem:${reqId}`} className="meta-chip is-danger">
                        - {reqId}
                      </span>
                    ))}
                  </div>
                )}

                {requirements.modified.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label">
                      {t(locale, 'diff.reqModified', { count: requirements.modified.length })}
                    </span>
                    {requirements.modified.map((mod) => (
                      <button
                        key={`mod:${mod.req_id}`}
                        type="button"
                        className="inline-link-pill"
                        onClick={() => onSelect({ kind: 'requirement', reqId: mod.req_id })}
                      >
                        ~ {mod.req_id} ({mod.changed_fields.join(', ')})
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {caDiff && hasCaDiff && (
            <div className="diff-subsection">
              <strong className="diff-subhead">{t(locale, 'diff.attributionTitle')}</strong>
              <div className="diff-req-groups">
                {caDiff.added_unmodeled.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label is-regressed">
                      {t(locale, 'diff.attrAddedUnmodeled', {
                        count: caDiff.added_unmodeled.length,
                      })}
                    </span>
                    {caDiff.added_unmodeled.map((id) => (
                      <code key={`ca-add:${id}`} className="meta-chip is-danger">
                        + {id}
                      </code>
                    ))}
                  </div>
                )}
                {caDiff.resolved_unmodeled.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label is-improved">
                      {t(locale, 'diff.attrResolvedUnmodeled', {
                        count: caDiff.resolved_unmodeled.length,
                      })}
                    </span>
                    {caDiff.resolved_unmodeled.map((id) => (
                      <code key={`ca-res:${id}`} className="meta-chip">
                        - {id}
                      </code>
                    ))}
                  </div>
                )}
                {caDiff.added_ignored.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label">
                      {t(locale, 'diff.attrAddedIgnored', { count: caDiff.added_ignored.length })}
                    </span>
                    {caDiff.added_ignored.map((id) => (
                      <code key={`ca-ign-add:${id}`} className="meta-chip is-warn">
                        + {id}
                      </code>
                    ))}
                  </div>
                )}
                {caDiff.removed_ignored.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label">
                      {t(locale, 'diff.attrRemovedIgnored', {
                        count: caDiff.removed_ignored.length,
                      })}
                    </span>
                    {caDiff.removed_ignored.map((id) => (
                      <code key={`ca-ign-rem:${id}`} className="meta-chip">
                        - {id}
                      </code>
                    ))}
                  </div>
                )}
                {addedUncovered.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label is-regressed">
                      {t(locale, 'diff.attrAddedUncovered', { count: addedUncovered.length })}
                    </span>
                    {addedUncovered.map((id) => (
                      <code key={`ca-unc-add:${id}`} className="meta-chip is-danger">
                        + {id}
                      </code>
                    ))}
                  </div>
                )}
                {resolvedUncovered.length > 0 && (
                  <div className="pill-list">
                    <span className="diff-tag-label is-improved">
                      {t(locale, 'diff.attrResolvedUncovered', { count: resolvedUncovered.length })}
                    </span>
                    {resolvedUncovered.map((id) => (
                      <code key={`ca-unc-res:${id}`} className="meta-chip">
                        - {id}
                      </code>
                    ))}
                  </div>
                )}
                {lineRateDelta !== null && lineRateDelta !== 0 && (
                  <div className="pill-list">
                    <span
                      className={`diff-delta-chip ${lineRateDelta > 0 ? 'is-improved' : 'is-regressed'}`}
                    >
                      {t(locale, 'diff.attrLineRateDelta', {
                        delta: `${lineRateDelta > 0 ? '+' : ''}${(lineRateDelta * 100).toFixed(1)}%`,
                      })}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="diff-subsection">
            <strong className="diff-subhead">{t(locale, 'diff.structureSummary')}</strong>
            <div className="pill-list">
              <span className="meta-chip">
                {t(locale, 'diff.functionsLabel', {
                  added: diff.functions.added.length,
                  removed: diff.functions.removed.length,
                })}
              </span>
              {(useCasesDiff.added.length > 0 ||
                useCasesDiff.removed.length > 0 ||
                useCasesDiff.modified.length > 0) && (
                <span className="meta-chip">
                  {t(locale, 'diff.useCasesLabel', {
                    added: useCasesDiff.added.length,
                    removed: useCasesDiff.removed.length,
                    modified: useCasesDiff.modified.length,
                  })}
                </span>
              )}
              <span className="meta-chip">
                {t(locale, 'diff.testsLabel', {
                  added: diff.test_cases.added.length,
                  removed: diff.test_cases.removed.length,
                })}
              </span>
              <span className="meta-chip">
                {t(locale, 'diff.nodesLabel', {
                  added: architecture.added_nodes.length,
                  removed: architecture.removed_nodes.length,
                })}
              </span>
              <span className="meta-chip">
                {t(locale, 'diff.connectionsLabel', {
                  added: architecture.added_connections.length,
                  removed: architecture.removed_connections.length,
                })}
              </span>
              <span className="meta-chip">
                {t(locale, 'diff.statesLabel', {
                  added: behaviors.added_states.length,
                  removed: behaviors.removed_states.length,
                })}
              </span>
              <span className="meta-chip">
                {t(locale, 'diff.transitionsLabel', {
                  added: behaviors.added_transitions.length,
                  removed: behaviors.removed_transitions.length,
                })}
              </span>
              {caDiff && (
                <span className="meta-chip">
                  {t(locale, 'diff.attributionSummaryLabel', {
                    added: caDiff.added_unmodeled.length,
                    resolved: caDiff.resolved_unmodeled.length,
                    ignored: caDiff.added_ignored.length,
                  })}
                </span>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
