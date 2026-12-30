/**
 * Light/dark theme detection, DOM synchronization, and localStorage persistence.
 */

export type Theme = 'light' | 'dark'

const THEME_STORAGE_KEY = 'spurolabe.theme'

/**
 * Determine initial color theme from localStorage or OS prefers-color-scheme.
 */
export function detectInitialTheme(): Theme {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY)
    if (saved === 'light' || saved === 'dark') {
      return saved
    }
  } catch {
    // Ignore storage access errors in restricted file:// contexts.
  }

  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    if (window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return 'dark'
    }
  }
  return 'light'
}

/**
 * Apply the active theme to the root <html> element for CSS variable selectors.
 */
// @func FUNC-UI-0001
export function applyTheme(theme: Theme): void {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = theme
  }
}

/**
 * Persist user theme choice safely across sessions.
 */
export function persistTheme(theme: Theme): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme)
  } catch {
    // Ignore storage errors in private or sandboxed browser contexts.
  }
}
