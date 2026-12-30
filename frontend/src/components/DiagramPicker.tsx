import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { t, type Locale } from '../i18n'

/**
 * Single selectable diagram entry displayed inside the shared searchable DiagramPicker.
 */
export interface DiagramPickerOption {
  id: string
  label: string
  meta?: string
  description?: string | null
  inferred?: boolean
  searchText?: string
}

interface DiagramPickerProps {
  options: DiagramPickerOption[]
  value: string
  ariaLabel: string
  searchPlaceholder: string
  emptySearchMessage: string
  locale: Locale
  showMetaInTrigger?: boolean
  onChange: (nextId: string) => void
}

/**
 * Compact toolbar selector pairing a searchable dropdown popover with Previous/Next
 * stepper buttons so diagrams stay easy to browse even when dozens are defined.
 */
// @func FUNC-UI-0003
// @func FUNC-UI-0004
export function DiagramPicker({
  options,
  value,
  ariaLabel,
  searchPlaceholder,
  emptySearchMessage,
  locale,
  showMetaInTrigger = false,
  onChange,
}: DiagramPickerProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)

  const containerRef = useRef<HTMLDivElement | null>(null)
  const triggerRef = useRef<HTMLButtonElement | null>(null)
  const searchInputRef = useRef<HTMLInputElement | null>(null)
  const optionRefs = useRef<Array<HTMLButtonElement | null>>([])

  const selectedIndex = useMemo(() => {
    const idx = options.findIndex((opt) => opt.id === value)
    return idx >= 0 ? idx : 0
  }, [options, value])

  const selectedOption = options[selectedIndex] ?? null

  const filteredOptions = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    if (!normalized) {
      return options
    }
    return options.filter((opt) => {
      const haystack = opt.searchText ?? `${opt.label} ${opt.description ?? ''}`.toLowerCase()
      return haystack.includes(normalized)
    })
  }, [options, query])

  const safeActiveIndex =
    filteredOptions.length === 0
      ? -1
      : Math.min(Math.max(activeIndex, 0), filteredOptions.length - 1)

  // Focus the search box whenever the popover opens so keyboard filtering works immediately.
  useEffect(() => {
    if (isOpen) {
      searchInputRef.current?.focus()
    }
  }, [isOpen])

  // Close the popover when the user clicks outside the picker container.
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

  if (options.length === 0 || !selectedOption) {
    return null
  }

  const total = options.length
  const canStep = total > 1

  const handleToggleOpen = () => {
    if (isOpen) {
      setIsOpen(false)
      setQuery('')
      return
    }
    setQuery('')
    setActiveIndex(selectedIndex)
    setIsOpen(true)
  }

  const handleSelectOption = (id: string) => {
    onChange(id)
    setIsOpen(false)
    setQuery('')
  }

  const handleStep = (delta: number) => {
    if (!canStep) {
      return
    }
    const nextIdx = (selectedIndex + delta + total) % total
    const nextOption = options[nextIdx]
    if (nextOption) {
      onChange(nextOption.id)
    }
  }

  const handleTriggerKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === 'ArrowDown' && !isOpen) {
      event.preventDefault()
      handleToggleOpen()
    }
  }

  const handleSearchKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') {
      event.preventDefault()
      setIsOpen(false)
      setQuery('')
      triggerRef.current?.focus()
      return
    }
    const count = filteredOptions.length
    if (count === 0) {
      return
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const current = safeActiveIndex >= 0 ? safeActiveIndex : 0
      const nextIndex =
        event.key === 'ArrowDown' ? (current + 1) % count : (current - 1 + count) % count
      setActiveIndex(nextIndex)
      optionRefs.current[nextIndex]?.scrollIntoView?.({ block: 'nearest' })
      return
    }
    if (event.key === 'Enter' && safeActiveIndex >= 0) {
      event.preventDefault()
      const chosen = filteredOptions[safeActiveIndex]
      if (chosen) {
        handleSelectOption(chosen.id)
      }
    }
  }

  return (
    <div className="diagram-picker-group">
      <div className="diagram-picker" ref={containerRef}>
        <button
          ref={triggerRef}
          type="button"
          className={`diagram-picker-trigger ${isOpen ? 'is-open' : ''}`}
          aria-haspopup="listbox"
          aria-expanded={isOpen}
          aria-label={ariaLabel}
          title={selectedOption.label}
          onClick={handleToggleOpen}
          onKeyDown={handleTriggerKeyDown}
        >
          <span className="diagram-picker-trigger-content">
            <span className="diagram-picker-trigger-label">{selectedOption.label}</span>
            {selectedOption.inferred && (
              <span className="inferred-badge">{t(locale, 'review.inferredBadge')}</span>
            )}
            {showMetaInTrigger && selectedOption.meta && (
              <span className="diagram-picker-meta">{selectedOption.meta}</span>
            )}
          </span>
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
          <div className="diagram-picker-popover">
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
                placeholder={searchPlaceholder}
                aria-label={searchPlaceholder}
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

            <div role="listbox" className="impact-picker-list" aria-label={ariaLabel}>
              {filteredOptions.length === 0 ? (
                <div className="impact-picker-empty">{emptySearchMessage}</div>
              ) : (
                filteredOptions.map((opt, index) => {
                  const isSelected = opt.id === selectedOption.id
                  const isHighlighted = index === safeActiveIndex
                  return (
                    <button
                      key={opt.id}
                      ref={(el) => {
                        optionRefs.current[index] = el
                      }}
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      className={`impact-picker-option diagram-picker-option ${
                        isSelected ? 'is-selected' : ''
                      } ${isHighlighted ? 'is-active' : ''}`}
                      onMouseEnter={() => setActiveIndex(index)}
                      onClick={() => handleSelectOption(opt.id)}
                    >
                      <span className="diagram-picker-option-main">
                        <span className="diagram-picker-option-label">{opt.label}</span>
                        {opt.inferred && (
                          <span className="inferred-badge">
                            {t(locale, 'review.inferredBadge')}
                          </span>
                        )}
                        {opt.meta && <span className="diagram-picker-meta">{opt.meta}</span>}
                        {isSelected && (
                          <span className="impact-picker-check" aria-hidden="true">
                            ✓
                          </span>
                        )}
                      </span>
                      {opt.description && (
                        <span className="diagram-picker-option-desc">{opt.description}</span>
                      )}
                    </button>
                  )
                })
              )}
            </div>
          </div>
        )}
      </div>

      <div className="diagram-picker-nav" role="group" aria-label={ariaLabel}>
        <button
          type="button"
          className="diagram-picker-nav-btn"
          aria-label={t(locale, 'picker.previous')}
          title={t(locale, 'picker.previous')}
          disabled={!canStep}
          onClick={() => handleStep(-1)}
        >
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M10 3.5 5.5 8l4.5 4.5"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
        <button
          type="button"
          className="diagram-picker-nav-btn"
          aria-label={t(locale, 'picker.next')}
          title={t(locale, 'picker.next')}
          disabled={!canStep}
          onClick={() => handleStep(1)}
        >
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M6 3.5 10.5 8 6 12.5"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
        {canStep && (
          <span className="diagram-picker-counter">
            {selectedIndex + 1} / {total}
          </span>
        )}
      </div>
    </div>
  )
}
