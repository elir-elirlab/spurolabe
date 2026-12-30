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
import { t, type Locale, type MessageKey } from '../i18n'
import type { CommonIR, IRTestCase } from '../types/ir'
import type { Selection } from '../types/selection'
import { buildFileTree, collectDirectoryPaths, type FileTreeNode } from '../utils/fileTree'
import {
  buildWorkspaceFileIndex,
  clampFilesSidebarWidth,
  computeTraceLookup,
  DEFAULT_FILES_SIDEBAR_WIDTH,
  getMaxFilesSidebarWidth,
  loadFilesSidebarWidth,
  MIN_FILES_SIDEBAR_WIDTH,
  saveFilesSidebarWidth,
  type FileModelElementSummary,
  type FileTraceRole,
  type FileTraceSelection,
  type FileTraceStatus,
  type FileTraceViewMode,
  type TraceFunctionEntry,
  type TraceRequirementEntry,
  type WorkspaceFileIndex,
  type WorkspaceFileRecord,
} from '../utils/fileTraceability'
import { DECISION_STATUS_COLORS, STATUS_COLORS } from '../utils/irFormat'
import { useEditorLink } from './editorLinkContext'
import { ImpactKindBadge } from './ImpactKindBadge'
import { TestOutcomeBadges } from './TestOutcomeBadges'

interface FilesViewProps {
  ir: CommonIR
  locale: Locale
  selection: Selection | null
  onSelect: (selection: Selection) => void
}

type RoleFilter = 'all' | FileTraceRole
type TraceableStatus = Exclude<FileTraceStatus, 'asset'>
type StatusFilter = 'all' | TraceableStatus

const ROLE_FILTER_ORDER: FileTraceRole[] = [
  'impl',
  'test',
  'model',
  'decision',
  'attachment',
  'asset',
]
const STATUS_FILTER_ORDER: TraceableStatus[] = ['direct', 'transitive', 'unlinked', 'ignored']

const ROLE_FILTER_KEYS: Record<RoleFilter, MessageKey> = {
  all: 'files.roleAll',
  impl: 'files.roleImpl',
  test: 'files.roleTest',
  model: 'files.roleModel',
  decision: 'files.roleDecision',
  attachment: 'files.roleAttachment',
  asset: 'files.roleAsset',
}

const ROLE_BADGE_KEYS: Record<FileTraceRole, MessageKey> = {
  impl: 'files.roleBadgeImpl',
  test: 'files.roleBadgeTest',
  model: 'files.roleBadgeModel',
  decision: 'files.roleBadgeDecision',
  attachment: 'files.roleBadgeAttachment',
  asset: 'files.roleBadgeAsset',
}

const STATUS_FILTER_KEYS: Record<StatusFilter, MessageKey> = {
  all: 'files.statusAll',
  direct: 'files.statusDirect',
  transitive: 'files.statusTransitive',
  unlinked: 'files.statusUnlinked',
  ignored: 'files.statusIgnored',
}

const STATUS_BADGE_KEYS: Record<FileTraceStatus, MessageKey> = {
  direct: 'files.statusBadgeDirect',
  transitive: 'files.statusBadgeTransitive',
  unlinked: 'files.statusBadgeUnlinked',
  ignored: 'files.statusBadgeIgnored',
  asset: 'files.statusBadgeAsset',
}

const STATUS_TOOLTIP_KEYS: Record<FileTraceStatus, MessageKey> = {
  direct: 'files.statusTooltipDirect',
  transitive: 'files.statusTooltipTransitive',
  unlinked: 'files.statusTooltipUnlinked',
  ignored: 'files.statusTooltipIgnored',
  asset: 'files.statusTooltipAsset',
}

const MODEL_KIND_KEYS: Record<FileModelElementSummary['kind'], MessageKey> = {
  component: 'files.modelKindComponent',
  function: 'files.modelKindFunction',
  requirement: 'files.modelKindRequirement',
  behavior: 'files.modelKindBehavior',
  activity: 'files.modelKindActivity',
}

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg
      className={`file-tree-chevron ${open ? 'is-open' : ''}`}
      width="12"
      height="12"
      viewBox="0 0 12 12"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M4.25 2.5L7.75 6L4.25 9.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function FolderIcon() {
  return (
    <svg
      className="file-tree-icon is-folder"
      width="14"
      height="14"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M1.75 3.75A1.25 1.25 0 0 1 3 2.5h3.1c.33 0 .65.13.88.37l1.02 1.03H13A1.25 1.25 0 0 1 14.25 5.15v7.1A1.25 1.25 0 0 1 13 13.5H3a1.25 1.25 0 0 1-1.25-1.25v-8.5Z"
        stroke="currentColor"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function FileIcon() {
  return (
    <svg
      className="file-tree-icon is-file"
      width="14"
      height="14"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M4 2.25h5.25L12.5 5.5v8.25H4a1 1 0 0 1-1-1v-9.5a1 1 0 0 1 1-1Z"
        stroke="currentColor"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      <path d="M9 2.25V5.75h3.5" stroke="currentColor" strokeWidth="1.25" strokeLinejoin="round" />
    </svg>
  )
}

function FileExplorerNodes({
  nodes,
  depth,
  index,
  roleFilter,
  collapsedDirs,
  target,
  locale,
  onToggleDir,
  onSelectTarget,
}: {
  nodes: FileTreeNode[]
  depth: number
  index: WorkspaceFileIndex
  roleFilter: RoleFilter
  collapsedDirs: Set<string>
  target: FileTraceSelection | null
  locale: Locale
  onToggleDir: (dirPath: string) => void
  onSelectTarget: (next: FileTraceSelection) => void
}) {
  return (
    <ul className={depth === 0 ? 'file-tree-list' : 'file-tree-children'}>
      {nodes.map((node) => {
        if (node.kind === 'dir') {
          const isExpanded = !collapsedDirs.has(node.path)
          const isSelected = target?.kind === 'dir' && target.path === node.path
          const stats = index.dirStats.get(node.path)
          const linkedCount = stats ? stats.direct + stats.transitive : 0
          // Exclude non-code assets and intentionally ignored files from the directory ratio.
          const trackableCount = stats ? stats.direct + stats.transitive + stats.unlinked : 0
          const hasUnlinked = (stats?.unlinked ?? 0) > 0

          return (
            <li key={`dir:${node.path}`} className="file-tree-item">
              <div className={`files-tree-dir-row ${isSelected ? 'is-selected' : ''}`}>
                <button
                  type="button"
                  className="files-tree-chevron-btn"
                  aria-expanded={isExpanded}
                  aria-label={node.label}
                  onClick={() => onToggleDir(node.path)}
                >
                  <ChevronIcon open={isExpanded} />
                </button>
                <button
                  type="button"
                  className="files-tree-dir-select-btn"
                  aria-pressed={isSelected}
                  onClick={() => onSelectTarget({ kind: 'dir', path: node.path })}
                >
                  <FolderIcon />
                  <code className="file-tree-dir-label">{node.label}/</code>
                  {trackableCount > 0 && (
                    <span
                      className={`files-dir-ratio-pill ${hasUnlinked ? 'has-unlinked' : ''}`}
                      title={t(locale, 'files.dirLinkedRatio', {
                        linked: linkedCount,
                        total: trackableCount,
                      })}
                    >
                      {linkedCount}/{trackableCount}
                    </span>
                  )}
                </button>
              </div>
              {isExpanded && (
                <FileExplorerNodes
                  nodes={node.children}
                  depth={depth + 1}
                  index={index}
                  roleFilter={roleFilter}
                  collapsedDirs={collapsedDirs}
                  target={target}
                  locale={locale}
                  onToggleDir={onToggleDir}
                  onSelectTarget={onSelectTarget}
                />
              )}
            </li>
          )
        }

        const record = index.byPath.get(node.fullPath)
        const isSelected = target?.kind === 'file' && target.path === node.fullPath
        const traceStatus: FileTraceStatus = record?.traceStatus ?? 'unlinked'
        const role: FileTraceRole = record?.role ?? 'impl'

        const isAsset = role === 'asset'

        return (
          <li key={`file:${node.fullPath}`} className="file-tree-item">
            <button
              type="button"
              className={`files-tree-file-btn ${isAsset ? 'is-asset' : ''} ${isSelected ? 'is-selected' : ''}`}
              aria-pressed={isSelected}
              title={node.fullPath}
              onClick={() => onSelectTarget({ kind: 'file', path: node.fullPath })}
            >
              <FileIcon />
              <code className="file-tree-file-name">{node.name}</code>
              {!isAsset && (
                <span className="files-tree-file-badges">
                  {roleFilter === 'all' && (
                    <span className={`files-role-chip is-${role}`}>
                      {t(locale, ROLE_BADGE_KEYS[role])}
                    </span>
                  )}
                  <span
                    className={`files-status-badge is-${traceStatus}`}
                    title={t(locale, STATUS_TOOLTIP_KEYS[traceStatus])}
                  >
                    {t(locale, STATUS_BADGE_KEYS[traceStatus])}
                  </span>
                </span>
              )}
            </button>
          </li>
        )
      })}
    </ul>
  )
}

function RequirementBranch({
  entry,
  locale,
  selection,
  onSelect,
  onJumpToFile,
}: {
  entry: TraceRequirementEntry
  locale: Locale
  selection: Selection | null
  onSelect: (selection: Selection) => void
  onJumpToFile: (filePath: string) => void
}) {
  const { requirement: req, ancestors, testCases } = entry
  const isSelected = selection?.kind === 'requirement' && selection.reqId === req.req_id
  const color = STATUS_COLORS[req.overall_status]
  const ancestorTrail =
    ancestors.length > 0
      ? ancestors
          .slice()
          .reverse()
          .map((a) => a.req_id)
          .join(' / ')
      : null

  return (
    <div className="impact-req-branch">
      <button
        type="button"
        className={`impact-node-btn is-req ${isSelected ? 'is-selected' : ''}`}
        onClick={() => onSelect({ kind: 'requirement', reqId: req.req_id })}
      >
        <span className="status-dot" style={{ backgroundColor: color }} />
        <ImpactKindBadge kind="requirement" locale={locale} />
        <code className="impact-node-id">{req.req_id}</code>
        <span className="impact-node-title">{req.title}</span>
        {ancestorTrail && <span className="impact-ancestor-trail">{ancestorTrail}</span>}
        <span className="status-pill compact" style={{ borderColor: color, color }}>
          {t(locale, `status.${req.overall_status}` as MessageKey)}
        </span>
      </button>

      {testCases.length > 0 && (
        <ul className="impact-children">
          {testCases.map((tc) => (
            <li key={`${req.req_id}:${tc.test_id}`}>
              <TestRow
                tc={tc}
                locale={locale}
                selection={selection}
                onSelect={onSelect}
                onJumpToFile={onJumpToFile}
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function TestRow({
  tc,
  locale,
  selection,
  showReqIds = false,
  onSelect,
  onJumpToFile,
}: {
  tc: IRTestCase
  locale: Locale
  selection: Selection | null
  showReqIds?: boolean
  onSelect: (selection: Selection) => void
  onJumpToFile: (filePath: string) => void
}) {
  const isSelected = selection?.kind === 'testCase' && selection.testId === tc.test_id
  return (
    <div className="files-node-row">
      <button
        type="button"
        className={`impact-node-btn is-test ${isSelected ? 'is-selected' : ''}`}
        onClick={() => onSelect({ kind: 'testCase', testId: tc.test_id })}
      >
        <ImpactKindBadge kind="test" locale={locale} />
        <code className="impact-node-id">{tc.symbol}</code>
        <span className="impact-node-sub">
          {tc.file}:{tc.line}
        </span>
        {showReqIds &&
          tc.req_ids.map((rid) => (
            <span key={rid} className="meta-chip">
              {rid}
            </span>
          ))}
        <TestOutcomeBadges tc={tc} locale={locale} />
      </button>
      <button
        type="button"
        className="files-jump-btn"
        title={tc.file}
        onClick={() => onJumpToFile(tc.file)}
      >
        {t(locale, 'files.jumpToFile')}
      </button>
    </div>
  )
}

function FunctionBranch({
  entry,
  locale,
  selection,
  onSelect,
  onJumpToFile,
}: {
  entry: TraceFunctionEntry
  locale: Locale
  selection: Selection | null
  onSelect: (selection: Selection) => void
  onJumpToFile: (filePath: string) => void
}) {
  const { func, attribution, matchedFiles, requirements } = entry
  const isSelected = selection?.kind === 'feature' && selection.funcId === func.func_id
  const color = STATUS_COLORS[func.overall_status]

  return (
    <div className="impact-func-branch">
      <button
        type="button"
        className={`impact-node-btn is-func ${isSelected ? 'is-selected' : ''}`}
        onClick={() => onSelect({ kind: 'feature', funcId: func.func_id })}
      >
        <span className="status-dot" style={{ backgroundColor: color }} />
        <ImpactKindBadge kind="function" locale={locale} />
        <span
          className={`files-attr-chip is-${attribution}`}
          title={t(
            locale,
            attribution === 'direct'
              ? 'files.statusTooltipDirect'
              : 'files.statusTooltipTransitive',
          )}
        >
          {t(
            locale,
            attribution === 'direct' ? 'files.attributionDirect' : 'files.attributionTransitive',
          )}
        </span>
        <code className="impact-node-id">{func.func_id}</code>
        <span className="impact-node-title">{func.title}</span>
        {matchedFiles.slice(0, 2).map((file) => (
          <span key={file} className="meta-chip">
            {file}
          </span>
        ))}
        {matchedFiles.length > 2 && <span className="meta-chip">+{matchedFiles.length - 2}</span>}
      </button>

      {requirements.length > 0 && (
        <div className="impact-children">
          {requirements.map((reqEntry) => (
            <RequirementBranch
              key={`${func.func_id}:${reqEntry.requirement.req_id}`}
              entry={reqEntry}
              locale={locale}
              selection={selection}
              onSelect={onSelect}
              onJumpToFile={onJumpToFile}
            />
          ))}
        </div>
      )}
    </div>
  )
}

function FileTagsSection({
  file,
  ir,
  locale,
  onSelect,
}: {
  file: WorkspaceFileRecord
  ir: CommonIR
  locale: Locale
  onSelect: (selection: Selection) => void
}) {
  const { buildUri, editorLabel } = useEditorLink()
  const funcById = useMemo(
    () => new Map(ir.functions.map((fn) => [fn.func_id, fn])),
    [ir.functions],
  )
  const reqById = useMemo(
    () => new Map(ir.requirements.map((req) => [req.req_id, req])),
    [ir.requirements],
  )

  const fileLevelIgnore = file.ignoredEntries.find((item) => item.scope === 'file') ?? null

  return (
    <section className="summary-section">
      <h3 className="summary-section-title">{t(locale, 'files.tagsSectionTitle')}</h3>

      {file.role === 'impl' && (
        <div className="files-section-stack">
          {file.implLinks.length > 0 && (
            <div className="files-subblock">
              <span className="impact-group-label">
                {t(locale, 'files.directTagsTitle', { count: file.implLinks.length })}
              </span>
              <ul className="files-tag-list">
                {file.implLinks.map((link) => {
                  const fn = funcById.get(link.func_id)
                  return (
                    <li
                      key={`${link.func_id}:${link.line}:${link.symbol ?? ''}`}
                      className="files-tag-item"
                    >
                      <code className="files-line-badge">L{link.line}</code>
                      <button
                        type="button"
                        className="inline-link-pill"
                        onClick={() => onSelect({ kind: 'feature', funcId: link.func_id })}
                      >
                        {link.func_id}
                      </button>
                      {link.symbol && <code className="files-symbol-name">{link.symbol}</code>}
                      {fn && <span className="files-tag-title">{fn.title}</span>}
                      <a
                        className="vscode-link files-tag-editor-link"
                        href={buildUri(ir.workspace_root, link.file, link.line)}
                      >
                        {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                      </a>
                    </li>
                  )
                })}
              </ul>
            </div>
          )}

          {file.transitiveFuncIds.length > 0 && (
            <div className="files-subblock">
              <span className="impact-group-label">
                {t(locale, 'files.transitiveTitle', { count: file.transitiveFuncIds.length })}
              </span>
              <div className="pill-list">
                {file.transitiveFuncIds.map((fid) => {
                  const fn = funcById.get(fid)
                  return (
                    <button
                      key={fid}
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect({ kind: 'feature', funcId: fid })}
                    >
                      {fid}
                      {fn ? ` · ${fn.title}` : ''}
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          {file.ignoredEntries.length > 0 && (
            <div className="info-banner impact-banner">
              {file.ignoredEntries.map((item, idx) => (
                <div key={`${item.line}:${idx}`}>
                  {t(locale, 'files.ignoredNoticeInline', { reason: item.reason })}
                  {item.symbol ? ` (${item.symbol})` : ''}
                </div>
              ))}
            </div>
          )}

          {file.traceStatus === 'ignored' && file.ignoreReason === 'no_executable_symbols' && (
            <div className="info-banner impact-banner">
              {t(locale, 'files.ignoredNoticeNoExecutable')}
            </div>
          )}

          {file.traceStatus === 'ignored' && file.ignoreReason === 'config' && !fileLevelIgnore && (
            <div className="info-banner impact-banner">
              {t(locale, 'files.ignoredNoticeConfig')}
            </div>
          )}

          {file.traceStatus === 'ignored' &&
            file.ignoreReason === 'inline' &&
            file.ignoredEntries.length === 0 && (
              <div className="info-banner impact-banner">
                {t(locale, 'files.ignoredNoticeInlineFile')}
              </div>
            )}

          {file.findings.length > 0 && (
            <div className="files-subblock">
              <span className="impact-group-label">
                {t(locale, 'files.findingsTitle', { count: file.findings.length })}
              </span>
              <ul className="files-tag-list">
                {file.findings.map((finding) => (
                  <li key={finding.finding_id} className="files-tag-item is-warning">
                    <code className="files-line-badge">L{finding.line}</code>
                    <span className="meta-chip">{finding.code}</span>
                    <code className="files-symbol-name">{finding.symbol ?? finding.file}</code>
                    <a
                      className="vscode-link files-tag-editor-link"
                      href={buildUri(ir.workspace_root, finding.file, finding.line)}
                    >
                      {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {file.traceStatus === 'unlinked' && file.findings.length === 0 && (
            <p className="muted">{t(locale, 'files.unlinkedImplNotice')}</p>
          )}
        </div>
      )}

      {file.role === 'test' && (
        <div className="files-section-stack">
          {file.testCases.length > 0 ? (
            <div className="files-subblock">
              <span className="impact-group-label">
                {t(locale, 'files.testCasesInFileTitle', { count: file.testCases.length })}
              </span>
              <ul className="files-tag-list">
                {file.testCases.map((tc) => (
                  <li key={tc.test_id} className="files-tag-item">
                    <code className="files-line-badge">L{tc.line}</code>
                    <button
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect({ kind: 'testCase', testId: tc.test_id })}
                    >
                      {tc.symbol}
                    </button>
                    {tc.req_ids.map((rid) => (
                      <button
                        key={rid}
                        type="button"
                        className="meta-chip files-clickable-chip"
                        onClick={() => onSelect({ kind: 'requirement', reqId: rid })}
                      >
                        {rid}
                      </button>
                    ))}
                    <TestOutcomeBadges tc={tc} locale={locale} />
                    <a
                      className="vscode-link files-tag-editor-link"
                      href={buildUri(ir.workspace_root, tc.file, tc.line)}
                    >
                      {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ) : file.traceStatus === 'ignored' ? (
            <div className="info-banner impact-banner">
              {t(
                locale,
                file.ignoreReason === 'inline'
                  ? 'files.ignoredNoticeInlineFile'
                  : 'files.ignoredNoticeConfig',
              )}
            </div>
          ) : (
            <p className="muted">{t(locale, 'files.unlinkedTestNotice')}</p>
          )}
        </div>
      )}

      {file.role === 'asset' && (
        <div className="files-section-stack">
          <div className="info-banner impact-banner">{t(locale, 'files.assetNotice')}</div>
        </div>
      )}

      {file.role === 'model' && (
        <div className="files-section-stack">
          {file.modelElements.length > 0 ? (
            <div className="files-subblock">
              <span className="impact-group-label">
                {t(locale, 'files.modelElementsTitle', { count: file.modelElements.length })}
              </span>
              <ul className="files-tag-list">
                {file.modelElements.map((elem) => (
                  <li key={`${elem.kind}:${elem.id}`} className="files-tag-item">
                    <code className="files-line-badge">L{elem.line}</code>
                    <span className="meta-chip">{t(locale, MODEL_KIND_KEYS[elem.kind])}</span>
                    <button
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect(elem.selection)}
                    >
                      {elem.code ? `${elem.code} · ${elem.title}` : elem.title}
                    </button>
                    <a
                      className="vscode-link files-tag-editor-link"
                      href={buildUri(ir.workspace_root, file.path, elem.line)}
                    >
                      {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="muted">{t(locale, 'files.unlinkedModelNotice')}</p>
          )}
        </div>
      )}

      {file.role === 'decision' && (
        <div className="files-section-stack">
          {file.decisions.length > 0 ? (
            <div className="files-subblock">
              <span className="impact-group-label">
                {t(locale, 'files.decisionsInFileTitle', { count: file.decisions.length })}
              </span>
              <ul className="impact-decision-list">
                {file.decisions.map((adr) => {
                  const statusColor = DECISION_STATUS_COLORS[adr.status]
                  return (
                    <li key={adr.adr_id}>
                      <button
                        type="button"
                        className="decision-link-card"
                        onClick={() => onSelect({ kind: 'decision', adrId: adr.adr_id })}
                      >
                        <span className="decision-link-head">
                          <code>{adr.adr_id}</code>
                          <span
                            className="status-pill compact"
                            style={{ borderColor: statusColor, color: statusColor }}
                          >
                            {t(locale, `decisionStatus.${adr.status}` as MessageKey)}
                          </span>
                          <strong className="decision-link-title">{adr.title}</strong>
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            </div>
          ) : null}
          {file.traceStatus === 'unlinked' && (
            <p className="muted">{t(locale, 'files.unlinkedDecisionNotice')}</p>
          )}
        </div>
      )}

      {file.role === 'attachment' && (
        <div className="files-section-stack">
          {file.attachmentReqIds.length > 0 ? (
            <div className="files-subblock">
              <span className="impact-group-label">
                {t(locale, 'files.attachmentsInFileTitle', {
                  count: file.attachmentReqIds.length,
                })}
              </span>
              <div className="pill-list">
                {file.attachmentReqIds.map((rid) => {
                  const req = reqById.get(rid)
                  return (
                    <button
                      key={rid}
                      type="button"
                      className="inline-link-pill"
                      onClick={() => onSelect({ kind: 'requirement', reqId: rid })}
                    >
                      {rid}
                      {req ? ` · ${req.title}` : ''}
                    </button>
                  )
                })}
              </div>
            </div>
          ) : (
            <p className="muted">{t(locale, 'files.unlinkedAttachmentNotice')}</p>
          )}
        </div>
      )}

      {file.orphanLinks.length > 0 && (
        <div className="files-subblock">
          <span className="impact-group-label">
            {t(locale, 'files.orphanTagsTitle', { count: file.orphanLinks.length })}
          </span>
          <ul className="files-tag-list">
            {file.orphanLinks.map((orphan, idx) => (
              <li
                key={`${orphan.tag_id}:${orphan.line}:${idx}`}
                className="files-tag-item is-warning"
              >
                <code className="files-line-badge">L{orphan.line}</code>
                <span className="meta-chip">@{orphan.tag_kind}</span>
                <code className="files-symbol-name">{orphan.tag_id}</code>
                {orphan.symbol && <span className="files-tag-title">{orphan.symbol}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

function FilesViewContent({ ir, locale, selection, onSelect }: FilesViewProps) {
  const { buildUri, editorLabel } = useEditorLink()
  const index = useMemo(() => buildWorkspaceFileIndex(ir), [ir])

  const [query, setQuery] = useState<string>('')
  const [roleFilter, setRoleFilter] = useState<RoleFilter>('all')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [viewMode, setViewMode] = useState<FileTraceViewMode>('hierarchy')
  const [collapsedDirs, setCollapsedDirs] = useState<Set<string>>(() => new Set())
  const [sidebarWidth, setSidebarWidth] = useState<number>(() => loadFilesSidebarWidth())
  const [isResizingSidebar, setIsResizingSidebar] = useState<boolean>(false)
  const viewRef = useRef<HTMLDivElement | null>(null)
  const dragCleanupRef = useRef<(() => void) | null>(null)
  const [selectedTarget, setSelectedTarget] = useState<FileTraceSelection | null>(() => {
    const first = index.files[0]
    return first ? { kind: 'file', path: first.path } : null
  })

  useEffect(() => {
    return () => {
      dragCleanupRef.current?.()
    }
  }, [])

  useEffect(() => {
    const handleWindowResize = () => {
      const containerWidth = viewRef.current?.clientWidth || window.innerWidth
      setSidebarWidth((prev) => clampFilesSidebarWidth(prev, containerWidth))
    }
    window.addEventListener('resize', handleWindowResize)
    return () => window.removeEventListener('resize', handleWindowResize)
  }, [])

  const handleResizerPointerDown = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      if (event.button !== 0) {
        return
      }
      event.preventDefault()
      dragCleanupRef.current?.()

      const startX = event.clientX
      const startWidth = sidebarWidth
      let latestWidth = startWidth
      const prevCursor = document.body.style.cursor
      const prevUserSelect = document.body.style.userSelect

      setIsResizingSidebar(true)
      document.body.style.cursor = 'col-resize'
      document.body.style.userSelect = 'none'

      const handlePointerMove = (moveEvent: PointerEvent) => {
        const containerWidth = viewRef.current?.clientWidth || window.innerWidth
        latestWidth = clampFilesSidebarWidth(
          startWidth + (moveEvent.clientX - startX),
          containerWidth,
        )
        setSidebarWidth(latestWidth)
      }

      const finishDrag = () => {
        window.removeEventListener('pointermove', handlePointerMove)
        window.removeEventListener('pointerup', finishDrag)
        window.removeEventListener('pointercancel', finishDrag)
        document.body.style.cursor = prevCursor
        document.body.style.userSelect = prevUserSelect
        setIsResizingSidebar(false)
        saveFilesSidebarWidth(latestWidth)
        dragCleanupRef.current = null
      }

      dragCleanupRef.current = finishDrag
      window.addEventListener('pointermove', handlePointerMove)
      window.addEventListener('pointerup', finishDrag)
      window.addEventListener('pointercancel', finishDrag)
    },
    [sidebarWidth],
  )

  const handleResizerDoubleClick = useCallback(() => {
    const containerWidth = viewRef.current?.clientWidth || window.innerWidth
    const resetWidth = clampFilesSidebarWidth(DEFAULT_FILES_SIDEBAR_WIDTH, containerWidth)
    setSidebarWidth(resetWidth)
    saveFilesSidebarWidth(resetWidth)
  }, [])

  const handleResizerKeyDown = useCallback((event: ReactKeyboardEvent<HTMLDivElement>) => {
    const step = event.shiftKey ? 64 : 24
    const containerWidth = viewRef.current?.clientWidth || window.innerWidth
    if (event.key === 'ArrowRight') {
      event.preventDefault()
      setSidebarWidth((prev) => {
        const next = clampFilesSidebarWidth(prev + step, containerWidth)
        saveFilesSidebarWidth(next)
        return next
      })
    } else if (event.key === 'ArrowLeft') {
      event.preventDefault()
      setSidebarWidth((prev) => {
        const next = clampFilesSidebarWidth(prev - step, containerWidth)
        saveFilesSidebarWidth(next)
        return next
      })
    } else if (event.key === 'Home') {
      event.preventDefault()
      const resetWidth = clampFilesSidebarWidth(DEFAULT_FILES_SIDEBAR_WIDTH, containerWidth)
      setSidebarWidth(resetWidth)
      saveFilesSidebarWidth(resetWidth)
    }
  }, [])

  const filteredFiles = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase()
    return index.files.filter((file) => {
      if (roleFilter !== 'all' && file.role !== roleFilter) {
        return false
      }
      if (statusFilter !== 'all' && file.traceStatus !== statusFilter) {
        return false
      }
      if (normalizedQuery && !file.path.toLowerCase().includes(normalizedQuery)) {
        return false
      }
      return true
    })
  }, [index.files, query, roleFilter, statusFilter])

  const tree = useMemo(() => buildFileTree(filteredFiles.map((file) => file.path)), [filteredFiles])
  const dirPaths = useMemo(() => collectDirectoryPaths(tree), [tree])
  const allDirsCollapsed = dirPaths.length > 0 && collapsedDirs.size >= dirPaths.length

  const lookup = useMemo(() => {
    if (!selectedTarget) {
      return null
    }
    return computeTraceLookup(ir, index, selectedTarget)
  }, [ir, index, selectedTarget])

  const handleToggleDir = (dirPath: string) => {
    setCollapsedDirs((prev) => {
      const next = new Set(prev)
      if (next.has(dirPath)) {
        next.delete(dirPath)
      } else {
        next.add(dirPath)
      }
      return next
    })
  }

  const handleToggleAllDirs = () => {
    if (allDirsCollapsed) {
      setCollapsedDirs(new Set())
    } else {
      setCollapsedDirs(new Set(dirPaths))
    }
  }

  const handleJumpToFile = (filePath: string) => {
    const record = index.byPath.get(filePath)
    if (!record) {
      return
    }
    // Reset active filters if they would hide the jump target, and expand all folders.
    if (roleFilter !== 'all' && record.role !== roleFilter) {
      setRoleFilter('all')
    }
    if (statusFilter !== 'all' && record.traceStatus !== statusFilter) {
      setStatusFilter('all')
    }
    if (query.trim() && !record.path.toLowerCase().includes(query.trim().toLowerCase())) {
      setQuery('')
    }
    setCollapsedDirs(new Set())
    setSelectedTarget({ kind: 'file', path: record.path })
  }

  const hasConnectedItems =
    lookup !== null &&
    (lookup.counts.functions > 0 ||
      lookup.counts.requirements > 0 ||
      lookup.counts.testCases > 0 ||
      lookup.counts.decisions > 0)

  const isSingleTestFile = lookup?.selection.kind === 'file' && lookup.targetFile?.role === 'test'

  return (
    <div
      ref={viewRef}
      className={`files-view ${isResizingSidebar ? 'is-resizing' : ''}`}
      style={{ '--files-sidebar-width': `${sidebarWidth}px` } as CSSProperties}
    >
      <aside className="files-sidebar" aria-label={t(locale, 'files.treeAriaLabel')}>
        <div className="files-sidebar-controls">
          <div className="files-search-wrap">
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
              type="text"
              className="files-search-input"
              placeholder={t(locale, 'files.searchPlaceholder')}
              aria-label={t(locale, 'files.searchPlaceholder')}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            {query && (
              <button
                type="button"
                className="impact-picker-clear"
                aria-label={t(locale, 'files.clearSearch')}
                onClick={() => setQuery('')}
              >
                ×
              </button>
            )}
          </div>

          <div className="files-filter-selects">
            <label className="files-select-field">
              <span className="files-select-label">{t(locale, 'files.filterRoleLabel')}</span>
              <select
                className={`files-select ${roleFilter !== 'all' ? 'is-filtered' : ''}`}
                aria-label={t(locale, 'files.filterRoleLabel')}
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value as RoleFilter)}
              >
                <option value="all">
                  {t(locale, ROLE_FILTER_KEYS.all, { count: index.roleCounts.all })}
                </option>
                {ROLE_FILTER_ORDER.filter((role) => index.roleCounts[role] > 0).map((role) => (
                  <option key={role} value={role}>
                    {t(locale, ROLE_FILTER_KEYS[role], { count: index.roleCounts[role] })}
                  </option>
                ))}
              </select>
            </label>

            <label className="files-select-field">
              <span className="files-select-label">{t(locale, 'files.filterStatusLabel')}</span>
              <select
                className={`files-select ${statusFilter !== 'all' ? 'is-filtered' : ''}`}
                aria-label={t(locale, 'files.filterStatusLabel')}
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
              >
                <option value="all">
                  {t(locale, STATUS_FILTER_KEYS.all, {
                    count:
                      index.statusCounts.direct +
                      index.statusCounts.transitive +
                      index.statusCounts.unlinked +
                      index.statusCounts.ignored,
                  })}
                </option>
                {STATUS_FILTER_ORDER.filter((status) => index.statusCounts[status] > 0).map(
                  (status) => (
                    <option key={status} value={status}>
                      {t(locale, STATUS_FILTER_KEYS[status], { count: index.statusCounts[status] })}
                    </option>
                  ),
                )}
              </select>
            </label>
          </div>

          {dirPaths.length > 0 && (
            <div className="files-tree-toolbar">
              <button type="button" className="file-tree-action-btn" onClick={handleToggleAllDirs}>
                {t(locale, allDirsCollapsed ? 'files.expandAllDirs' : 'files.collapseAllDirs')}
              </button>
            </div>
          )}
        </div>

        <div className="files-tree-scroll">
          {tree.length === 0 ? (
            <p className="muted files-empty-tree">{t(locale, 'files.emptyTree')}</p>
          ) : (
            <FileExplorerNodes
              nodes={tree}
              depth={0}
              index={index}
              roleFilter={roleFilter}
              collapsedDirs={collapsedDirs}
              target={selectedTarget}
              locale={locale}
              onToggleDir={handleToggleDir}
              onSelectTarget={setSelectedTarget}
            />
          )}
        </div>
      </aside>

      <div
        role="separator"
        aria-orientation="vertical"
        aria-label={t(locale, 'files.resizeSidebar')}
        aria-valuemin={MIN_FILES_SIDEBAR_WIDTH}
        aria-valuemax={getMaxFilesSidebarWidth()}
        aria-valuenow={sidebarWidth}
        tabIndex={0}
        className={`files-sidebar-resizer ${isResizingSidebar ? 'is-dragging' : ''}`}
        onPointerDown={handleResizerPointerDown}
        onDoubleClick={handleResizerDoubleClick}
        onKeyDown={handleResizerKeyDown}
      />

      <div className="panel-scroll files-detail">
        {!lookup ? (
          <p className="muted">{t(locale, 'files.selectPrompt')}</p>
        ) : (
          <>
            <header className="files-detail-header">
              <div className="files-detail-title-row">
                <code className="files-detail-path">
                  {lookup.selection.kind === 'dir'
                    ? `${lookup.selection.path}/`
                    : lookup.selection.path}
                </code>
                {lookup.targetFile ? (
                  <>
                    <span className={`files-role-chip is-${lookup.targetFile.role}`}>
                      {t(locale, ROLE_BADGE_KEYS[lookup.targetFile.role])}
                    </span>
                    <span
                      className={`files-status-badge is-${lookup.targetFile.traceStatus}`}
                      title={t(locale, STATUS_TOOLTIP_KEYS[lookup.targetFile.traceStatus])}
                    >
                      {t(locale, STATUS_BADGE_KEYS[lookup.targetFile.traceStatus])}
                    </span>
                    <a
                      className="vscode-link"
                      href={buildUri(ir.workspace_root, lookup.targetFile.path, 1)}
                    >
                      {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                    </a>
                  </>
                ) : (
                  <span className="meta-chip">
                    {t(locale, 'files.dirFilesTotal', { count: lookup.dirStats?.total ?? 0 })}
                  </span>
                )}
              </div>

              {lookup.targetFile?.role !== 'asset' && (
                <div className="impact-kpi-strip">
                  <div className="impact-kpi-item">
                    <span className="impact-kpi-label">{t(locale, 'files.kpiFunctions')}</span>
                    <strong className="impact-kpi-val">{lookup.counts.functions}</strong>
                  </div>
                  <div className="impact-kpi-item">
                    <span className="impact-kpi-label">{t(locale, 'files.kpiRequirements')}</span>
                    <strong className="impact-kpi-val">{lookup.counts.requirements}</strong>
                  </div>
                  <div className="impact-kpi-item">
                    <span className="impact-kpi-label">{t(locale, 'files.kpiTests')}</span>
                    <strong className="impact-kpi-val">{lookup.counts.testCases}</strong>
                  </div>
                  <div className="impact-kpi-item">
                    <span className="impact-kpi-label">{t(locale, 'files.kpiDecisions')}</span>
                    <strong className="impact-kpi-val">{lookup.counts.decisions}</strong>
                  </div>
                </div>
              )}
            </header>

            {/* Section A: Tags & Attribution (File) or Status Breakdown (Directory) */}
            {lookup.targetFile ? (
              <FileTagsSection
                file={lookup.targetFile}
                ir={ir}
                locale={locale}
                onSelect={onSelect}
              />
            ) : (
              lookup.dirStats && (
                <section className="summary-section">
                  <h3 className="summary-section-title">{t(locale, 'files.dirSummaryTitle')}</h3>
                  <div className="files-dir-breakdown">
                    <span
                      className="files-status-badge is-direct"
                      title={t(locale, 'files.statusTooltipDirect')}
                    >
                      {t(locale, 'files.statusDirect', { count: lookup.dirStats.direct })}
                    </span>
                    <span
                      className="files-status-badge is-transitive"
                      title={t(locale, 'files.statusTooltipTransitive')}
                    >
                      {t(locale, 'files.statusTransitive', { count: lookup.dirStats.transitive })}
                    </span>
                    <span
                      className="files-status-badge is-unlinked"
                      title={t(locale, 'files.statusTooltipUnlinked')}
                    >
                      {t(locale, 'files.statusUnlinked', { count: lookup.dirStats.unlinked })}
                    </span>
                    <span
                      className="files-status-badge is-ignored"
                      title={t(locale, 'files.statusTooltipIgnored')}
                    >
                      {t(locale, 'files.statusIgnored', { count: lookup.dirStats.ignored })}
                    </span>
                    {lookup.dirStats.asset > 0 && (
                      <span
                        className="files-status-badge is-asset"
                        title={t(locale, 'files.statusTooltipAsset')}
                      >
                        {t(locale, 'files.dirAssetCount', { count: lookup.dirStats.asset })}
                      </span>
                    )}
                  </div>

                  {lookup.unlinkedFiles.length > 0 ? (
                    <div className="files-subblock">
                      <span className="impact-group-label">
                        {t(locale, 'files.dirUnlinkedTitle', {
                          count: lookup.unlinkedFiles.length,
                        })}
                      </span>
                      <ul className="files-tag-list">
                        {lookup.unlinkedFiles.map((file) => (
                          <li key={file.path} className="files-tag-item">
                            <span className={`files-role-chip is-${file.role}`}>
                              {t(locale, ROLE_BADGE_KEYS[file.role])}
                            </span>
                            <button
                              type="button"
                              className="inline-link-pill"
                              onClick={() => handleJumpToFile(file.path)}
                            >
                              {file.path}
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : (
                    <p className="muted">{t(locale, 'files.dirNoUnlinked')}</p>
                  )}
                </section>
              )
            )}

            {/* Section B: Connected Traceability (Hierarchy / Flat toggle) */}
            {lookup.targetFile?.role !== 'asset' && (
              <section className="summary-section">
                <div className="files-section-header">
                  <h3 className="summary-section-title">
                    {t(locale, 'files.connectedSectionTitle')}
                  </h3>
                  <div
                    className="files-view-toggle"
                    role="group"
                    aria-label={t(locale, 'files.connectedSectionTitle')}
                  >
                    <button
                      type="button"
                      className={`filter-btn compact ${viewMode === 'hierarchy' ? 'is-active' : ''}`}
                      aria-pressed={viewMode === 'hierarchy'}
                      onClick={() => setViewMode('hierarchy')}
                    >
                      {t(locale, 'files.viewHierarchy')}
                    </button>
                    <button
                      type="button"
                      className={`filter-btn compact ${viewMode === 'flat' ? 'is-active' : ''}`}
                      aria-pressed={viewMode === 'flat'}
                      onClick={() => setViewMode('flat')}
                    >
                      {t(locale, 'files.viewFlat')}
                    </button>
                  </div>
                </div>

                {!hasConnectedItems ? (
                  <p className="muted">{t(locale, 'files.connectedEmpty')}</p>
                ) : viewMode === 'hierarchy' ? (
                  isSingleTestFile ? (
                    <div className="impact-tree">
                      {lookup.testReverseBranches.map((branch) => {
                        const tc = branch.testCase
                        const tcSelected =
                          selection?.kind === 'testCase' && selection.testId === tc.test_id
                        return (
                          <div key={tc.test_id} className="impact-branch">
                            <button
                              type="button"
                              className={`impact-node-btn is-test ${tcSelected ? 'is-selected' : ''}`}
                              onClick={() => onSelect({ kind: 'testCase', testId: tc.test_id })}
                            >
                              <ImpactKindBadge kind="test" locale={locale} />
                              <code className="impact-node-id">{tc.symbol}</code>
                              <TestOutcomeBadges tc={tc} locale={locale} />
                            </button>

                            {branch.requirements.length > 0 && (
                              <div className="impact-children">
                                {branch.requirements.map((reqEntry) => {
                                  const req = reqEntry.requirement
                                  const reqColor = STATUS_COLORS[req.overall_status]
                                  const reqSelected =
                                    selection?.kind === 'requirement' &&
                                    selection.reqId === req.req_id
                                  return (
                                    <div
                                      key={`${tc.test_id}:${req.req_id}`}
                                      className="impact-req-branch"
                                    >
                                      <button
                                        type="button"
                                        className={`impact-node-btn is-req ${reqSelected ? 'is-selected' : ''}`}
                                        onClick={() =>
                                          onSelect({ kind: 'requirement', reqId: req.req_id })
                                        }
                                      >
                                        <span
                                          className="status-dot"
                                          style={{ backgroundColor: reqColor }}
                                        />
                                        <ImpactKindBadge kind="requirement" locale={locale} />
                                        <code className="impact-node-id">{req.req_id}</code>
                                        <span className="impact-node-title">{req.title}</span>
                                        <span
                                          className="status-pill compact"
                                          style={{ borderColor: reqColor, color: reqColor }}
                                        >
                                          {t(locale, `status.${req.overall_status}` as MessageKey)}
                                        </span>
                                      </button>

                                      {reqEntry.functions.length > 0 && (
                                        <div className="impact-children">
                                          {reqEntry.functions.map((fnEntry) => {
                                            const fn = fnEntry.func
                                            const fnSelected =
                                              selection?.kind === 'feature' &&
                                              selection.funcId === fn.func_id
                                            const fnColor = STATUS_COLORS[fn.overall_status]
                                            return (
                                              <div
                                                key={`${req.req_id}:${fn.func_id}`}
                                                className="impact-func-branch"
                                              >
                                                <button
                                                  type="button"
                                                  className={`impact-node-btn is-func ${fnSelected ? 'is-selected' : ''}`}
                                                  onClick={() =>
                                                    onSelect({
                                                      kind: 'feature',
                                                      funcId: fn.func_id,
                                                    })
                                                  }
                                                >
                                                  <span
                                                    className="status-dot"
                                                    style={{ backgroundColor: fnColor }}
                                                  />
                                                  <ImpactKindBadge
                                                    kind="function"
                                                    locale={locale}
                                                  />
                                                  <code className="impact-node-id">
                                                    {fn.func_id}
                                                  </code>
                                                  <span className="impact-node-title">
                                                    {fn.title}
                                                  </span>
                                                  {fnEntry.ownerComponentName && (
                                                    <span className="meta-chip">
                                                      {fnEntry.ownerComponentName}
                                                    </span>
                                                  )}
                                                </button>

                                                {fnEntry.implFiles.length > 0 && (
                                                  <ul className="impact-children">
                                                    {fnEntry.implFiles.map((impl, idx) => (
                                                      <li
                                                        key={`${fn.func_id}:${impl.file}:${impl.line}:${idx}`}
                                                      >
                                                        <div className="files-impl-jump-row">
                                                          <FileIcon />
                                                          <code className="files-symbol-name">
                                                            {impl.file}:{impl.line}
                                                          </code>
                                                          {impl.symbol && (
                                                            <span className="files-tag-title">
                                                              {impl.symbol}
                                                            </span>
                                                          )}
                                                          <button
                                                            type="button"
                                                            className="files-jump-btn"
                                                            onClick={() =>
                                                              handleJumpToFile(impl.file)
                                                            }
                                                          >
                                                            {t(locale, 'files.jumpToFile')}
                                                          </button>
                                                        </div>
                                                      </li>
                                                    ))}
                                                  </ul>
                                                )}
                                              </div>
                                            )
                                          })}
                                        </div>
                                      )}
                                    </div>
                                  )
                                })}
                              </div>
                            )}
                          </div>
                        )
                      })}
                    </div>
                  ) : (
                    <div className="impact-tree">
                      {lookup.branches.map((branch) => {
                        const comp = branch.component
                        const compSelected =
                          selection?.kind === 'component' && selection.partId === comp.id
                        const color = STATUS_COLORS[comp.status]
                        return (
                          <div key={comp.id} className="impact-branch">
                            <button
                              type="button"
                              className={`impact-node-btn is-comp ${compSelected ? 'is-selected' : ''}`}
                              onClick={() => onSelect({ kind: 'component', partId: comp.id })}
                            >
                              <span className="status-dot" style={{ backgroundColor: color }} />
                              <ImpactKindBadge kind="component" locale={locale} />
                              <strong className="impact-node-title">{comp.name}</strong>
                              <span
                                className="status-pill compact"
                                style={{ borderColor: color, color }}
                              >
                                {t(locale, `status.${comp.status}` as MessageKey)}
                              </span>
                            </button>
                            <div className="impact-children">
                              {branch.functions.map((fnEntry) => (
                                <FunctionBranch
                                  key={`${comp.id}:${fnEntry.func.func_id}`}
                                  entry={fnEntry}
                                  locale={locale}
                                  selection={selection}
                                  onSelect={onSelect}
                                  onJumpToFile={handleJumpToFile}
                                />
                              ))}
                            </div>
                          </div>
                        )
                      })}

                      {lookup.unassignedFunctions.length > 0 && (
                        <div className="impact-branch">
                          <span className="impact-group-label">
                            {t(locale, 'files.unassignedFunctions')}
                          </span>
                          <div className="impact-children">
                            {lookup.unassignedFunctions.map((fnEntry) => (
                              <FunctionBranch
                                key={`unassigned:${fnEntry.func.func_id}`}
                                entry={fnEntry}
                                locale={locale}
                                selection={selection}
                                onSelect={onSelect}
                                onJumpToFile={handleJumpToFile}
                              />
                            ))}
                          </div>
                        </div>
                      )}

                      {lookup.orphanRequirements.length > 0 && (
                        <div className="impact-branch">
                          <span className="impact-group-label">
                            {t(locale, 'files.orphanRequirements')}
                          </span>
                          <div className="impact-children">
                            {lookup.orphanRequirements.map((reqEntry) => (
                              <RequirementBranch
                                key={`orphan:${reqEntry.requirement.req_id}`}
                                entry={reqEntry}
                                locale={locale}
                                selection={selection}
                                onSelect={onSelect}
                                onJumpToFile={handleJumpToFile}
                              />
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )
                ) : (
                  <div className="files-flat-stack">
                    {lookup.flat.functions.length > 0 && (
                      <div className="files-flat-section">
                        <span className="impact-group-label">
                          {t(locale, 'files.flatFunctionsTitle', {
                            count: lookup.flat.functions.length,
                          })}
                        </span>
                        <ul className="files-flat-list">
                          {lookup.flat.functions.map((item) => {
                            const fn = item.func
                            const color = STATUS_COLORS[fn.overall_status]
                            const isSelected =
                              selection?.kind === 'feature' && selection.funcId === fn.func_id
                            return (
                              <li key={fn.func_id}>
                                <button
                                  type="button"
                                  className={`impact-node-btn is-func ${isSelected ? 'is-selected' : ''}`}
                                  onClick={() => onSelect({ kind: 'feature', funcId: fn.func_id })}
                                >
                                  <span className="status-dot" style={{ backgroundColor: color }} />
                                  <ImpactKindBadge kind="function" locale={locale} />
                                  <span
                                    className={`files-attr-chip is-${item.attribution}`}
                                    title={t(
                                      locale,
                                      item.attribution === 'direct'
                                        ? 'files.statusTooltipDirect'
                                        : 'files.statusTooltipTransitive',
                                    )}
                                  >
                                    {t(
                                      locale,
                                      item.attribution === 'direct'
                                        ? 'files.attributionDirect'
                                        : 'files.attributionTransitive',
                                    )}
                                  </span>
                                  <code className="impact-node-id">{fn.func_id}</code>
                                  <span className="impact-node-title">{fn.title}</span>
                                  {item.ownerComponentName && (
                                    <span className="meta-chip">{item.ownerComponentName}</span>
                                  )}
                                </button>
                              </li>
                            )
                          })}
                        </ul>
                      </div>
                    )}

                    {lookup.flat.requirements.length > 0 && (
                      <div className="files-flat-section">
                        <span className="impact-group-label">
                          {t(locale, 'files.flatRequirementsTitle', {
                            count: lookup.flat.requirements.length,
                          })}
                        </span>
                        <ul className="files-flat-list">
                          {lookup.flat.requirements.map(({ requirement: req, ancestors }) => {
                            const color = STATUS_COLORS[req.overall_status]
                            const isSelected =
                              selection?.kind === 'requirement' && selection.reqId === req.req_id
                            const trail =
                              ancestors.length > 0
                                ? ancestors
                                    .slice()
                                    .reverse()
                                    .map((a) => a.req_id)
                                    .join(' / ')
                                : null
                            return (
                              <li key={req.req_id}>
                                <button
                                  type="button"
                                  className={`impact-node-btn is-req ${isSelected ? 'is-selected' : ''}`}
                                  onClick={() =>
                                    onSelect({ kind: 'requirement', reqId: req.req_id })
                                  }
                                >
                                  <span className="status-dot" style={{ backgroundColor: color }} />
                                  <ImpactKindBadge kind="requirement" locale={locale} />
                                  <code className="impact-node-id">{req.req_id}</code>
                                  <span className="impact-node-title">{req.title}</span>
                                  {trail && <span className="impact-ancestor-trail">{trail}</span>}
                                  <span
                                    className="status-pill compact"
                                    style={{ borderColor: color, color }}
                                  >
                                    {t(locale, `status.${req.overall_status}` as MessageKey)}
                                  </span>
                                </button>
                              </li>
                            )
                          })}
                        </ul>
                      </div>
                    )}

                    {lookup.flat.testCases.length > 0 && (
                      <div className="files-flat-section">
                        <span className="impact-group-label">
                          {t(locale, 'files.flatTestsTitle', {
                            count: lookup.flat.testCases.length,
                          })}
                        </span>
                        <ul className="files-flat-list">
                          {lookup.flat.testCases.map((tc) => (
                            <li key={tc.test_id}>
                              <TestRow
                                tc={tc}
                                locale={locale}
                                selection={selection}
                                showReqIds
                                onSelect={onSelect}
                                onJumpToFile={handleJumpToFile}
                              />
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {lookup.flat.decisions.length > 0 && (
                      <div className="files-flat-section">
                        <span className="impact-group-label">
                          {t(locale, 'files.flatDecisionsTitle', {
                            count: lookup.flat.decisions.length,
                          })}
                        </span>
                        <ul className="impact-decision-list">
                          {lookup.flat.decisions.map((adr) => {
                            const statusColor = DECISION_STATUS_COLORS[adr.status]
                            const isSelected =
                              selection?.kind === 'decision' && selection.adrId === adr.adr_id
                            return (
                              <li key={adr.adr_id}>
                                <button
                                  type="button"
                                  className={`decision-link-card ${isSelected ? 'is-selected' : ''}`}
                                  onClick={() => onSelect({ kind: 'decision', adrId: adr.adr_id })}
                                >
                                  <span className="decision-link-head">
                                    <code>{adr.adr_id}</code>
                                    <span
                                      className="status-pill compact"
                                      style={{ borderColor: statusColor, color: statusColor }}
                                    >
                                      {t(locale, `decisionStatus.${adr.status}` as MessageKey)}
                                    </span>
                                    <strong className="decision-link-title">{adr.title}</strong>
                                  </span>
                                </button>
                              </li>
                            )
                          })}
                        </ul>
                      </div>
                    )}
                  </div>
                )}

                {/* In Hierarchy mode, still surface related ADRs cleanly below the tree */}
                {viewMode === 'hierarchy' && lookup.flat.decisions.length > 0 && (
                  <div className="files-subblock files-hierarchy-decisions">
                    <span className="impact-group-label">
                      {t(locale, 'files.flatDecisionsTitle', {
                        count: lookup.flat.decisions.length,
                      })}
                    </span>
                    <ul className="impact-decision-list">
                      {lookup.flat.decisions.map((adr) => {
                        const statusColor = DECISION_STATUS_COLORS[adr.status]
                        const isSelected =
                          selection?.kind === 'decision' && selection.adrId === adr.adr_id
                        return (
                          <li key={adr.adr_id}>
                            <button
                              type="button"
                              className={`decision-link-card ${isSelected ? 'is-selected' : ''}`}
                              onClick={() => onSelect({ kind: 'decision', adrId: adr.adr_id })}
                            >
                              <span className="decision-link-head">
                                <code>{adr.adr_id}</code>
                                <span
                                  className="status-pill compact"
                                  style={{ borderColor: statusColor, color: statusColor }}
                                >
                                  {t(locale, `decisionStatus.${adr.status}` as MessageKey)}
                                </span>
                                <strong className="decision-link-title">{adr.title}</strong>
                              </span>
                            </button>
                          </li>
                        )
                      })}
                    </ul>
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </div>
  )
}

/**
 * Independent Files tab providing a searchable workspace file tree and direct
 * reverse-lookup traceability view for a single file or directory.
 */
// @func FUNC-UI-0006
export function FilesView(props: FilesViewProps) {
  return <FilesViewContent key={`${props.ir.workspace_root}:${props.ir.generated_at}`} {...props} />
}
