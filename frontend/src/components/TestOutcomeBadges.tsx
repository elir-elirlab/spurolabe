import { t, type Locale, type MessageKey } from '../i18n'
import type { IRTestCase } from '../types/ir'
import { summarizeTestCase, type TestCaseSummary } from '../utils/irFormat'

type OutcomeKind = 'fail' | 'error' | 'skip' | 'pass'

const OUTCOME_KEYS: Record<OutcomeKind, { single: MessageKey; counted: MessageKey }> = {
  fail: { single: 'verification.outcomeFail', counted: 'verification.outcomeFailCount' },
  error: { single: 'verification.outcomeError', counted: 'verification.outcomeErrorCount' },
  skip: { single: 'verification.outcomeSkip', counted: 'verification.outcomeSkipCount' },
  pass: { single: 'verification.outcomePass', counted: 'verification.outcomePassCount' },
}

const OUTCOME_ORDER: OutcomeKind[] = ['fail', 'error', 'skip', 'pass']

interface TestOutcomeBadgesProps {
  tc: IRTestCase
  summary?: TestCaseSummary
  locale: Locale
}

/**
 * Plain-language colored test outcome pills shared across Verification and Impact views.
 * Uses inline <span> elements so it remains valid phrasing content inside <button> rows.
 */
// @func FUNC-UI-0003
// @func FUNC-UI-0005
export function TestOutcomeBadges({ tc, summary, locale }: TestOutcomeBadgesProps) {
  const stats = summary ?? summarizeTestCase(tc)
  const total = stats.pass + stats.fail + stats.error + stats.skip
  if (tc.execution_status === 'not_executed' || total === 0) {
    return (
      <span className="test-outcome-list" title={t(locale, 'verification.outcomeTooltipUnrun')}>
        <span className="test-outcome-pill is-unrun">
          <span className="test-outcome-dot" aria-hidden="true" />
          <span>{t(locale, 'verification.outcomeUnrun')}</span>
        </span>
      </span>
    )
  }

  const tooltip = t(locale, 'verification.outcomeTooltip', {
    pass: stats.pass,
    fail: stats.fail,
    error: stats.error,
    skip: stats.skip,
  })

  return (
    <span className="test-outcome-list" title={tooltip}>
      {OUTCOME_ORDER.map((kind) => {
        const count = stats[kind]
        if (count === 0) {
          return null
        }
        const label =
          total === 1
            ? t(locale, OUTCOME_KEYS[kind].single)
            : t(locale, OUTCOME_KEYS[kind].counted, { count })
        return (
          <span key={kind} className={`test-outcome-pill is-${kind}`}>
            <span className="test-outcome-dot" aria-hidden="true" />
            <span>{label}</span>
          </span>
        )
      })}
    </span>
  )
}
