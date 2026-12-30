import type { CommonIR, IRAttachmentKind } from '../types/ir'

export type DashboardMode = 'snapshot' | 'live'

export interface HealthPayload {
  status: string
  version: string
  workspace_root: string
  wsl_distro?: string | null
}

export interface AttachmentPreviewPayload {
  path: string
  name: string
  kind: IRAttachmentKind
  media_type: string
  size_bytes: number
  truncated: boolean
  content: string | null
}

export interface SourceBlockPreviewPayload {
  file: string
  line: number
  end_line: number
  total_lines: number
  truncated: boolean
  content: string
}

/**
 * Read embedded IR synchronously when running as an offline single-file HTML snapshot.
 * Returns undefined when running in Live Dashboard mode against FastAPI.
 */
export function getEmbeddedIR(): CommonIR | undefined {
  return window.__SPUROLABE_IR__
}

/**
 * Fetch /api/health metadata (such as detected WSL2 distro) without failing dashboard startup.
 */
export async function fetchLiveHealth(): Promise<HealthPayload | null> {
  try {
    const response = await fetch('/api/health')
    if (!response.ok) {
      return null
    }
    return (await response.json()) as HealthPayload
  } catch {
    return null
  }
}

/**
 * Extract an actionable error message from FastAPI JSON responses (`detail` or `error`).
 */
async function extractApiErrorMessage(response: Response, fallback: string): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown; error?: unknown }
    if (typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail
    }
    if (typeof body.error === 'string' && body.error.trim()) {
      return body.error
    }
  } catch {
    // Fall back to status-based message when the error body is not JSON.
  }
  return fallback
}

/**
 * Fetch the latest Common IR v0.2.0 payload from the local FastAPI backend.
 */
// @func FUNC-UI-0001
export async function fetchLiveIR(): Promise<CommonIR> {
  const response = await fetch('/api/ir')
  if (!response.ok) {
    throw new Error(
      await extractApiErrorMessage(response, `GET /api/ir failed with status ${response.status}`),
    )
  }
  return (await response.json()) as CommonIR
}

/**
 * Trigger backend re-analysis via POST /api/refresh in Live Dashboard mode.
 */
export async function refreshLiveIR(): Promise<CommonIR> {
  const response = await fetch('/api/refresh', { method: 'POST' })
  if (!response.ok) {
    throw new Error(
      await extractApiErrorMessage(
        response,
        `POST /api/refresh failed with status ${response.status}`,
      ),
    )
  }
  return (await response.json()) as CommonIR
}

/**
 * Build the read-only local endpoint URL for streaming an attachment asset.
 */
export function buildAttachmentAssetUrl(path: string): string {
  return `/api/attachments?path=${encodeURIComponent(path)}`
}

/**
 * Fetch bounded text/JSON/Markdown attachment preview metadata from FastAPI.
 */
export async function fetchAttachmentPreview(path: string): Promise<AttachmentPreviewPayload> {
  const response = await fetch(buildAttachmentAssetUrl(path))
  if (!response.ok) {
    throw new Error(
      await extractApiErrorMessage(
        response,
        `GET /api/attachments failed with status ${response.status}`,
      ),
    )
  }
  return (await response.json()) as AttachmentPreviewPayload
}

/**
 * Fetch the full semantic code block for a truncated snippet in Live Dashboard mode.
 */
export async function fetchSourceBlockPreview(
  path: string,
  line: number,
): Promise<SourceBlockPreviewPayload> {
  const params = new URLSearchParams({ path, line: String(line) })
  const response = await fetch(`/api/source?${params.toString()}`)
  if (!response.ok) {
    throw new Error(
      await extractApiErrorMessage(
        response,
        `GET /api/source failed with status ${response.status}`,
      ),
    )
  }
  return (await response.json()) as SourceBlockPreviewPayload
}
