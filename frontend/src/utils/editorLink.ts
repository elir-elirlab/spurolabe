/**
 * Cross-platform editor deep-link builder supporting Windows, macOS, Linux, and WSL2.
 * Persists per-browser editor preferences in localStorage without polluting tracked config files.
 */

export type EditorId = 'vscode' | 'cursor' | 'antigravity' | 'windsurf' | 'vscode-insiders' | 'zed'

export type EditorRemoteMode = 'auto' | 'local' | 'wsl'

export interface EditorPreset {
  id: EditorId
  label: string
  scheme: string
  supportsVscodeRemote: boolean
}

export interface EditorLinkConfig {
  editor: EditorId
  remoteMode: EditorRemoteMode
  wslDistro: string
}

export const EDITOR_PRESETS: readonly EditorPreset[] = [
  { id: 'vscode', label: 'VS Code', scheme: 'vscode', supportsVscodeRemote: true },
  { id: 'cursor', label: 'Cursor', scheme: 'cursor', supportsVscodeRemote: true },
  { id: 'antigravity', label: 'Antigravity', scheme: 'antigravity', supportsVscodeRemote: true },
  { id: 'windsurf', label: 'Windsurf', scheme: 'windsurf', supportsVscodeRemote: true },
  {
    id: 'vscode-insiders',
    label: 'VS Code Insiders',
    scheme: 'vscode-insiders',
    supportsVscodeRemote: true,
  },
  { id: 'zed', label: 'Zed', scheme: 'zed', supportsVscodeRemote: false },
] as const

export const DEFAULT_EDITOR_LINK_CONFIG: EditorLinkConfig = {
  editor: 'vscode',
  remoteMode: 'auto',
  wslDistro: '',
}

export const EDITOR_LINK_STORAGE_KEY = 'spurolabe.editorLink'

const URI_SCHEME_RE = /^([a-zA-Z][a-zA-Z0-9+.-]*):\/\//
const DISALLOWED_SCHEMES = new Set(['javascript', 'data', 'vbscript'])
const WINDOWS_DRIVE_SEGMENT_RE = /^[A-Za-z]:$/
const WINDOWS_DRIVE_ROOT_RE = /^[A-Za-z]:(?:\/|$)/

const PRESET_BY_ID = new Map<EditorId, EditorPreset>(
  EDITOR_PRESETS.map((preset) => [preset.id, preset]),
)

const VALID_REMOTE_MODES = new Set<EditorRemoteMode>(['auto', 'local', 'wsl'])

/**
 * Look up the preset definition for a given editor ID, defaulting to VS Code.
 */
export function getEditorPreset(editor: EditorId): EditorPreset {
  return PRESET_BY_ID.get(editor) ?? EDITOR_PRESETS[0]
}

/**
 * Return true when value starts with a safe explicit URI scheme prefix (e.g. vscode://, cursor://).
 */
export function isExplicitUriPrefix(value: string): boolean {
  const match = URI_SCHEME_RE.exec(value.trim())
  if (!match) {
    return false
  }
  return !DISALLOWED_SCHEMES.has(match[1].toLowerCase())
}

/**
 * Resolve which WSL2 distro (if any) applies given user mode/override and live backend detection.
 */
export function resolveEffectiveWslDistro(
  config: EditorLinkConfig,
  detectedWslDistro: string | null,
): string | null {
  if (config.remoteMode === 'local') {
    return null
  }
  if (config.remoteMode === 'wsl') {
    return config.wslDistro.trim() || detectedWslDistro?.trim() || null
  }
  return detectedWslDistro?.trim() || null
}

/**
 * Encode individual POSIX/Windows path segments while preserving a leading Windows drive colon.
 */
function encodePathSegments(path: string): string {
  return path
    .split('/')
    .map((segment, index) => {
      if (!segment) {
        return ''
      }
      if (index === 0 && WINDOWS_DRIVE_SEGMENT_RE.test(segment)) {
        return segment
      }
      return encodeURIComponent(segment)
    })
    .join('/')
}

/**
 * Check whether WSL2 remote URI generation is active for a specific workspace root path.
 */
export function isWslRemoteActiveForRoot(
  workspaceRoot: string | null | undefined,
  config: EditorLinkConfig,
  detectedWslDistro: string | null,
): boolean {
  const preset = getEditorPreset(config.editor)
  if (!preset.supportsVscodeRemote) {
    return false
  }
  const effectiveDistro = resolveEffectiveWslDistro(config, detectedWslDistro)
  if (!effectiveDistro) {
    return false
  }
  const trimmedRoot = (workspaceRoot ?? '').trim()
  if (!trimmedRoot) {
    return true
  }
  if (URI_SCHEME_RE.test(trimmedRoot)) {
    return false
  }
  const normalizedRoot = trimmedRoot.replace(/\\/g, '/').replace(/\/+$/, '')
  return normalizedRoot.startsWith('/') && !WINDOWS_DRIVE_ROOT_RE.test(normalizedRoot)
}

/**
 * Build an editor deep-link URI for Windows, macOS, Linux, WSL2, or an explicit URI prefix.
 */
// @func FUNC-UI-0002
export function buildEditorUri(
  workspaceRoot: string,
  file: string,
  line: number,
  config: EditorLinkConfig = DEFAULT_EDITOR_LINK_CONFIG,
  detectedWslDistro: string | null = null,
): string {
  const preset = getEditorPreset(config.editor)
  const safeLine = Number.isFinite(line) && line >= 1 ? Math.trunc(line) : 1
  const trimmedRoot = workspaceRoot.trim()
  const normalizedFile = file.replace(/\\/g, '/').replace(/^\/+/, '')
  const encodedFile = encodePathSegments(normalizedFile)

  const schemeMatch = URI_SCHEME_RE.exec(trimmedRoot)
  if (schemeMatch) {
    const scheme = schemeMatch[1].toLowerCase()
    if (DISALLOWED_SCHEMES.has(scheme)) {
      // Never pass through dangerous URI schemes supplied via workspace_root / --link-root.
      return `${preset.scheme}://file/${encodedFile}:${safeLine}`
    }
    const base = trimmedRoot.replace(/\/+$/, '')
    return encodedFile ? `${base}/${encodedFile}:${safeLine}` : `${base}:${safeLine}`
  }

  const normalizedRoot = trimmedRoot.replace(/\\/g, '/').replace(/\/+$/, '')
  const isPosixRoot = normalizedRoot.startsWith('/')
  const isWindowsDrive = WINDOWS_DRIVE_ROOT_RE.test(normalizedRoot)
  const joined = normalizedRoot ? `${normalizedRoot}/${normalizedFile}` : normalizedFile
  // Strip any leading slash before assembling <scheme>://.../<path> so POSIX paths do not double-slash.
  const encodedPath = encodePathSegments(joined.replace(/^\/+/, ''))

  const effectiveDistro = resolveEffectiveWslDistro(config, detectedWslDistro)
  if (effectiveDistro && preset.supportsVscodeRemote && isPosixRoot && !isWindowsDrive) {
    return `${preset.scheme}://vscode-remote/wsl+${encodeURIComponent(effectiveDistro)}/${encodedPath}:${safeLine}`
  }

  return `${preset.scheme}://file/${encodedPath}:${safeLine}`
}

/**
 * Load persisted editor link preferences safely from localStorage, falling back to defaults.
 */
export function detectInitialEditorLinkConfig(): EditorLinkConfig {
  try {
    const raw = window.localStorage.getItem(EDITOR_LINK_STORAGE_KEY)
    if (!raw) {
      return DEFAULT_EDITOR_LINK_CONFIG
    }
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') {
      return DEFAULT_EDITOR_LINK_CONFIG
    }
    const record = parsed as Record<string, unknown>
    const editor: EditorId =
      typeof record.editor === 'string' && PRESET_BY_ID.has(record.editor as EditorId)
        ? (record.editor as EditorId)
        : DEFAULT_EDITOR_LINK_CONFIG.editor
    const remoteMode: EditorRemoteMode =
      typeof record.remoteMode === 'string' &&
      VALID_REMOTE_MODES.has(record.remoteMode as EditorRemoteMode)
        ? (record.remoteMode as EditorRemoteMode)
        : DEFAULT_EDITOR_LINK_CONFIG.remoteMode
    const wslDistro = typeof record.wslDistro === 'string' ? record.wslDistro : ''
    return { editor, remoteMode, wslDistro }
  } catch {
    // Ignore storage or JSON errors in restricted file:// or private browser contexts.
    return DEFAULT_EDITOR_LINK_CONFIG
  }
}

/**
 * Persist editor link preferences safely across sessions.
 */
export function persistEditorLinkConfig(config: EditorLinkConfig): void {
  try {
    window.localStorage.setItem(EDITOR_LINK_STORAGE_KEY, JSON.stringify(config))
  } catch {
    // Ignore storage errors in private or sandboxed browser contexts.
  }
}
