import { createContext, useContext } from 'react'
import {
  buildEditorUri,
  DEFAULT_EDITOR_LINK_CONFIG,
  getEditorPreset,
  type EditorLinkConfig,
} from '../utils/editorLink'

export interface EditorLinkContextValue {
  config: EditorLinkConfig
  detectedWslDistro: string | null
  editorLabel: string
  buildUri: (workspaceRoot: string, file: string, line: number) => string
}

/**
 * Build a memoization-friendly context value wrapping editor preferences and WSL2 detection.
 */
export function createEditorLinkContextValue(
  config: EditorLinkConfig,
  detectedWslDistro: string | null,
): EditorLinkContextValue {
  const preset = getEditorPreset(config.editor)
  return {
    config,
    detectedWslDistro,
    editorLabel: preset.label,
    buildUri: (workspaceRoot: string, file: string, line: number) =>
      buildEditorUri(workspaceRoot, file, line, config, detectedWslDistro),
  }
}

export const EditorLinkContext = createContext<EditorLinkContextValue>(
  createEditorLinkContextValue(DEFAULT_EDITOR_LINK_CONFIG, null),
)

/**
 * Read active editor deep-link settings and URI builder (falls back to VS Code outside Provider).
 */
export function useEditorLink(): EditorLinkContextValue {
  return useContext(EditorLinkContext)
}
