import { useState } from 'react'
import {
  buildAttachmentAssetUrl,
  fetchAttachmentPreview,
  type AttachmentPreviewPayload,
  type DashboardMode,
} from '../data/irLoader'
import { t, type Locale, type MessageKey } from '../i18n'
import type { IRRequirementAttachment } from '../types/ir'
import { useEditorLink } from './editorLinkContext'
import { HighlightedCode } from './HighlightedCode'
import { MarkdownPreview } from './MarkdownPreview'

interface RequirementAttachmentsSectionProps {
  attachments: IRRequirementAttachment[]
  workspaceRoot: string
  mode: DashboardMode
  locale: Locale
}

interface PreviewState {
  loading: boolean
  error: string | null
  data: AttachmentPreviewPayload | null
  imageFailed?: boolean
  rawMode?: boolean
}

function formatBytes(sizeBytes: number | null): string | null {
  if (sizeBytes === null || !Number.isFinite(sizeBytes)) {
    return null
  }
  if (sizeBytes < 1024) {
    return `${sizeBytes} B`
  }
  if (sizeBytes < 1024 * 1024) {
    return `${(sizeBytes / 1024).toFixed(1)} KB`
  }
  return `${(sizeBytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatJsonPreview(content: string, truncated: boolean): string {
  if (truncated) {
    return content
  }
  try {
    return JSON.stringify(JSON.parse(content), null, 2)
  } catch {
    return content
  }
}

const KIND_LABEL_KEYS: Record<IRRequirementAttachment['kind'], MessageKey> = {
  markdown: 'attachments.kindMarkdown',
  json: 'attachments.kindJson',
  text: 'attachments.kindText',
  image: 'attachments.kindImage',
  other: 'attachments.kindOther',
}

/**
 * Displays requirement attachments inside InspectorDrawer with metadata, VS Code deep links,
 * snapshot offline guidance, and live inline preview (including rendered Markdown).
 */
// @func FUNC-UI-0001
export function RequirementAttachmentsSection({
  attachments,
  workspaceRoot,
  mode,
  locale,
}: RequirementAttachmentsSectionProps) {
  const { buildUri, editorLabel } = useEditorLink()
  const [expandedPaths, setExpandedPaths] = useState<Set<string>>(() => new Set())
  const [previews, setPreviews] = useState<Record<string, PreviewState>>({})

  if (attachments.length === 0) {
    return null
  }

  const togglePreview = async (att: IRRequirementAttachment) => {
    const isOpen = expandedPaths.has(att.path)
    if (isOpen) {
      setExpandedPaths((prev) => {
        const next = new Set(prev)
        next.delete(att.path)
        return next
      })
      return
    }

    setExpandedPaths((prev) => {
      const next = new Set(prev)
      next.add(att.path)
      return next
    })

    if (att.kind === 'image' || att.kind === 'other' || !att.exists) {
      return
    }

    if (previews[att.path]?.data || previews[att.path]?.loading) {
      return
    }

    setPreviews((prev) => ({
      ...prev,
      [att.path]: { loading: true, error: null, data: null, rawMode: false },
    }))

    try {
      const payload = await fetchAttachmentPreview(att.path)
      setPreviews((prev) => ({
        ...prev,
        [att.path]: { loading: false, error: null, data: payload, rawMode: false },
      }))
    } catch (err) {
      setPreviews((prev) => ({
        ...prev,
        [att.path]: {
          loading: false,
          error: err instanceof Error ? err.message : String(err),
          data: null,
          rawMode: false,
        },
      }))
    }
  }

  const setMarkdownMode = (path: string, rawMode: boolean) => {
    setPreviews((prev) => {
      const current = prev[path]
      if (!current) {
        return prev
      }
      return { ...prev, [path]: { ...current, rawMode } }
    })
  }

  const markImageFailed = (path: string) => {
    setPreviews((prev) => ({
      ...prev,
      [path]: {
        loading: false,
        error: null,
        data: null,
        imageFailed: true,
      },
    }))
  }

  return (
    <section className="drawer-section">
      <h3>
        {t(locale, 'drawer.attachments')} ({attachments.length})
      </h3>

      {mode === 'snapshot' && (
        <p className="attachment-snapshot-note">
          {t(locale, 'attachments.snapshotNote', { editor: editorLabel })}
        </p>
      )}

      <ul className="attachment-list">
        {attachments.map((att) => {
          const isOpen = expandedPaths.has(att.path)
          const previewState = previews[att.path]
          const formattedSize = formatBytes(att.size_bytes)
          const canInlinePreview = mode === 'live' && att.exists && att.kind !== 'other'

          return (
            <li key={att.path} className={`attachment-card ${!att.exists ? 'is-missing' : ''}`}>
              <div className="attachment-card-head">
                <div className="attachment-card-info">
                  <div className="attachment-card-title-row">
                    <strong className="attachment-label">{att.label}</strong>
                    <span className={`attachment-kind-badge is-${att.kind}`}>
                      {t(locale, KIND_LABEL_KEYS[att.kind])}
                    </span>
                    {!att.exists && (
                      <span className="attachment-missing-badge">
                        {t(locale, 'attachments.missingBadge')}
                      </span>
                    )}
                  </div>
                  <div className="attachment-meta">
                    <code className="attachment-path">{att.path}</code>
                    {formattedSize && <span className="attachment-size">{formattedSize}</span>}
                  </div>
                </div>

                <div className="attachment-actions">
                  {canInlinePreview && (
                    <button
                      type="button"
                      className={`attachment-action-btn ${isOpen ? 'is-active' : ''}`}
                      onClick={() => {
                        void togglePreview(att)
                      }}
                    >
                      {t(locale, isOpen ? 'attachments.hidePreview' : 'attachments.preview')}
                    </button>
                  )}
                  <a className="vscode-link" href={buildUri(workspaceRoot, att.path, 1)}>
                    {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                  </a>
                </div>
              </div>

              {mode === 'live' && att.exists && att.kind === 'other' && (
                <p className="attachment-unsupported-note">
                  {t(locale, 'attachments.unsupportedPreview', { editor: editorLabel })}
                </p>
              )}

              {canInlinePreview && isOpen && (
                <div className="attachment-preview-body">
                  {att.kind === 'image' ? (
                    previewState?.imageFailed ? (
                      <p className="attachment-error">{t(locale, 'attachments.imageLoadError')}</p>
                    ) : (
                      <img
                        src={buildAttachmentAssetUrl(att.path)}
                        alt={att.label}
                        className="attachment-preview-img"
                        onError={() => markImageFailed(att.path)}
                      />
                    )
                  ) : previewState?.loading ? (
                    <p className="muted">{t(locale, 'attachments.loading')}</p>
                  ) : previewState?.error ? (
                    <p className="attachment-error">{previewState.error}</p>
                  ) : previewState?.data ? (
                    <>
                      {att.kind === 'markdown' && (
                        <div className="attachment-mode-toggle" role="group">
                          <button
                            type="button"
                            className={`filter-btn ${!previewState.rawMode ? 'is-active' : ''}`}
                            onClick={() => setMarkdownMode(att.path, false)}
                          >
                            {t(locale, 'attachments.modeRendered')}
                          </button>
                          <button
                            type="button"
                            className={`filter-btn ${previewState.rawMode ? 'is-active' : ''}`}
                            onClick={() => setMarkdownMode(att.path, true)}
                          >
                            {t(locale, 'attachments.modeRaw')}
                          </button>
                        </div>
                      )}

                      {att.kind === 'markdown' && !previewState.rawMode ? (
                        <div className="attachment-md-surface">
                          <MarkdownPreview content={previewState.data.content ?? ''} />
                        </div>
                      ) : (
                        <pre className="attachment-code-pre">
                          <HighlightedCode
                            code={
                              att.kind === 'json'
                                ? formatJsonPreview(
                                    previewState.data.content ?? '',
                                    previewState.data.truncated,
                                  )
                                : (previewState.data.content ?? '')
                            }
                            language={att.kind === 'json' ? 'json' : null}
                            filePath={att.path}
                          />
                        </pre>
                      )}

                      {previewState.data.truncated && (
                        <p className="attachment-truncated-note">
                          {t(locale, 'attachments.truncatedNote', { editor: editorLabel })}
                        </p>
                      )}
                    </>
                  ) : null}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
