import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { t, type Locale } from '../i18n'
import type { WhatIfTarget, WhatIfTargetKind } from '../utils/impactAnalysis'
import { ImpactKindBadge, type ImpactNodeKind } from './ImpactKindBadge'

/**
 * Single selectable candidate shown inside the What-If target picker.
 */
export interface WhatIfOption {
  kind: WhatIfTargetKind
  id: string
  code?: string
  title: string
  searchText: string
}

interface WhatIfTargetPickerProps {
  options: WhatIfOption[]
  value: WhatIfTarget
  locale: Locale
  onChange: (nextTarget: WhatIfTarget) => void
}

type FilterKind = 'all' | WhatIfTargetKind

/**
 * Map What-If target kinds to the shared visual badge kind used in the impact tree.
 */
function toBadgeKind(kind: WhatIfTargetKind): ImpactNodeKind {
  return kind === 'feature' ? 'function' : kind
}

/**
 * Two-part What-If selector: left-aligned category tabs with item counts and
 * a fixed-width searchable combobox displaying semantic kind badges.
 */
// @func FUNC-UI-0003
export function WhatIfTargetPicker({ options, value, locale, onChange }: WhatIfTargetPickerProps) {
  const [filterKind, setFilterKind] = useState<FilterKind>('all')
  const [isOpen, setIsOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)

  const containerRef = useRef<HTMLDivElement | null>(null)
  const triggerRef = useRef<HTMLButtonElement | null>(null)
  const searchInputRef = useRef<HTMLInputElement | null>(null)
  const optionRefs = useRef<Array<HTMLButtonElement | null>>([])

  // Pre-compute category counts so tab widths stay predictable and informative.
  const counts = useMemo(() => {
    let component = 0
    let feature = 0
    let requirement = 0
    let useCase = 0
    for (const opt of options) {
      if (opt.kind === 'component') component += 1
      else if (opt.kind === 'feature') feature += 1
      else if (opt.kind === 'requirement') requirement += 1
      else if (opt.kind === 'use_case') useCase += 1
    }
    return {
      all: options.length,
      component,
      feature,
      requirement,
      useCase,
    }
  }, [options])

  // Find the currently active target option for rendering the trigger summary.
  const selectedOption = useMemo(
    () => options.find((opt) => opt.kind === value.kind && opt.id === value.id) ?? null,
    [options, value.id, value.kind],
  )

  // Filter options by selected category tab and keyword query (case-insensitive).
  const filteredOptions = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase()
    return options.filter((opt) => {
      if (filterKind !== 'all' && opt.kind !== filterKind) {
        return false
      }
      if (!normalizedQuery) {
        return true
      }
      return opt.searchText.includes(normalizedQuery)
    })
  }, [filterKind, options, query])

  // Clamp active highlight index to the current filtered result length.
  const safeActiveIndex =
    filteredOptions.length === 0
      ? -1
      : Math.min(Math.max(activeIndex, 0), filteredOptions.length - 1)

  // Focus the search field automatically whenever the dropdown popover opens.
  useEffect(() => {
    if (isOpen) {
      searchInputRef.current?.focus()
    }
  }, [isOpen])

  // Close the dropdown when the user clicks anywhere outside the picker container.
  useEffect(() => {
    if (!isOpen) {
      return undefined
    }
    const handlePointerDown = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setIsOpen(false)
        setQuery('')
      }
    }
    document.addEventListener('mousedown', handlePointerDown)
    return () => document.removeEventListener('mousedown', handlePointerDown)
  }, [isOpen])

  // Clicking a category tab filters the candidate list and opens the picker immediately
  // without mutating the current simulation target until the user chooses an item.
  const handleFilterKindClick = (nextKind: FilterKind) => {
    setFilterKind(nextKind)
    setQuery('')
    setActiveIndex(0)
    setIsOpen(true)
  }

  const handleToggleOpen = () => {
    if (isOpen) {
      setIsOpen(false)
      setQuery('')
      return
    }
    const baseOptions =
      filterKind === 'all' ? options : options.filter((opt) => opt.kind === filterKind)
    const selectedIdx = baseOptions.findIndex(
      (opt) => opt.kind === value.kind && opt.id === value.id,
    )
    setQuery('')
    setActiveIndex(selectedIdx >= 0 ? selectedIdx : 0)
    setIsOpen(true)
  }

  const handleSelectOption = (opt: WhatIfOption) => {
    onChange({ kind: opt.kind, id: opt.id })
    setIsOpen(false)
    setQuery('')
  }

  const handleTriggerKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === 'ArrowDown' && !isOpen) {
      event.preventDefault()
      handleToggleOpen()
    }
  }

  // Support keyboard navigation inside the searchable option list.
  const handleSearchKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') {
      event.preventDefault()
      setIsOpen(false)
      setQuery('')
      triggerRef.current?.focus()
      return
    }
    const total = filteredOptions.length
    if (total === 0) {
      return
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const current = safeActiveIndex >= 0 ? safeActiveIndex : 0
      const nextIndex =
        event.key === 'ArrowDown' ? (current + 1) % total : (current - 1 + total) % total
      setActiveIndex(nextIndex)
      optionRefs.current[nextIndex]?.scrollIntoView?.({ block: 'nearest' })
      return
    }
    if (event.key === 'Enter' && safeActiveIndex >= 0) {
      event.preventDefault()
      const chosen = filteredOptions[safeActiveIndex]
      if (chosen) {
        handleSelectOption(chosen)
      }
    }
  }

  return (
    <section className="impact-whatif-panel" aria-label={t(locale, 'impact.whatifPanelTitle')}>
      <div className="impact-whatif-header">
        <span className="impact-whatif-title">{t(locale, 'impact.whatifPanelTitle')}</span>
      </div>

      <div
        className="impact-kind-tabs"
        role="group"
        aria-label={t(locale, 'impact.whatifPanelTitle')}
      >
        <button
          type="button"
          className={`filter-btn ${filterKind === 'all' ? 'is-active' : ''}`}
          onClick={() => handleFilterKindClick('all')}
        >
          {t(locale, 'impact.targetKindAll', { count: counts.all })}
        </button>
        <button
          type="button"
          className={`filter-btn ${filterKind === 'component' ? 'is-active' : ''}`}
          onClick={() => handleFilterKindClick('component')}
        >
          {t(locale, 'impact.targetKindComponent', { count: counts.component })}
        </button>
        <button
          type="button"
          className={`filter-btn ${filterKind === 'feature' ? 'is-active' : ''}`}
          onClick={() => handleFilterKindClick('feature')}
        >
          {t(locale, 'impact.targetKindFeature', { count: counts.feature })}
        </button>
        <button
          type="button"
          className={`filter-btn ${filterKind === 'requirement' ? 'is-active' : ''}`}
          onClick={() => handleFilterKindClick('requirement')}
        >
          {t(locale, 'impact.targetKindRequirement', { count: counts.requirement })}
        </button>
        {counts.useCase > 0 && (
          <button
            type="button"
            className={`filter-btn ${filterKind === 'use_case' ? 'is-active' : ''}`}
            onClick={() => handleFilterKindClick('use_case')}
          >
            {t(locale, 'impact.targetKindUseCase', { count: counts.useCase })}
          </button>
        )}
      </div>

      <div className="impact-picker" ref={containerRef}>
        <button
          ref={triggerRef}
          type="button"
          className={`impact-picker-trigger ${isOpen ? 'is-open' : ''}`}
          aria-haspopup="listbox"
          aria-expanded={isOpen}
          aria-label={t(locale, 'impact.selectTarget')}
          onClick={handleToggleOpen}
          onKeyDown={handleTriggerKeyDown}
        >
          {selectedOption ? (
            <span className="impact-picker-trigger-content">
              <ImpactKindBadge kind={toBadgeKind(selectedOption.kind)} locale={locale} />
              {selectedOption.code && <code className="impact-node-id">{selectedOption.code}</code>}
              <span className="impact-picker-trigger-title">{selectedOption.title}</span>
            </span>
          ) : (
            <span className="muted">{t(locale, 'impact.noTargets')}</span>
          )}
          <svg
            className={`impact-picker-chevron ${isOpen ? 'is-open' : ''}`}
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="m4 6 4 4 4-4"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>

        {isOpen && (
          <div className="impact-picker-popover">
            <div className="impact-picker-search-wrap">
              <svg
                className="impact-picker-search-icon"
                viewBox="0 0 16 16"
                fill="none"
                aria-hidden="true"
              >
                <path
                  d="M7.25 12.5a5.25 5.25 0 1 0 0-10.5 5.25 5.25 0 0 0 0 10.5Zm6.75 1.5-2.9-2.9"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <input
                ref={searchInputRef}
                type="text"
                className="impact-picker-search"
                placeholder={t(locale, 'impact.searchPlaceholder')}
                aria-label={t(locale, 'impact.searchPlaceholder')}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value)
                  setActiveIndex(0)
                }}
                onKeyDown={handleSearchKeyDown}
              />
              {query && (
                <button
                  type="button"
                  className="impact-picker-clear"
                  aria-label={t(locale, 'impact.clearSearch')}
                  onClick={() => {
                    setQuery('')
                    setActiveIndex(0)
                    searchInputRef.current?.focus()
                  }}
                >
                  ×
                </button>
              )}
            </div>

            <div
              role="listbox"
              className="impact-picker-list"
              aria-label={t(locale, 'impact.selectTarget')}
            >
              {filteredOptions.length === 0 ? (
                <div className="impact-picker-empty">{t(locale, 'impact.noMatchingTargets')}</div>
              ) : (
                filteredOptions.map((opt, index) => {
                  const isSelected = opt.kind === value.kind && opt.id === value.id
                  const isHighlighted = index === safeActiveIndex
                  return (
                    <button
                      key={`${opt.kind}:${opt.id}`}
                      ref={(el) => {
                        optionRefs.current[index] = el
                      }}
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      className={`impact-picker-option ${isSelected ? 'is-selected' : ''} ${
                        isHighlighted ? 'is-active' : ''
                      }`}
                      onMouseEnter={() => setActiveIndex(index)}
                      onClick={() => handleSelectOption(opt)}
                    >
                      <ImpactKindBadge kind={toBadgeKind(opt.kind)} locale={locale} />
                      {opt.code && <code className="impact-node-id">{opt.code}</code>}
                      <span className="impact-picker-option-title">{opt.title}</span>
                      {isSelected && (
                        <span className="impact-picker-check" aria-hidden="true">
                          ✓
                        </span>
                      )}
                    </button>
                  )
                })
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
