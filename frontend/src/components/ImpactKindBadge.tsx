import { t, type Locale, type MessageKey } from '../i18n'

/**
 * Node categories displayed in the Impact View tree and What-If target picker.
 */
export type ImpactNodeKind = 'component' | 'function' | 'requirement' | 'use_case' | 'test'

const KIND_CLASS: Record<ImpactNodeKind, string> = {
  component: 'is-comp',
  function: 'is-func',
  requirement: 'is-req',
  use_case: 'is-uc',
  test: 'is-test',
}

const KIND_LABEL_KEY: Record<ImpactNodeKind, MessageKey> = {
  component: 'impact.kindComponent',
  function: 'impact.kindFunction',
  requirement: 'impact.kindRequirement',
  use_case: 'impact.kindUseCase',
  test: 'impact.kindTest',
}

/**
 * Self-contained inline SVG icon and semantic badge identifying node kind at a glance.
 */
// @func FUNC-UI-0003
export function ImpactKindBadge({ kind, locale }: { kind: ImpactNodeKind; locale: Locale }) {
  return (
    <span className={`impact-kind-badge ${KIND_CLASS[kind]}`}>
      <svg className="impact-kind-icon" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        {kind === 'component' && (
          <path
            d="M2.5 4.5 8 2l5.5 2.5v7L8 14l-5.5-2.5v-7Zm0 0L8 7l5.5-2.5M8 7v7"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinejoin="round"
          />
        )}
        {kind === 'function' && (
          <path
            d="M9 1.5 3.5 9H8l-1 5.5L12.5 7H8l1-5.5Z"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinejoin="round"
          />
        )}
        {kind === 'requirement' && (
          <path
            d="M4 2.5h8v11H4v-11Zm2 3h4m-4 2.5h4m-4 2.5h2.5"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}
        {kind === 'use_case' && (
          <path
            d="M8 6.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm-4.5 7c0-2.5 2-4 4.5-4s4.5 1.5 4.5 4"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}
        {kind === 'test' && (
          <path
            d="M8 14a6 6 0 1 0 0-12 6 6 0 0 0 0 12Zm-2.3-5.8 1.6 1.7 3.2-3.4"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}
      </svg>
      <span>{t(locale, KIND_LABEL_KEY[kind])}</span>
    </span>
  )
}
