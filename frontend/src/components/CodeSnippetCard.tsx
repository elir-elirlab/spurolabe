import { useState } from 'react'
import {
  fetchSourceBlockPreview,
  type DashboardMode,
  type SourceBlockPreviewPayload,
} from '../data/irLoader'
import { t, type Locale } from '../i18n'
import { useEditorLink } from './editorLinkContext'
import { HighlightedCode } from './HighlightedCode'

interface CodeSnippetCardProps {
  workspaceRoot: string
  file: string
  line: number
  symbol: string | null
  snippet: string
  snippetTruncated: boolean
  mode: DashboardMode
  locale: Locale
}

function CodeSnippetCardInner({
  workspaceRoot,
  file,
  line,
  symbol,
  snippet,
  snippetTruncated,
  mode,
  locale,
}: CodeSnippetCardProps) {
  const { buildUri, editorLabel } = useEditorLink()
  const editorHref = buildUri(workspaceRoot, file, line)
  const [isCollapsed, setIsCollapsed] = useState(false)
  const [showFull, setShowFull] = useState(false)
  const [loadingFull, setLoadingFull] = useState(false)
  const [fullError, setFullError] = useState<string | null>(null)
  const [fullData, setFullData] = useState<SourceBlockPreviewPayload | null>(null)

  const previewLineCount = snippet ? snippet.split('\n').length : 0
  const displayedCode = showFull && fullData ? fullData.content : snippet
  const canToggleFull = snippetTruncated && mode === 'live'
  const showFooter = snippetTruncated || Boolean(showFull && fullData)
  const collapseLabel = t(locale, isCollapsed ? 'snippet.expand' : 'snippet.collapse')
  const locationLabel = `${file}:${line}`

  const handleToggleFull = async () => {
    if (showFull) {
      setShowFull(false)
      return
    }
    setIsCollapsed(false)
    if (fullData) {
      setShowFull(true)
      return
    }
    setLoadingFull(true)
    setFullError(null)
    try {
      const payload = await fetchSourceBlockPreview(file, line)
      setFullData(payload)
      setShowFull(true)
    } catch (err) {
      setFullError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoadingFull(false)
    }
  }

  return (
    <div className="snippet-card">
      <div className={`snippet-header ${isCollapsed ? 'is-collapsed' : ''}`}>
        <div className="snippet-header-top">
          <button
            type="button"
            className="snippet-collapse-btn"
            aria-expanded={!isCollapsed}
            aria-label={collapseLabel}
            title={collapseLabel}
            onClick={() => setIsCollapsed((prev) => !prev)}
          >
            <svg className="snippet-chevron" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path
                d="M2.5 4.25L6 7.75L9.5 4.25"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
          {symbol ? (
            <span className="snippet-symbol" title={symbol}>
              {symbol}
            </span>
          ) : (
            <code className="snippet-path-primary" title={locationLabel}>
              {locationLabel}
            </code>
          )}
          <a className="vscode-link snippet-editor-link" href={editorHref}>
            {t(locale, 'snippet.openEditor', { editor: editorLabel })}
          </a>
        </div>
        {symbol && (
          <div className="snippet-header-path">
            <code className="snippet-path" title={locationLabel}>
              {locationLabel}
            </code>
          </div>
        )}
      </div>

      {!isCollapsed && (
        <>
          <pre className="snippet-pre">
            <HighlightedCode code={displayedCode} filePath={file} />
          </pre>
          {fullError && (
            <p className="snippet-error" role="alert">
              {fullError}
            </p>
          )}
          {showFooter && (
            <div className="snippet-footer">
              <div className="snippet-footer-meta">
                {showFull && fullData ? (
                  <span className="snippet-badge is-full">
                    {t(locale, 'snippet.fullLines', { count: fullData.total_lines })}
                  </span>
                ) : (
                  <span className="snippet-badge">
                    {t(locale, 'snippet.truncated', { count: previewLineCount })}
                  </span>
                )}
                {showFull && fullData?.truncated && (
                  <span className="snippet-byte-note-inline">
                    {t(locale, 'snippet.byteLimitNote')}
                  </span>
                )}
              </div>
              {canToggleFull && (
                <button
                  type="button"
                  className={`snippet-action-btn ${showFull ? 'is-active' : ''}`}
                  disabled={loadingFull}
                  onClick={() => {
                    void handleToggleFull()
                  }}
                >
                  {loadingFull
                    ? t(locale, 'snippet.loadingFull')
                    : showFull
                      ? t(locale, 'snippet.showPreview')
                      : t(locale, 'snippet.showFull')}
                </button>
              )}
            </div>
          )}
        </>
      )}
    </div>
  )
}

/**
 * Reusable code snippet block with fixed 1-row header, footer toggle, and 1-click editor link.
 */
// @func FUNC-UI-0001
export function CodeSnippetCard(props: CodeSnippetCardProps) {
  return <CodeSnippetCardInner key={`${props.file}:${props.line}:${props.snippet}`} {...props} />
}
