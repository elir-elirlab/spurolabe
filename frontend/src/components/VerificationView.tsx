import { useEffect, useMemo, useRef, useState } from 'react'
import {
  fetchSourceBlockPreview,
  type DashboardMode,
  type SourceBlockPreviewPayload,
} from '../data/irLoader'
import { t, type Locale, type MessageKey } from '../i18n'
import type { CommonIR, IRCodeAttributionFinding, IRStatus } from '../types/ir'
import type { Selection } from '../types/selection'
import {
  formatDurationMs,
  MODEL_CHECK_COLORS,
  MODEL_VERIF_COLORS,
  STATUS_COLORS,
  summarizeTestCase,
} from '../utils/irFormat'
import { formatFlooredPercent, isUnmodeledDiagnostic } from '../utils/summaryMetrics'
import { AttributionKindBadge, AttributionKindIcon } from './AttributionKindBadge'
import { useEditorLink } from './editorLinkContext'
import { HighlightedCode } from './HighlightedCode'
import { TestOutcomeBadges } from './TestOutcomeBadges'

export type AttributionFilter = 'all' | 'entrypoint' | 'file' | 'function' | 'uncovered_behavior'

interface PreviewState {
  loading: boolean
  open: boolean
  error: string | null
  data: SourceBlockPreviewPayload | null
}

interface VerificationViewProps {
  ir: CommonIR
  mode: DashboardMode
  locale: Locale
  selection: Selection | null
  healthFocusTick: number
  attributionFocusRequest?: { tick: number; filter?: AttributionFilter } | null
  onSelect: (selection: Selection) => void
}

const ATTENTION_ORDER: Record<IRStatus, number> = {
  fail: 0,
  unlinked: 1,
  warn: 2,
  pass: 3,
}

/**
 * Screen 3 (Verify): Test execution table, attention leaf requirements, and model/link health.
 */
// @func FUNC-UI-0005
export function VerificationView({
  ir,
  mode,
  locale,
  selection,
  healthFocusTick,
  attributionFocusRequest,
  onSelect,
}: VerificationViewProps) {
  const { buildUri, editorLabel } = useEditorLink()
  const healthSectionRef = useRef<HTMLElement | null>(null)
  const attributionSectionRef = useRef<HTMLElement | null>(null)
  const [attrFilter, setAttrFilter] = useState<AttributionFilter>(() =>
    attributionFocusRequest?.filter ? attributionFocusRequest.filter : 'all',
  )
  const [lastAttrFocusTick, setLastAttrFocusTick] = useState<number>(
    () => attributionFocusRequest?.tick ?? 0,
  )
  const [gitChangedOnly, setGitChangedOnly] = useState<boolean>(false)
  const [previews, setPreviews] = useState<Record<string, PreviewState>>({})

  if (attributionFocusRequest && attributionFocusRequest.tick !== lastAttrFocusTick) {
    setLastAttrFocusTick(attributionFocusRequest.tick)
    setAttrFilter(attributionFocusRequest.filter ?? 'all')
    setGitChangedOnly(false)
  }

  useEffect(() => {
    if (healthFocusTick > 0) {
      healthSectionRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
    }
  }, [healthFocusTick])

  const attrFocusTick = attributionFocusRequest?.tick ?? 0
  useEffect(() => {
    if (attrFocusTick > 0) {
      attributionSectionRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
    }
  }, [attrFocusTick])

  const generalDiagnostics = useMemo(
    () => ir.diagnostics.filter((diag) => !isUnmodeledDiagnostic(diag)),
    [ir.diagnostics],
  )

  const codeAttr = ir.code_attribution ?? null
  const attrCounts = useMemo(() => {
    const findings = codeAttr?.findings ?? []
    let entrypoints = 0
    let files = 0
    let functions = 0
    let uncovered = 0
    let changed = 0
    for (const item of findings) {
      if (item.code === 'U2_UNMODELED_ENTRYPOINT') entrypoints += 1
      else if (item.code === 'U1_UNMODELED_FILE') files += 1
      else if (item.code === 'U3_UNMODELED_FUNCTION') functions += 1
      else if (item.code === 'U4_UNCOVERED_BEHAVIOR') uncovered += 1
      if (item.is_changed_in_git) changed += 1
    }
    return { total: findings.length, entrypoints, files, functions, uncovered, changed }
  }, [codeAttr])

  const filteredFindings = useMemo(() => {
    const findings = codeAttr?.findings ?? []
    return findings.filter((item) => {
      if (attrFilter !== 'all' && item.kind !== attrFilter) {
        return false
      }
      if (gitChangedOnly && !item.is_changed_in_git) {
        return false
      }
      return true
    })
  }, [codeAttr, attrFilter, gitChangedOnly])

  const handleTogglePreview = async (item: IRCodeAttributionFinding) => {
    const existing = previews[item.finding_id]
    if (existing?.open) {
      setPreviews((prev) => ({
        ...prev,
        [item.finding_id]: { ...existing, open: false },
      }))
      return
    }
    if (existing?.data) {
      setPreviews((prev) => ({
        ...prev,
        [item.finding_id]: { ...existing, open: true, error: null },
      }))
      return
    }
    setPreviews((prev) => ({
      ...prev,
      [item.finding_id]: { loading: true, open: true, error: null, data: null },
    }))
    try {
      const payload = await fetchSourceBlockPreview(item.file, item.line)
      setPreviews((prev) => ({
        ...prev,
        [item.finding_id]: { loading: false, open: true, error: null, data: payload },
      }))
    } catch (err) {
      setPreviews((prev) => ({
        ...prev,
        [item.finding_id]: {
          loading: false,
          open: true,
          error: err instanceof Error ? err.message : String(err),
          data: null,
        },
      }))
    }
  }

  const attentionReqs = useMemo(() => {
    return ir.requirements
      .filter((req) => req.is_leaf && req.overall_status !== 'pass')
      .slice()
      .sort((a, b) => ATTENTION_ORDER[a.overall_status] - ATTENTION_ORDER[b.overall_status])
  }, [ir.requirements])

  const modelCheckedReqs = useMemo(
    () =>
      ir.requirements.filter(
        (req) =>
          req.constraints.length > 0 ||
          req.model_verifications.length > 0 ||
          req.model_check_status !== 'not_applicable',
      ),
    [ir.requirements],
  )

  const selectedTestId = selection?.kind === 'testCase' ? selection.testId : null
  const selectedReqId = selection?.kind === 'requirement' ? selection.reqId : null

  return (
    <div className="panel-scroll verification-stack">
      <section className="section-block">
        <h2 className="section-title">{t(locale, 'verification.attentionTitle')}</h2>
        {attentionReqs.length === 0 ? (
          <p className="muted">{t(locale, 'verification.attentionEmpty')}</p>
        ) : (
          <div className="attention-grid">
            {attentionReqs.map((req) => {
              const color = STATUS_COLORS[req.overall_status]
              return (
                <button
                  key={req.req_id}
                  type="button"
                  className="attention-card"
                  style={{ borderLeftColor: color }}
                  onClick={() => onSelect({ kind: 'requirement', reqId: req.req_id })}
                >
                  <div className="attention-top">
                    <code>{req.req_id}</code>
                    <span style={{ color }}>
                      {t(locale, `status.${req.overall_status}` as MessageKey)}
                    </span>
                  </div>
                  <span className="attention-label">{req.title}</span>
                </button>
              )
            })}
          </div>
        )}
      </section>

      {modelCheckedReqs.length > 0 && (
        <section className="section-block">
          <h2 className="section-title">
            {t(locale, 'verification.modelSectionTitle')} ({modelCheckedReqs.length})
          </h2>
          <table className="data-table">
            <thead>
              <tr>
                <th>{t(locale, 'verification.colReqs')}</th>
                <th>{t(locale, 'verification.colModelStatus')}</th>
                <th>{t(locale, 'verification.colConstraints')}</th>
                <th>{t(locale, 'verification.colVerifications')}</th>
              </tr>
            </thead>
            <tbody>
              {modelCheckedReqs.map((req) => {
                const checkColor = MODEL_CHECK_COLORS[req.model_check_status]
                const isSelected = selectedReqId === req.req_id

                return (
                  <tr
                    key={req.req_id}
                    className={`clickable-row ${isSelected ? 'is-selected' : ''}`}
                    onClick={() => onSelect({ kind: 'requirement', reqId: req.req_id })}
                  >
                    <td>
                      <div className="req-title-cell">
                        <code>{req.req_id}</code>
                        <strong>{req.title}</strong>
                      </div>
                    </td>
                    <td>
                      <span
                        className="status-pill compact"
                        style={{ borderColor: checkColor, color: checkColor }}
                      >
                        {t(locale, `modelCheck.${req.model_check_status}` as MessageKey)}
                      </span>
                    </td>
                    <td>
                      {req.constraints.length === 0 ? (
                        <span className="muted">—</span>
                      ) : (
                        <div className="model-verif-inline-list">
                          {req.constraints.map((expr, idx) => (
                            <code key={idx} className="row-subtext">
                              {expr}
                            </code>
                          ))}
                        </div>
                      )}
                    </td>
                    <td>
                      {req.model_verifications.length === 0 ? (
                        <span className="muted">—</span>
                      ) : (
                        <div className="model-verif-inline-list">
                          {req.model_verifications.map((mv, idx) => {
                            const vColor = MODEL_VERIF_COLORS[mv.verdict]
                            const shortCase = mv.case_qname.split('::').pop() ?? mv.case_qname
                            return (
                              <div
                                key={`${mv.case_qname}-${idx}`}
                                className="model-verif-inline-row"
                              >
                                <code>{shortCase}</code>
                                <span
                                  className="status-pill compact"
                                  style={{ borderColor: vColor, color: vColor }}
                                >
                                  {t(locale, `modelVerif.${mv.verdict}` as MessageKey)}
                                </span>
                                {mv.strength && <span className="row-subtext">{mv.strength}</span>}
                                {mv.location && (
                                  <a
                                    className="vscode-link"
                                    href={buildUri(
                                      ir.workspace_root,
                                      mv.location.file,
                                      mv.location.line,
                                    )}
                                    onClick={(event) => event.stopPropagation()}
                                  >
                                    {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                                  </a>
                                )}
                              </div>
                            )
                          })}
                        </div>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </section>
      )}

      {codeAttr && (
        <section
          id="code-attribution-section"
          ref={attributionSectionRef}
          className="section-block"
        >
          <div className="attr-section-header">
            <h2 className="section-title">{t(locale, 'verification.attributionTitle')}</h2>
            <span
              className="status-pill compact"
              style={{
                borderColor:
                  codeAttr.findings.length === 0
                    ? STATUS_COLORS.pass
                    : codeAttr.policy.enforcement === 'fail'
                      ? STATUS_COLORS.fail
                      : STATUS_COLORS.warn,
                color:
                  codeAttr.findings.length === 0
                    ? STATUS_COLORS.pass
                    : codeAttr.policy.enforcement === 'fail'
                      ? STATUS_COLORS.fail
                      : STATUS_COLORS.warn,
              }}
            >
              {formatFlooredPercent(
                codeAttr.metrics.attribution_ratio,
                codeAttr.metrics.unmodeled_symbols,
              )}
              %
            </span>
          </div>

          <div className="attr-meta-row">
            <span className="meta-chip">
              {t(locale, 'verification.attrPolicyMode', { mode: codeAttr.policy.mode })}
            </span>
            <span className="meta-chip">
              {t(locale, 'verification.attrPolicyScope', { scope: codeAttr.policy.scope })}
            </span>
            <span className="meta-chip">
              {t(locale, 'verification.attrPolicyEnforcement', {
                enforcement: codeAttr.policy.enforcement,
              })}
            </span>
            {codeAttr.dynamic_coverage.enabled && codeAttr.dynamic_coverage.summary ? (
              <>
                <span className="meta-chip is-covered">
                  {t(locale, 'verification.dynamicCoverageRate', {
                    pct: Math.round(codeAttr.dynamic_coverage.summary.line_rate * 1000) / 10,
                    covered: codeAttr.dynamic_coverage.summary.lines_covered,
                    total: codeAttr.dynamic_coverage.summary.lines_total,
                  })}
                </span>
                {codeAttr.policy.coverage_enforcement && (
                  <span className="meta-chip">
                    {t(locale, 'verification.attrCoverageEnforcement', {
                      enforcement: codeAttr.policy.coverage_enforcement,
                    })}
                  </span>
                )}
              </>
            ) : (
              <span className="meta-chip">{t(locale, 'verification.dynamicCoverageOff')}</span>
            )}
          </div>

          {mode === 'snapshot' && (
            <p className="attr-snapshot-note">
              {t(locale, 'verification.attrSnapshotNote', { editor: editorLabel })}
            </p>
          )}

          <div className="health-subsection">
            <h3>
              {t(locale, 'verification.unmodeledTitle')} ({codeAttr.findings.length})
            </h3>
            {codeAttr.findings.length === 0 ? (
              <p className="muted">{t(locale, 'verification.unmodeledEmpty')}</p>
            ) : (
              <>
                <div className="attr-filter-bar" role="group">
                  {(
                    [
                      ['all', t(locale, 'verification.attrFilterAll', { count: attrCounts.total })],
                      [
                        'entrypoint',
                        t(locale, 'verification.attrFilterEntrypoints', {
                          count: attrCounts.entrypoints,
                        }),
                      ],
                      [
                        'file',
                        t(locale, 'verification.attrFilterFiles', { count: attrCounts.files }),
                      ],
                      [
                        'function',
                        t(locale, 'verification.attrFilterFunctions', {
                          count: attrCounts.functions,
                        }),
                      ],
                      ...(attrCounts.uncovered > 0
                        ? ([
                            [
                              'uncovered_behavior',
                              t(locale, 'verification.attrFilterUncovered', {
                                count: attrCounts.uncovered,
                              }),
                            ],
                          ] as Array<[AttributionFilter, string]>)
                        : []),
                    ] as Array<[AttributionFilter, string]>
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      className={`filter-btn attr-filter-btn ${attrFilter === key ? 'is-active' : ''}`}
                      onClick={() => setAttrFilter(key)}
                    >
                      {key !== 'all' && <AttributionKindIcon kind={key} />}
                      <span>{label}</span>
                    </button>
                  ))}
                  {attrCounts.changed > 0 && (
                    <button
                      type="button"
                      className={`filter-btn ${gitChangedOnly ? 'is-active' : ''}`}
                      onClick={() => setGitChangedOnly((prev) => !prev)}
                    >
                      {t(locale, 'verification.attrFilterChanged', { count: attrCounts.changed })}
                    </button>
                  )}
                </div>

                {filteredFindings.length === 0 ? (
                  <p className="muted">{t(locale, 'verification.unmodeledFilterEmpty')}</p>
                ) : (
                  <ul className="health-list">
                    {filteredFindings.map((item) => {
                      const preview = previews[item.finding_id]
                      const isUncovered = item.code === 'U4_UNCOVERED_BEHAVIOR'
                      const isFail = isUncovered
                        ? codeAttr.policy.coverage_enforcement === 'fail'
                        : codeAttr.policy.enforcement === 'fail'
                      const cov = item.dynamic_coverage
                      return (
                        <li
                          key={item.finding_id}
                          className={`attr-finding-card ${
                            isFail ? 'is-error' : isUncovered ? 'is-info' : 'is-warn'
                          }`}
                        >
                          <div className="attr-finding-top">
                            <div className="attr-finding-main">
                              <div className="attr-finding-badges">
                                <AttributionKindBadge
                                  code={item.code}
                                  kind={item.kind}
                                  locale={locale}
                                />
                                <span className="meta-chip">{item.language}</span>
                                <span className="meta-chip">{item.visibility}</span>
                                {item.is_changed_in_git && (
                                  <span className="meta-chip is-warn">
                                    {t(locale, 'impact.gitChangedBadge')}
                                  </span>
                                )}
                                {isUncovered && cov && cov.total_lines !== null && (
                                  <span className="meta-chip is-danger">
                                    {t(locale, 'verification.attrCovUncovered', {
                                      total: cov.total_lines,
                                    })}
                                  </span>
                                )}
                                {!isUncovered && cov && cov.status === 'covered' && (
                                  <span className="meta-chip is-covered">
                                    {t(locale, 'verification.attrCovExecuted', {
                                      hit: cov.hit_lines ?? 0,
                                      total: cov.total_lines ?? 0,
                                    })}
                                  </span>
                                )}
                                {!isUncovered && cov && cov.status === 'uncovered' && (
                                  <span className="meta-chip is-warn">
                                    {t(locale, 'verification.attrCovNotExecuted', {
                                      total: cov.total_lines ?? 0,
                                    })}
                                  </span>
                                )}
                              </div>
                              <strong className="attr-finding-symbol">
                                {item.symbol ?? item.file}
                              </strong>
                              <code className="row-subtext">
                                {item.file}:{item.line}
                              </code>
                              {isUncovered &&
                                cov &&
                                (cov.reaching_func_ids.length > 0 ||
                                  cov.linked_req_ids.length > 0) && (
                                  <div className="attr-trace-pills">
                                    {cov.reaching_func_ids.map((funcId) => (
                                      <button
                                        key={`fn:${funcId}`}
                                        type="button"
                                        className="inline-link-pill"
                                        onClick={() => onSelect({ kind: 'feature', funcId })}
                                      >
                                        {funcId}
                                      </button>
                                    ))}
                                    {cov.linked_req_ids.map((reqId) => (
                                      <button
                                        key={`rq:${reqId}`}
                                        type="button"
                                        className="inline-link-pill"
                                        onClick={() => onSelect({ kind: 'requirement', reqId })}
                                      >
                                        {reqId}
                                      </button>
                                    ))}
                                  </div>
                                )}
                            </div>

                            <div className="attr-finding-actions">
                              {mode === 'live' && (
                                <button
                                  type="button"
                                  className={`snippet-action-btn ${preview?.open ? 'is-active' : ''}`}
                                  disabled={preview?.loading}
                                  onClick={() => {
                                    void handleTogglePreview(item)
                                  }}
                                >
                                  {preview?.loading
                                    ? t(locale, 'verification.attrPreviewLoading')
                                    : preview?.open
                                      ? t(locale, 'verification.attrHidePreview')
                                      : t(locale, 'verification.attrPreviewCode')}
                                </button>
                              )}
                              <a
                                className="vscode-link"
                                href={buildUri(ir.workspace_root, item.file, item.line)}
                              >
                                {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                              </a>
                            </div>
                          </div>

                          {mode === 'live' && preview?.open && (
                            <div className="attr-preview-box">
                              {preview.loading && (
                                <p className="muted attr-preview-status">
                                  {t(locale, 'verification.attrPreviewLoading')}
                                </p>
                              )}
                              {preview.error && (
                                <p className="snippet-error" role="alert">
                                  {preview.error}
                                </p>
                              )}
                              {preview.data && (
                                <>
                                  <pre className="snippet-pre">
                                    <HighlightedCode
                                      code={preview.data.content}
                                      filePath={item.file}
                                    />
                                  </pre>
                                  {preview.data.truncated && (
                                    <p className="snippet-byte-note-inline attr-preview-note">
                                      {t(locale, 'snippet.byteLimitNote')}
                                    </p>
                                  )}
                                </>
                              )}
                            </div>
                          )}
                        </li>
                      )
                    })}
                  </ul>
                )}
              </>
            )}
          </div>

          <div className="health-subsection">
            <h3>
              {t(locale, 'verification.ignoredTitle')} ({codeAttr.ignored.length})
            </h3>
            {codeAttr.ignored.length === 0 ? (
              <p className="muted">{t(locale, 'verification.ignoredEmpty')}</p>
            ) : (
              <ul className="health-list">
                {codeAttr.ignored.map((ign, idx) => (
                  <li
                    key={`${ign.file}:${ign.line}:${ign.symbol ?? 'file'}:${idx}`}
                    className="health-item is-info"
                  >
                    <div className="attr-ignored-body">
                      <div className="attr-finding-badges">
                        <span className="meta-chip">{ign.scope}</span>
                        <strong>{ign.symbol ?? ign.file}</strong>
                      </div>
                      <p className="diag-message">{ign.reason}</p>
                      <code className="row-subtext">
                        {ign.file}:{ign.line}
                      </code>
                    </div>
                    <a
                      className="vscode-link"
                      href={buildUri(ir.workspace_root, ign.file, ign.line)}
                    >
                      {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      )}

      <section id="health-section" ref={healthSectionRef} className="section-block">
        <h2 className="section-title">{t(locale, 'verification.healthTitle')}</h2>

        <div className="health-subsection">
          <h3>
            {t(locale, 'verification.orphansTitle')} ({ir.orphan_code_links.length})
          </h3>
          {ir.orphan_code_links.length === 0 ? (
            <p className="muted">{t(locale, 'verification.orphansEmpty')}</p>
          ) : (
            <ul className="health-list">
              {ir.orphan_code_links.map((orphan, idx) => (
                <li
                  key={`${orphan.tag_id}-${orphan.file}-${orphan.line}-${idx}`}
                  className="health-item is-warn"
                >
                  <div>
                    <code>
                      @{orphan.tag_kind} {orphan.tag_id}
                    </code>{' '}
                    ({orphan.role})
                    <span className="row-subtext">
                      {orphan.file}:{orphan.line}
                      {orphan.symbol ? ` · ${orphan.symbol}` : ''}
                    </span>
                  </div>
                  <a
                    className="vscode-link"
                    href={buildUri(ir.workspace_root, orphan.file, orphan.line)}
                  >
                    {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="health-subsection">
          <h3>
            {t(locale, 'verification.diagnosticsTitle')} ({generalDiagnostics.length})
          </h3>
          {generalDiagnostics.length === 0 ? (
            <p className="muted">{t(locale, 'verification.diagnosticsEmpty')}</p>
          ) : (
            <ul className="health-list">
              {generalDiagnostics.map((diag, idx) => (
                <li
                  key={`${diag.code}-${idx}`}
                  className={`health-item ${
                    diag.severity === 'error'
                      ? 'is-error'
                      : diag.severity === 'info'
                        ? 'is-info'
                        : 'is-warn'
                  }`}
                >
                  <div>
                    <strong>[{diag.severity.toUpperCase()}]</strong> <code>{diag.source}</code>{' '}
                    <code>{diag.code}</code>
                    <p className="diag-message">{diag.message}</p>
                    {diag.location && (
                      <code className="row-subtext">
                        {diag.location.file}:{diag.location.line}
                      </code>
                    )}
                  </div>
                  {diag.location && (
                    <a
                      className="vscode-link"
                      href={buildUri(ir.workspace_root, diag.location.file, diag.location.line)}
                    >
                      {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                    </a>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section className="section-block">
        <h2 className="section-title">
          {t(locale, 'verification.testsTitle')} ({ir.test_cases.length})
        </h2>
        {ir.test_cases.length === 0 ? (
          <p className="muted">{t(locale, 'verification.testsEmpty')}</p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>{t(locale, 'verification.colTest')}</th>
                <th>{t(locale, 'verification.colReqs')}</th>
                <th>{t(locale, 'verification.colResults')}</th>
                <th>{t(locale, 'verification.colDuration')}</th>
              </tr>
            </thead>
            <tbody>
              {ir.test_cases.map((tc) => {
                const summary = summarizeTestCase(tc)
                const isSelected = selectedTestId === tc.test_id

                return (
                  <tr
                    key={tc.test_id}
                    className={`clickable-row ${isSelected ? 'is-selected' : ''}`}
                    onClick={() => onSelect({ kind: 'testCase', testId: tc.test_id })}
                  >
                    <td>
                      <div className="test-id-cell">
                        <strong>{tc.symbol}</strong>
                        <code className="row-subtext">
                          {tc.file}:{tc.line}
                        </code>
                        {summary.firstFailureMessage && (
                          <span className="failure-preview">{summary.firstFailureMessage}</span>
                        )}
                      </div>
                    </td>
                    <td>
                      <div className="pill-list">
                        {tc.req_ids.map((reqId) => (
                          <button
                            key={reqId}
                            type="button"
                            className="inline-link-pill"
                            onClick={(event) => {
                              event.stopPropagation()
                              onSelect({ kind: 'requirement', reqId })
                            }}
                          >
                            {reqId}
                          </button>
                        ))}
                      </div>
                    </td>
                    <td>
                      <TestOutcomeBadges tc={tc} summary={summary} locale={locale} />
                    </td>
                    <td className="mono-cell">{formatDurationMs(summary.totalDurationMs)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
