export const INSPECTOR_WIDTH_STORAGE_KEY = 'spurolabe.inspectorWidth'
export const DEFAULT_INSPECTOR_WIDTH = 420
export const MIN_INSPECTOR_WIDTH = 280
export const MAX_INSPECTOR_WIDTH = 840
const MAX_VIEWPORT_RATIO = 0.65

/**
 * Compute the upper width bound for the docked Inspector pane based on the viewport width.
 */
export function getMaxInspectorWidth(viewportWidth?: number): number {
  const effectiveViewport =
    viewportWidth ??
    (typeof window !== 'undefined' && window.innerWidth > 0 ? window.innerWidth : 0)
  if (effectiveViewport > 0) {
    return Math.max(
      MIN_INSPECTOR_WIDTH,
      Math.min(MAX_INSPECTOR_WIDTH, Math.floor(effectiveViewport * MAX_VIEWPORT_RATIO)),
    )
  }
  return MAX_INSPECTOR_WIDTH
}

/**
 * Clamp a requested Inspector width into the supported pixel range.
 */
// @func FUNC-UI-0001
export function clampInspectorWidth(width: number, viewportWidth?: number): number {
  if (!Number.isFinite(width)) {
    return DEFAULT_INSPECTOR_WIDTH
  }
  const rounded = Math.round(width)
  return Math.max(MIN_INSPECTOR_WIDTH, Math.min(getMaxInspectorWidth(viewportWidth), rounded))
}

/**
 * Load the persisted Inspector width from localStorage, falling back to DEFAULT_INSPECTOR_WIDTH.
 */
// @func FUNC-UI-0001
export function loadInspectorWidth(viewportWidth?: number): number {
  try {
    const raw = window.localStorage.getItem(INSPECTOR_WIDTH_STORAGE_KEY)
    if (!raw) {
      return DEFAULT_INSPECTOR_WIDTH
    }
    const parsed = Number(raw)
    if (!Number.isFinite(parsed) || parsed <= 0) {
      return DEFAULT_INSPECTOR_WIDTH
    }
    return clampInspectorWidth(parsed, viewportWidth)
  } catch {
    // Ignore storage access errors in private or restricted file:// snapshot contexts.
    return DEFAULT_INSPECTOR_WIDTH
  }
}

/**
 * Persist the user-chosen Inspector width to localStorage.
 */
export function saveInspectorWidth(width: number): void {
  try {
    window.localStorage.setItem(INSPECTOR_WIDTH_STORAGE_KEY, String(Math.round(width)))
  } catch {
    // Ignore storage access errors in private or restricted file:// snapshot contexts.
  }
}
