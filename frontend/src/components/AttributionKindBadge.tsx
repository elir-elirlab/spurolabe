import { t, type Locale, type MessageKey } from '../i18n'
import type { IRCodeAttributionFinding } from '../types/ir'

export type AttributionKind = IRCodeAttributionFinding['kind']

const KIND_CLASS: Record<AttributionKind, string> = {
  entrypoint: 'is-entrypoint',
  file: 'is-file',
  function: 'is-function',
  uncovered_behavior: 'is-uncovered',
}

const KIND_LABEL_KEY: Record<AttributionKind, MessageKey> = {
  entrypoint: 'verification.attrKindEntrypoint',
  file: 'verification.attrKindFile',
  function: 'verification.attrKindFunction',
  uncovered_behavior: 'verification.attrKindUncovered',
}

const KIND_TOOLTIP_KEY: Record<AttributionKind, MessageKey> = {
  entrypoint: 'verification.attrKindTooltipEntrypoint',
  file: 'verification.attrKindTooltipFile',
  function: 'verification.attrKindTooltipFunction',
  uncovered_behavior: 'verification.attrKindTooltipUncovered',
}

/**
 * Set B (state-based) 16x16 stroke inline SVG icons for code tracking & coverage findings.
 */
// @func FUNC-UI-0005
export function AttributionKindIcon({ kind }: { kind: AttributionKind }) {
  return (
    <svg className="attr-kind-icon" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      {kind === 'entrypoint' && (
        <>
          {/* Exposed external port / broadcast arcs with center warning exclamation. */}
          <path
            d="M3.6 11.4a5.6 5.6 0 0 1 0-6.8M12.4 4.6a5.6 5.6 0 0 1 0 6.8M5.4 9.7a3.2 3.2 0 0 1 0-3.4M10.6 6.3a3.2 3.2 0 0 1 0 3.4M8 4.2v4.2"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="8" cy="11.3" r="0.8" fill="currentColor" />
        </>
      )}
      {kind === 'file' && (
        <>
          {/* Dashed-border file representing an untracked source file. */}
          <path
            d="M3.5 2.5h5.8l3.2 3.2v7.8H3.5v-11Z"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeDasharray="2.2 1.6"
          />
          <path
            d="M9.3 2.5v3.2h3.2"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </>
      )}
      {kind === 'function' && (
        /* Broken chain link indicating no call/reachability path from a tracked feature. */
        <path
          d="M6.3 9.7 4.7 11.3a2.2 2.2 0 0 1-3.1-3.1l1.6-1.6m6.5-.3 1.6-1.6a2.2 2.2 0 0 1 3.1 3.1l-1.6 1.6M5.2 2.6l.6 1.8m4.4 7.2.6 1.8"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
      {kind === 'uncovered_behavior' && (
        <>
          {/* Slashed shield denoting zero executed test-coverage evidence. */}
          <path
            d="M8 2 3.2 4v3.8c0 3 2.1 5.4 4.8 6.2 2.7-.8 4.8-3.2 4.8-6.2V4L8 2Z"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M2.5 13.5 13.5 2.5"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
          />
        </>
      )}
    </svg>
  )
}

/**
 * Plain-language code tracking badge with Set B icon; raw U1-U4 codes move to hover tooltip.
 */
// @func FUNC-UI-0005
export function AttributionKindBadge({
  code,
  kind,
  locale,
}: {
  code: IRCodeAttributionFinding['code']
  kind: AttributionKind
  locale: Locale
}) {
  return (
    <span
      className={`attr-kind-badge ${KIND_CLASS[kind]}`}
      title={`${code}: ${t(locale, KIND_TOOLTIP_KEY[kind])}`}
    >
      <AttributionKindIcon kind={kind} />
      <span>{t(locale, KIND_LABEL_KEY[kind])}</span>
    </span>
  )
}
