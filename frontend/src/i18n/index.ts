import en from './en.json'
import ja from './ja.json'

export type Locale = 'en' | 'ja'
export type Messages = typeof en
export type MessageKey = keyof Messages

// Compile-time check ensures ja.json defines every key present in en.json.
const DICTIONARIES: Record<Locale, Messages> = {
  en,
  ja,
}

const STORAGE_KEY = 'spurolabe.locale'

/**
 * Determine initial UI language from localStorage or browser locale (defaults to English).
 */
export function detectInitialLocale(): Locale {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY)
    if (saved === 'en' || saved === 'ja') {
      return saved
    }
  } catch {
    // Ignore storage access errors in restricted file:// contexts.
  }
  const navLang = typeof navigator !== 'undefined' ? navigator.language.toLowerCase() : 'en'
  return navLang.startsWith('ja') ? 'ja' : 'en'
}

/**
 * Persist user language selection safely across sessions.
 */
export function persistLocale(locale: Locale): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, locale)
  } catch {
    // Ignore storage errors in private or sandboxed browser contexts.
  }
}

/**
 * Translate a UI message key for the active locale with optional {placeholder} values.
 */
// @func FUNC-UI-0001
export function t(
  locale: Locale,
  key: MessageKey,
  params?: Record<string, string | number>,
): string {
  const template = DICTIONARIES[locale][key] ?? DICTIONARIES.en[key]
  if (!params) {
    return template
  }
  return template.replace(/\{(\w+)\}/g, (_, name: string) =>
    params[name] !== undefined ? String(params[name]) : `{${name}}`,
  )
}
