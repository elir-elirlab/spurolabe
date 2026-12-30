import spurolabeSymbolUrl from '../assets/spurolabe-symbol.svg?inline'
import type { DashboardMode } from '../data/irLoader'
import { t, type Locale, type MessageKey } from '../i18n'
import type { CommonIR } from '../types/ir'
import type { EditorLinkConfig } from '../utils/editorLink'
import { formatTimestamp, shortCommit, STATUS_COLORS } from '../utils/irFormat'
import type { Theme } from '../utils/theme'
import { EditorLinkMenu } from './EditorLinkMenu'

interface HeaderProps {
  ir: CommonIR | null
  mode: DashboardMode
  loading: boolean
  locale: Locale
  theme: Theme
  editorLinkConfig: EditorLinkConfig
  detectedWslDistro: string | null
  onChangeEditorLinkConfig: (next: EditorLinkConfig) => void
  onToggleLocale: () => void
  onToggleTheme: () => void
  onRefresh: () => void
  onJumpToHealth: () => void
}

/**
 * Persistent top bar showing overall V&V status, provenance, health alerts, and mode controls.
 */
// @func FUNC-UI-0001
export function Header({
  ir,
  mode,
  loading,
  locale,
  theme,
  editorLinkConfig,
  detectedWslDistro,
  onChangeEditorLinkConfig,
  onToggleLocale,
  onToggleTheme,
  onRefresh,
  onJumpToHealth,
}: HeaderProps) {
  // Exclude info-level diagnostics (e.g. L1-L3 locale hints) from the header alert counter.
  const alertCount = ir
    ? ir.diagnostics.filter((diag) => diag.severity !== 'info').length + ir.orphan_code_links.length
    : 0
  const statusKey = (ir ? `status.${ir.summary.overall_status}` : 'status.none') as MessageKey
  const statusColor = ir ? STATUS_COLORS[ir.summary.overall_status] : STATUS_COLORS.none

  return (
    <header className="app-header">
      <div className="header-row">
        <div className="brand-group">
          <span className="brand-identity">
            <img
              src={spurolabeSymbolUrl}
              alt=""
              aria-hidden="true"
              className="brand-icon"
              width={26}
              height={26}
            />
            <strong className="brand-name">{t(locale, 'brand')}</strong>
          </span>
          <span className="mode-badge" data-mode={mode}>
            {t(locale, mode === 'snapshot' ? 'mode.snapshot' : 'mode.live')}
          </span>
          {ir && (
            <span className="status-pill" style={{ borderColor: statusColor, color: statusColor }}>
              <span className="status-dot" style={{ backgroundColor: statusColor }} />
              {t(locale, statusKey)}
            </span>
          )}
          {ir && (
            <span className="leaf-summary">
              {t(locale, 'header.leafSummary', {
                total: ir.summary.counts.leaf_requirements_total,
                pass: ir.summary.counts.pass,
                warn: ir.summary.counts.warn,
                fail: ir.summary.counts.fail,
                unlinked: ir.summary.counts.unlinked,
              })}
            </span>
          )}
        </div>

        <div className="meta-group">
          {ir && (
            <>
              <span className="meta-chip" title={ir.provenance.git_commit ?? undefined}>
                git: {shortCommit(ir.provenance.git_commit, ir.provenance.git_dirty)}
              </span>
              <span className="meta-chip">
                {t(locale, 'header.testsAt')}:{' '}
                {formatTimestamp(ir.provenance.test_report_timestamp)}
              </span>
              <button
                type="button"
                className={`alert-badge ${alertCount > 0 ? 'has-alerts' : ''}`}
                onClick={onJumpToHealth}
              >
                {t(locale, 'header.healthAlert', { count: alertCount })}
              </button>
            </>
          )}

          <EditorLinkMenu
            workspaceRoot={ir?.workspace_root ?? null}
            config={editorLinkConfig}
            detectedWslDistro={detectedWslDistro}
            locale={locale}
            onChange={onChangeEditorLinkConfig}
          />

          <button
            type="button"
            className="theme-toggle"
            onClick={onToggleTheme}
            aria-label={t(locale, 'header.toggleTheme')}
          >
            {theme === 'light'
              ? `☾ ${t(locale, 'header.themeDark')}`
              : `☀ ${t(locale, 'header.themeLight')}`}
          </button>

          <button
            type="button"
            className="locale-toggle"
            onClick={onToggleLocale}
            aria-label="Toggle language"
          >
            {locale === 'en' ? 'EN / 日本語' : '日本語 / EN'}
          </button>

          {mode === 'snapshot' && ir && (
            <span className="timestamp">
              {t(locale, 'header.generatedAt')}: {formatTimestamp(ir.generated_at)}
            </span>
          )}

          {mode === 'live' && (
            <button type="button" className="refresh-btn" onClick={onRefresh} disabled={loading}>
              {t(locale, loading ? 'header.refreshing' : 'header.refresh')}
            </button>
          )}
        </div>
      </div>
    </header>
  )
}
