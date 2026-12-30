import { useMemo, useState } from 'react'
import { t, type Locale, type MessageKey } from '../i18n'
import type { IRLocalizationSection, IRRequirement, IRStatus } from '../types/ir'
import type { Selection } from '../types/selection'
import { buildRequirementTree, STATUS_COLORS } from '../utils/irFormat'

type StatusFilter = 'all' | IRStatus

interface RequirementsViewProps {
  requirements: IRRequirement[]
  baseRequirements?: IRRequirement[]
  localization?: IRLocalizationSection | null
  locale: Locale
  selection: Selection | null
  inferredOnly: boolean
  onToggleInferredOnly: (next: boolean) => void
  onSelect: (selection: Selection) => void
}

/**
 * Screen 2 (Track): Collapsible requirement tree with 4-value status and 3 evidence badges.
 */
// @func FUNC-UI-0005
export function RequirementsView({
  requirements,
  baseRequirements,
  localization,
  locale,
  selection,
  inferredOnly,
  onToggleInferredOnly,
  onSelect,
}: RequirementsViewProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [collapsedIds, setCollapsedIds] = useState<Set<string>>(() => new Set())

  const treeItems = useMemo(() => buildRequirementTree(requirements), [requirements])
  const reqById = useMemo(
    () => new Map(requirements.map((req) => [req.req_id, req])),
    [requirements],
  )
  const baseReqById = useMemo(
    () => new Map((baseRequirements ?? []).map((req) => [req.req_id, req])),
    [baseRequirements],
  )
  const activeReqCatalog = useMemo(() => {
    if (!localization || localization.base_language.toLowerCase() === locale.toLowerCase()) {
      return null
    }
    return localization.locales[locale]?.requirements ?? null
  }, [locale, localization])
  const inferredReqCount = useMemo(
    () => requirements.filter((req) => req.review_status === 'inferred').length,
    [requirements],
  )

  const isFiltering = statusFilter !== 'all' || inferredOnly || searchQuery.trim().length > 0

  const visibleItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()

    if (isFiltering) {
      return treeItems.filter(({ req }) => {
        if (statusFilter !== 'all' && req.overall_status !== statusFilter) {
          return false
        }
        if (inferredOnly && req.review_status !== 'inferred') {
          return false
        }
        if (!query) {
          return true
        }
        const baseReq = baseReqById.get(req.req_id)
        const haystack =
          `${req.req_id} ${req.title} ${req.description ?? ''} ${baseReq?.title ?? ''} ${baseReq?.description ?? ''}`.toLowerCase()
        return haystack.includes(query)
      })
    }

    // Hide descendants whose ancestor is currently collapsed.
    return treeItems.filter(({ req }) => {
      let currentParentId = req.parent_req_id
      while (currentParentId) {
        if (collapsedIds.has(currentParentId)) {
          return false
        }
        currentParentId = reqById.get(currentParentId)?.parent_req_id ?? null
      }
      return true
    })
  }, [
    baseReqById,
    collapsedIds,
    inferredOnly,
    isFiltering,
    reqById,
    searchQuery,
    statusFilter,
    treeItems,
  ])

  const parentIds = useMemo(
    () => treeItems.filter((item) => item.hasChildren).map((item) => item.req.req_id),
    [treeItems],
  )

  const toggleCollapse = (reqId: string) => {
    setCollapsedIds((prev) => {
      const next = new Set(prev)
      if (next.has(reqId)) {
        next.delete(reqId)
      } else {
        next.add(reqId)
      }
      return next
    })
  }

  const selectedReqId = selection?.kind === 'requirement' ? selection.reqId : null
  const filterStatuses: StatusFilter[] = ['all', 'pass', 'warn', 'fail', 'unlinked']

  return (
    <div className="panel-scroll">
      <div className="toolbar">
        <input
          type="search"
          className="search-input"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder={t(locale, 'requirements.searchPlaceholder')}
          aria-label={t(locale, 'requirements.searchPlaceholder')}
        />

        <div className="filter-group" role="group" aria-label="Status filter">
          {filterStatuses.map((status) => {
            const labelKey = (
              status === 'all' ? 'requirements.filterAll' : `status.${status}`
            ) as MessageKey
            return (
              <button
                key={status}
                type="button"
                className={`filter-btn ${statusFilter === status ? 'is-active' : ''}`}
                onClick={() => setStatusFilter(status)}
              >
                {t(locale, labelKey)}
              </button>
            )
          })}
        </div>

        {(inferredReqCount > 0 || inferredOnly) && (
          <button
            type="button"
            className={`filter-btn is-inferred ${inferredOnly ? 'is-active' : ''}`}
            aria-pressed={inferredOnly}
            onClick={() => onToggleInferredOnly(!inferredOnly)}
          >
            {t(locale, 'review.filterInferredOnly', { count: inferredReqCount })}
          </button>
        )}

        {!isFiltering && parentIds.length > 0 && (
          <div className="tree-actions">
            <button type="button" className="ghost-btn" onClick={() => setCollapsedIds(new Set())}>
              {t(locale, 'requirements.expandAll')}
            </button>
            <button
              type="button"
              className="ghost-btn"
              onClick={() => setCollapsedIds(new Set(parentIds))}
            >
              {t(locale, 'requirements.collapseAll')}
            </button>
          </div>
        )}
      </div>

      {visibleItems.length === 0 ? (
        <div className="empty-state">{t(locale, 'requirements.empty')}</div>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>{t(locale, 'requirements.colId')}</th>
              <th>{t(locale, 'requirements.colTitle')}</th>
              <th>{t(locale, 'requirements.colStatus')}</th>
              <th>{t(locale, 'requirements.colEvidence')}</th>
            </tr>
          </thead>
          <tbody>
            {visibleItems.map(({ req, depth, hasChildren }) => {
              const isCollapsed = collapsedIds.has(req.req_id)
              const statusColor = STATUS_COLORS[req.overall_status]
              const hasModel = req.allocated_functions.length > 0
              const hasImpl = req.impl_links.length > 0
              const hasTest = req.test_case_ids.length > 0
              const isSelected = selectedReqId === req.req_id

              return (
                <tr
                  key={req.req_id}
                  className={`clickable-row ${isSelected ? 'is-selected' : ''}`}
                  onClick={() => onSelect({ kind: 'requirement', reqId: req.req_id })}
                >
                  <td className="mono-cell">
                    <span
                      className="tree-indent"
                      style={{ paddingLeft: `${isFiltering ? 0 : depth * 18}px` }}
                    >
                      {!isFiltering && hasChildren ? (
                        <button
                          type="button"
                          className="chevron-btn"
                          aria-label={isCollapsed ? 'Expand' : 'Collapse'}
                          onClick={(event) => {
                            event.stopPropagation()
                            toggleCollapse(req.req_id)
                          }}
                        >
                          {isCollapsed ? '▸' : '▾'}
                        </button>
                      ) : (
                        <span className="chevron-spacer" />
                      )}
                      <code>{req.req_id}</code>
                    </span>
                  </td>
                  <td>
                    <div className="req-title-cell">
                      <div className="req-title-line">
                        <strong>{req.title}</strong>
                        {activeReqCatalog?.[req.req_id]?.stale && (
                          <span className="stale-badge">
                            {t(locale, 'localization.staleBadge')}
                          </span>
                        )}
                        {req.review_status === 'inferred' && (
                          <span className="inferred-badge">
                            {t(locale, 'review.inferredBadge')}
                          </span>
                        )}
                        {(req.attachments?.length ?? 0) > 0 && (
                          <span
                            className="req-attachment-badge"
                            title={t(locale, 'requirements.attachmentsCount', {
                              count: req.attachments?.length ?? 0,
                            })}
                          >
                            <svg
                              width="11"
                              height="11"
                              viewBox="0 0 16 16"
                              fill="none"
                              aria-hidden="true"
                            >
                              <path
                                d="M11.8 4.2 6.6 9.4a1.5 1.5 0 0 1-2.1-2.1l5.7-5.7a3 3 0 0 1 4.2 4.2L8.1 12.1a4.5 4.5 0 0 1-6.4-6.4l5.3-5.3"
                                stroke="currentColor"
                                strokeWidth="1.4"
                                strokeLinecap="round"
                                strokeLinejoin="round"
                              />
                            </svg>
                            <span>{req.attachments?.length ?? 0}</span>
                          </span>
                        )}
                      </div>
                      {req.description && <span className="row-subtext">{req.description}</span>}
                    </div>
                  </td>
                  <td>
                    <span
                      className="status-pill compact"
                      style={{ borderColor: statusColor, color: statusColor }}
                    >
                      <span className="status-dot" style={{ backgroundColor: statusColor }} />
                      {t(locale, `status.${req.overall_status}` as MessageKey)}
                    </span>
                  </td>
                  <td>
                    <div className="evidence-badges">
                      <span className={`ev-badge ${hasModel ? 'is-present' : 'is-missing'}`}>
                        {t(locale, 'requirements.badgeModel')}
                      </span>
                      <span className={`ev-badge ${hasImpl ? 'is-present' : 'is-missing'}`}>
                        {t(locale, 'requirements.badgeImpl')}
                      </span>
                      <span className={`ev-badge ${hasTest ? 'is-present' : 'is-missing'}`}>
                        {t(locale, 'requirements.badgeTest')}
                      </span>
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </div>
  )
}
