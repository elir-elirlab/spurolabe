import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from 'react'
import '@xyflow/react/dist/style.css'
import { createEditorLinkContextValue, EditorLinkContext } from './components/editorLinkContext'
import { FilesView } from './components/FilesView'
import { Header } from './components/Header'
import { ImpactView } from './components/ImpactView'
import { InspectorDrawer } from './components/InspectorDrawer'
import { RequirementsView } from './components/RequirementsView'
import { SummaryView } from './components/SummaryView'
import { SystemOverviewView, type OverviewSubView } from './components/SystemOverviewView'
import { VerificationView, type AttributionFilter } from './components/VerificationView'
import {
  fetchLiveHealth,
  fetchLiveIR,
  getEmbeddedIR,
  refreshLiveIR,
  type DashboardMode,
} from './data/irLoader'
import { detectInitialLocale, persistLocale, t, type Locale } from './i18n'
import type { CommonIR } from './types/ir'
import type { DashboardTab, Selection } from './types/selection'
import { applyIRLocalization } from './utils/localization'
import {
  detectInitialEditorLinkConfig,
  persistEditorLinkConfig,
  type EditorLinkConfig,
} from './utils/editorLink'
import {
  clampInspectorWidth,
  DEFAULT_INSPECTOR_WIDTH,
  getMaxInspectorWidth,
  loadInspectorWidth,
  MIN_INSPECTOR_WIDTH,
  saveInspectorWidth,
} from './utils/inspectorLayout'
import { applyTheme, detectInitialTheme, persistTheme, type Theme } from './utils/theme'

// @func FUNC-UI-0001
function App() {
  // Read window.__SPUROLABE_IR__ once on mount; when present, run offline without API calls.
  const embeddedIR = useState<CommonIR | undefined>(() => getEmbeddedIR())[0]
  const mode: DashboardMode = embeddedIR ? 'snapshot' : 'live'

  const [rawIr, setRawIr] = useState<CommonIR | null>(embeddedIR ?? null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState<boolean>(!embeddedIR)
  const [locale, setLocale] = useState<Locale>(() => detectInitialLocale())
  const localized = useMemo(
    () => (rawIr ? applyIRLocalization(rawIr, locale) : null),
    [rawIr, locale],
  )
  const ir = localized?.ir ?? null
  const [theme, setTheme] = useState<Theme>(() => detectInitialTheme())
  const [editorLinkConfig, setEditorLinkConfig] = useState<EditorLinkConfig>(() =>
    detectInitialEditorLinkConfig(),
  )
  const [detectedWslDistro, setDetectedWslDistro] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<DashboardTab>('summary')
  const [selection, setSelection] = useState<Selection | null>(null)
  const [inspectorOpen, setInspectorOpen] = useState<boolean>(false)
  const [inspectorWidth, setInspectorWidth] = useState<number>(() => loadInspectorWidth())
  const [isResizingInspector, setIsResizingInspector] = useState<boolean>(false)
  const [healthFocusTick, setHealthFocusTick] = useState<number>(0)
  const [attributionFocusRequest, setAttributionFocusRequest] = useState<{
    tick: number
    filter?: AttributionFilter
  } | null>(null)
  const [overviewSubViewRequest, setOverviewSubViewRequest] = useState<{
    view: OverviewSubView
    tick: number
  } | null>(null)
  const [reqInferredOnly, setReqInferredOnly] = useState<boolean>(false)
  const dragCleanupRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    applyTheme(theme)
  }, [theme])

  useEffect(() => {
    return () => {
      dragCleanupRef.current?.()
    }
  }, [])

  useEffect(() => {
    const handleWindowResize = () => {
      setInspectorWidth((prev) => clampInspectorWidth(prev, window.innerWidth))
    }
    window.addEventListener('resize', handleWindowResize)
    return () => window.removeEventListener('resize', handleWindowResize)
  }, [])

  useEffect(() => {
    if (!inspectorOpen) {
      return
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.defaultPrevented) {
        return
      }
      const target = event.target as HTMLElement | null
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return
      }
      // Keep the Inspector open when Escape is dismissing an active dialog/popover (e.g. EditorLinkMenu).
      if (document.querySelector('[role="dialog"]')) {
        return
      }
      setInspectorOpen(false)
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [inspectorOpen])

  const handleSelect = useCallback((next: Selection) => {
    setSelection(next)
    setInspectorOpen(true)
  }, [])

  const handleCloseInspector = useCallback(() => {
    setInspectorOpen(false)
  }, [])

  const handleToggleInspector = useCallback(() => {
    setInspectorOpen((prev) => !prev)
  }, [])

  const handleResizerPointerDown = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      if (event.button !== 0) {
        return
      }
      event.preventDefault()
      dragCleanupRef.current?.()

      const startX = event.clientX
      const startWidth = inspectorWidth
      let latestWidth = startWidth
      const prevCursor = document.body.style.cursor
      const prevUserSelect = document.body.style.userSelect

      setIsResizingInspector(true)
      document.body.style.cursor = 'col-resize'
      document.body.style.userSelect = 'none'

      const handlePointerMove = (moveEvent: PointerEvent) => {
        latestWidth = clampInspectorWidth(
          startWidth + (startX - moveEvent.clientX),
          window.innerWidth,
        )
        setInspectorWidth(latestWidth)
      }

      const finishDrag = () => {
        window.removeEventListener('pointermove', handlePointerMove)
        window.removeEventListener('pointerup', finishDrag)
        window.removeEventListener('pointercancel', finishDrag)
        document.body.style.cursor = prevCursor
        document.body.style.userSelect = prevUserSelect
        setIsResizingInspector(false)
        saveInspectorWidth(latestWidth)
        dragCleanupRef.current = null
      }

      dragCleanupRef.current = finishDrag
      window.addEventListener('pointermove', handlePointerMove)
      window.addEventListener('pointerup', finishDrag)
      window.addEventListener('pointercancel', finishDrag)
    },
    [inspectorWidth],
  )

  const handleResizerDoubleClick = useCallback(() => {
    const resetWidth = clampInspectorWidth(DEFAULT_INSPECTOR_WIDTH, window.innerWidth)
    setInspectorWidth(resetWidth)
    saveInspectorWidth(resetWidth)
  }, [])

  const handleResizerKeyDown = useCallback((event: ReactKeyboardEvent<HTMLDivElement>) => {
    const step = event.shiftKey ? 64 : 24
    if (event.key === 'ArrowLeft') {
      event.preventDefault()
      setInspectorWidth((prev) => {
        const next = clampInspectorWidth(prev + step, window.innerWidth)
        saveInspectorWidth(next)
        return next
      })
    } else if (event.key === 'ArrowRight') {
      event.preventDefault()
      setInspectorWidth((prev) => {
        const next = clampInspectorWidth(prev - step, window.innerWidth)
        saveInspectorWidth(next)
        return next
      })
    } else if (event.key === 'Home') {
      event.preventDefault()
      const resetWidth = clampInspectorWidth(DEFAULT_INSPECTOR_WIDTH, window.innerWidth)
      setInspectorWidth(resetWidth)
      saveInspectorWidth(resetWidth)
    }
  }, [])

  const editorLinkValue = useMemo(
    () => createEditorLinkContextValue(editorLinkConfig, detectedWslDistro),
    [editorLinkConfig, detectedWslDistro],
  )

  useEffect(() => {
    if (embeddedIR) {
      return
    }
    let cancelled = false
    void fetchLiveHealth().then((health) => {
      if (!cancelled && health?.wsl_distro) {
        setDetectedWslDistro(health.wsl_distro)
      }
    })
    fetchLiveIR()
      .then((data) => {
        if (!cancelled) {
          setRawIr(data)
          setError(null)
          setLoading(false)
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load /api/ir')
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [embeddedIR])

  const handleToggleLocale = () => {
    setLocale((prev) => {
      const next: Locale = prev === 'en' ? 'ja' : 'en'
      persistLocale(next)
      return next
    })
  }

  const handleToggleTheme = () => {
    setTheme((prev) => {
      const next: Theme = prev === 'light' ? 'dark' : 'light'
      persistTheme(next)
      return next
    })
  }

  const handleChangeEditorLinkConfig = (next: EditorLinkConfig) => {
    setEditorLinkConfig(next)
    persistEditorLinkConfig(next)
  }

  const handleRefresh = () => {
    if (mode !== 'live') {
      return
    }
    setLoading(true)
    refreshLiveIR()
      .then((data) => {
        setRawIr(data)
        setError(null)
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : 'Failed to refresh /api/refresh')
      })
      .finally(() => {
        setLoading(false)
      })
  }

  const handleJumpToHealth = () => {
    setActiveTab('verification')
    setHealthFocusTick((prev) => prev + 1)
  }

  const handleJumpToAttribution = (filter?: AttributionFilter) => {
    setActiveTab('verification')
    setAttributionFocusRequest((prev) => ({ tick: (prev?.tick ?? 0) + 1, filter }))
  }

  const handleJumpToUseCases = () => {
    setOverviewSubViewRequest((prev) => ({ view: 'useCases', tick: (prev?.tick ?? 0) + 1 }))
    setActiveTab('overview')
  }

  const handleJumpToInferred = (targetSelection?: Selection) => {
    if (targetSelection) {
      handleSelect(targetSelection)
      if (targetSelection.kind === 'requirement') {
        setReqInferredOnly(true)
        setActiveTab('requirements')
      } else if (targetSelection.kind === 'useCase') {
        setOverviewSubViewRequest((prev) => ({ view: 'useCases', tick: (prev?.tick ?? 0) + 1 }))
        setActiveTab('overview')
      } else {
        setActiveTab('overview')
      }
      return
    }
    if (ir?.requirements.some((req) => req.review_status === 'inferred')) {
      setReqInferredOnly(true)
      setActiveTab('requirements')
      return
    }
    const firstComp = ir?.architecture.nodes.find((node) => node.review_status === 'inferred')
    if (firstComp) {
      handleSelect({ kind: 'component', partId: firstComp.id })
      setActiveTab('overview')
      return
    }
    const firstFeat = ir?.functions.find((fn) => fn.review_status === 'inferred')
    if (firstFeat) {
      handleSelect({ kind: 'feature', funcId: firstFeat.func_id })
      setActiveTab('overview')
      return
    }
    const firstUc = ir?.use_cases.find((uc) => uc.review_status === 'inferred')
    if (firstUc) {
      handleSelect({ kind: 'useCase', ucId: firstUc.uc_id })
      setOverviewSubViewRequest((prev) => ({ view: 'useCases', tick: (prev?.tick ?? 0) + 1 }))
      setActiveTab('overview')
    }
  }

  return (
    <EditorLinkContext.Provider value={editorLinkValue}>
      <div className="app-shell">
        <Header
          ir={ir}
          mode={mode}
          loading={loading}
          locale={locale}
          theme={theme}
          editorLinkConfig={editorLinkConfig}
          detectedWslDistro={detectedWslDistro}
          onChangeEditorLinkConfig={handleChangeEditorLinkConfig}
          onToggleLocale={handleToggleLocale}
          onToggleTheme={handleToggleTheme}
          onRefresh={handleRefresh}
          onJumpToHealth={handleJumpToHealth}
        />

        <nav className="tab-bar" role="tablist" aria-label="Dashboard views">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'summary'}
            className={`tab-btn ${activeTab === 'summary' ? 'is-active' : ''}`}
            onClick={() => setActiveTab('summary')}
          >
            {t(locale, 'tabs.summary')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'files'}
            className={`tab-btn ${activeTab === 'files' ? 'is-active' : ''}`}
            onClick={() => setActiveTab('files')}
          >
            {t(locale, 'tabs.files')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'overview'}
            className={`tab-btn ${activeTab === 'overview' ? 'is-active' : ''}`}
            onClick={() => setActiveTab('overview')}
          >
            {t(locale, 'tabs.overview')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'requirements'}
            className={`tab-btn ${activeTab === 'requirements' ? 'is-active' : ''}`}
            onClick={() => setActiveTab('requirements')}
          >
            {t(locale, 'tabs.requirements')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'verification'}
            className={`tab-btn ${activeTab === 'verification' ? 'is-active' : ''}`}
            onClick={() => setActiveTab('verification')}
          >
            {t(locale, 'tabs.verification')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'impact'}
            className={`tab-btn ${activeTab === 'impact' ? 'is-active' : ''}`}
            onClick={() => setActiveTab('impact')}
          >
            {t(locale, 'tabs.impact')}
          </button>
        </nav>

        {error && <div className="notice error">{error}</div>}
        {!error && loading && !ir && <div className="notice">{t(locale, 'loading.message')}</div>}

        {ir && (
          <main
            className={`workspace-grid ${inspectorOpen ? 'is-inspector-open' : 'is-inspector-closed'} ${isResizingInspector ? 'is-resizing' : ''}`}
            style={
              inspectorOpen
                ? ({ '--inspector-width': `${inspectorWidth}px` } as CSSProperties)
                : undefined
            }
          >
            <section className="main-pane">
              {activeTab === 'summary' && (
                <SummaryView
                  ir={ir}
                  locale={locale}
                  selection={selection}
                  onSelect={handleSelect}
                  onNavigateTab={setActiveTab}
                  onJumpToHealth={handleJumpToHealth}
                  onJumpToAttribution={handleJumpToAttribution}
                  onJumpToUseCases={handleJumpToUseCases}
                  onJumpToInferred={handleJumpToInferred}
                />
              )}
              {activeTab === 'overview' && (
                <SystemOverviewView
                  ir={ir}
                  locale={locale}
                  theme={theme}
                  selection={selection}
                  requestedSubView={overviewSubViewRequest}
                  onSelect={handleSelect}
                />
              )}
              {activeTab === 'requirements' && (
                <RequirementsView
                  requirements={ir.requirements}
                  baseRequirements={rawIr?.requirements}
                  localization={rawIr?.localization}
                  locale={locale}
                  selection={selection}
                  inferredOnly={reqInferredOnly}
                  onToggleInferredOnly={setReqInferredOnly}
                  onSelect={handleSelect}
                />
              )}
              {activeTab === 'verification' && (
                <VerificationView
                  ir={ir}
                  mode={mode}
                  locale={locale}
                  selection={selection}
                  healthFocusTick={healthFocusTick}
                  attributionFocusRequest={attributionFocusRequest}
                  onSelect={handleSelect}
                />
              )}
              {activeTab === 'files' && (
                <FilesView ir={ir} locale={locale} selection={selection} onSelect={handleSelect} />
              )}
              {activeTab === 'impact' && (
                <ImpactView
                  ir={ir}
                  baseIr={rawIr ?? undefined}
                  locale={locale}
                  theme={theme}
                  selection={selection}
                  onSelect={handleSelect}
                />
              )}
            </section>

            {!inspectorOpen && (
              <div className="inspector-rail">
                <button
                  type="button"
                  className="inspector-rail-btn"
                  aria-expanded={false}
                  aria-controls="inspector-drawer"
                  aria-label={t(locale, 'drawer.open')}
                  title={t(locale, 'drawer.open')}
                  onClick={handleToggleInspector}
                >
                  <span className="inspector-rail-icon-wrap">
                    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true" fill="none">
                      <rect
                        x="1.5"
                        y="2.5"
                        width="13"
                        height="11"
                        rx="2"
                        stroke="currentColor"
                        strokeWidth="1.4"
                      />
                      <path d="M10.25 2.5V13.5" stroke="currentColor" strokeWidth="1.4" />
                    </svg>
                    {selection && <span className="inspector-toggle-dot" aria-hidden="true" />}
                  </span>
                  <span className="inspector-rail-label" aria-hidden="true">
                    {t(locale, 'drawer.emptyTitle')}
                  </span>
                </button>
              </div>
            )}

            {inspectorOpen && (
              <>
                <div
                  role="separator"
                  aria-orientation="vertical"
                  aria-label={t(locale, 'drawer.resizeHandle')}
                  aria-valuemin={MIN_INSPECTOR_WIDTH}
                  aria-valuemax={getMaxInspectorWidth()}
                  aria-valuenow={inspectorWidth}
                  tabIndex={0}
                  className={`inspector-resizer ${isResizingInspector ? 'is-dragging' : ''}`}
                  onPointerDown={handleResizerPointerDown}
                  onDoubleClick={handleResizerDoubleClick}
                  onKeyDown={handleResizerKeyDown}
                />
                <InspectorDrawer
                  id="inspector-drawer"
                  ir={ir}
                  baseIr={rawIr ?? undefined}
                  mode={mode}
                  locale={locale}
                  selection={selection}
                  onSelect={handleSelect}
                  onClose={handleCloseInspector}
                />
              </>
            )}
          </main>
        )}
      </div>
    </EditorLinkContext.Provider>
  )
}

export default App
