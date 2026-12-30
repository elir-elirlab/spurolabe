import { useEffect, useId, useRef, useState } from 'react'
import { t, type Locale } from '../i18n'
import {
  buildEditorUri,
  EDITOR_PRESETS,
  getEditorPreset,
  isExplicitUriPrefix,
  isWslRemoteActiveForRoot,
  type EditorId,
  type EditorLinkConfig,
  type EditorRemoteMode,
} from '../utils/editorLink'

interface EditorLinkMenuProps {
  workspaceRoot: string | null
  config: EditorLinkConfig
  detectedWslDistro: string | null
  locale: Locale
  onChange: (next: EditorLinkConfig) => void
}

function EditorIcon() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
      className="editor-link-icon"
    >
      <path
        d="M5.5 4.5 2 8l3.5 3.5M10.5 4.5 14 8l-3.5 3.5M9 2.75l-2 10.5"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

/**
 * Header popover configuring target editor scheme and local vs. WSL2 remote link mode.
 */
// @func FUNC-UI-0001
export function EditorLinkMenu({
  workspaceRoot,
  config,
  detectedWslDistro,
  locale,
  onChange,
}: EditorLinkMenuProps) {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement | null>(null)
  const selectId = useId()
  const distroInputId = useId()
  const titleId = useId()

  const preset = getEditorPreset(config.editor)
  const explicitOverride = Boolean(workspaceRoot && isExplicitUriPrefix(workspaceRoot))
  const wslActive =
    !explicitOverride && isWslRemoteActiveForRoot(workspaceRoot, config, detectedWslDistro)
  const triggerLabel = wslActive ? `${preset.label} (WSL)` : preset.label
  const previewUri = buildEditorUri(
    workspaceRoot || '/path/to/repo',
    'src/example.py',
    1,
    config,
    detectedWslDistro,
  )

  useEffect(() => {
    if (!open) {
      return
    }
    const handleOutsideClick = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutsideClick)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [open])

  const autoLabel = detectedWslDistro
    ? t(locale, 'header.editorModeAutoWsl', { distro: detectedWslDistro })
    : t(locale, 'header.editorModeAutoLocal')

  const modeOptions: Array<{ value: EditorRemoteMode; label: string }> = [
    { value: 'auto', label: autoLabel },
    { value: 'local', label: t(locale, 'header.editorModeLocal') },
    { value: 'wsl', label: t(locale, 'header.editorModeWsl') },
  ]

  return (
    <div className="editor-link-menu" ref={containerRef}>
      <button
        type="button"
        className={`editor-link-trigger ${open ? 'is-open' : ''}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={t(locale, 'header.editorTriggerAria', { editor: triggerLabel })}
        onClick={() => setOpen((prev) => !prev)}
      >
        <EditorIcon />
        <span>{triggerLabel}</span>
      </button>

      {open && (
        <div className="editor-link-popover" role="dialog" aria-labelledby={titleId}>
          <div className="editor-link-popover-title" id={titleId}>
            {t(locale, 'header.editorSettingsTitle')}
          </div>

          <div className="editor-link-field">
            <label htmlFor={selectId} className="editor-link-label">
              {t(locale, 'header.editorSelectLabel')}
            </label>
            <select
              id={selectId}
              className="editor-link-select"
              value={config.editor}
              onChange={(event) =>
                onChange({
                  ...config,
                  editor: event.target.value as EditorId,
                })
              }
            >
              {EDITOR_PRESETS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>

          <div className="editor-link-field">
            <span className="editor-link-label">{t(locale, 'header.editorModeLabel')}</span>
            <div
              className="editor-link-mode-group"
              role="group"
              aria-label={t(locale, 'header.editorModeLabel')}
            >
              {modeOptions.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={config.remoteMode === option.value}
                  className={`editor-link-mode-btn ${config.remoteMode === option.value ? 'is-active' : ''}`}
                  onClick={() =>
                    onChange({
                      ...config,
                      remoteMode: option.value,
                    })
                  }
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>

          {config.remoteMode === 'wsl' && preset.supportsVscodeRemote && (
            <div className="editor-link-field">
              <label htmlFor={distroInputId} className="editor-link-label">
                {t(locale, 'header.editorWslDistroLabel')}
              </label>
              <div className="editor-link-distro-row">
                <input
                  id={distroInputId}
                  type="text"
                  className="editor-link-input"
                  value={config.wslDistro}
                  placeholder={detectedWslDistro || t(locale, 'header.editorWslDistroPlaceholder')}
                  onChange={(event) =>
                    onChange({
                      ...config,
                      wslDistro: event.target.value,
                    })
                  }
                />
                {config.wslDistro && (
                  <button
                    type="button"
                    className="ghost-btn editor-link-clear-btn"
                    onClick={() => onChange({ ...config, wslDistro: '' })}
                  >
                    {t(locale, 'header.editorWslDistroClear')}
                  </button>
                )}
              </div>
            </div>
          )}

          {!preset.supportsVscodeRemote && (config.remoteMode === 'wsl' || detectedWslDistro) && (
            <p className="editor-link-note">
              {t(locale, 'header.editorNoWslRemoteNote', { editor: preset.label })}
            </p>
          )}

          {explicitOverride && (
            <p className="editor-link-note">{t(locale, 'header.editorUriOverrideNote')}</p>
          )}

          <div className="editor-link-preview">
            <span className="editor-link-label">{t(locale, 'header.editorPreviewLabel')}</span>
            <code className="editor-link-preview-code">{previewUri}</code>
          </div>
        </div>
      )}
    </div>
  )
}
