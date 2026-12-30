import type { XYPosition } from '@xyflow/react'

const LAYOUT_STORAGE_PREFIX = 'spurolabe.layout.'

function buildLayoutStorageKey(workspaceRoot: string): string {
  return `${LAYOUT_STORAGE_PREFIX}${workspaceRoot || 'default'}`
}

/**
 * Load saved node coordinates for the active workspace from localStorage.
 */
// @func FUNC-UI-0004
export function loadLayoutOverrides(workspaceRoot: string): Record<string, XYPosition> {
  try {
    const raw = window.localStorage.getItem(buildLayoutStorageKey(workspaceRoot))
    if (!raw) {
      return {}
    }
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {}
    }

    const result: Record<string, XYPosition> = {}
    for (const [nodeId, pos] of Object.entries(parsed)) {
      if (pos && typeof pos === 'object' && !Array.isArray(pos)) {
        const candidate = pos as Record<string, unknown>
        if (
          typeof candidate.x === 'number' &&
          Number.isFinite(candidate.x) &&
          typeof candidate.y === 'number' &&
          Number.isFinite(candidate.y)
        ) {
          result[nodeId] = { x: candidate.x, y: candidate.y }
        }
      }
    }
    return result
  } catch {
    // Ignore storage access errors in restricted file:// snapshot environments.
    return {}
  }
}

/**
 * Persist dragged node coordinates for the active workspace in localStorage.
 */
export function saveLayoutOverrides(
  workspaceRoot: string,
  overrides: Record<string, XYPosition>,
): void {
  try {
    window.localStorage.setItem(buildLayoutStorageKey(workspaceRoot), JSON.stringify(overrides))
  } catch {
    // Ignore storage access errors in private or restricted file:// contexts.
  }
}

/**
 * Remove saved node coordinate overrides so Dagre automatic layout takes effect again.
 */
export function clearLayoutOverrides(workspaceRoot: string): void {
  try {
    window.localStorage.removeItem(buildLayoutStorageKey(workspaceRoot))
  } catch {
    // Ignore storage errors safely.
  }
}
