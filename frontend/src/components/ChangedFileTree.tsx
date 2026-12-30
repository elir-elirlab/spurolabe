import { useMemo, useState } from 'react'
import { t, type Locale, type MessageKey } from '../i18n'
import { buildFileTree, collectDirectoryPaths, type FileTreeNode } from '../utils/fileTree'
import type { ChangedFileStatus } from '../utils/impactAnalysis'
import { useEditorLink } from './editorLinkContext'

const STATUS_MESSAGE_KEYS: Record<ChangedFileStatus, MessageKey> = {
  model: 'impact.fileStatusModel',
  impl: 'impact.fileStatusImpl',
  test: 'impact.fileStatusTest',
  decision: 'impact.fileStatusDecision',
  attachment: 'impact.fileStatusAttachment',
  unmapped: 'impact.fileStatusUnmapped',
}

interface ChangedFileTreeProps {
  title: string
  countBadge?: number
  ariaLabel?: string
  files: string[]
  fileStatuses?: Record<string, ChangedFileStatus>
  workspaceRoot: string
  locale: Locale
  defaultCollapsedThreshold?: number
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

function FileTreeNodes({
  nodes,
  depth,
  collapsedDirs,
  fileStatuses,
  workspaceRoot,
  locale,
  onToggleDir,
}: {
  nodes: FileTreeNode[]
  depth: number
  collapsedDirs: Set<string>
  fileStatuses?: Record<string, ChangedFileStatus>
  workspaceRoot: string
  locale: Locale
  onToggleDir: (dirPath: string) => void
}) {
  const { buildUri, editorLabel } = useEditorLink()
  return (
    <ul className={depth === 0 ? 'file-tree-list' : 'file-tree-children'}>
      {nodes.map((node) => {
        if (node.kind === 'dir') {
          const isExpanded = !collapsedDirs.has(node.path)
          return (
            <li key={`dir:${node.path}`} className="file-tree-item">
              <button
                type="button"
                className="file-tree-dir-btn"
                aria-expanded={isExpanded}
                onClick={() => onToggleDir(node.path)}
              >
                <ChevronIcon open={isExpanded} />
                <FolderIcon />
                <code className="file-tree-dir-label">{node.label}/</code>
                <span className="file-tree-dir-count">{node.fileCount}</span>
              </button>
              {isExpanded && (
                <FileTreeNodes
                  nodes={node.children}
                  depth={depth + 1}
                  collapsedDirs={collapsedDirs}
                  fileStatuses={fileStatuses}
                  workspaceRoot={workspaceRoot}
                  locale={locale}
                  onToggleDir={onToggleDir}
                />
              )}
            </li>
          )
        }

        const status = fileStatuses?.[node.fullPath]
        return (
          <li key={`file:${node.fullPath}`} className="file-tree-item">
            <div className="file-tree-file-row" title={node.fullPath}>
              <FileIcon />
              <code className="file-tree-file-name">{node.name}</code>
              <span className="file-tree-file-meta">
                {status && (
                  <span className={`file-status-badge is-${status}`}>
                    {t(locale, STATUS_MESSAGE_KEYS[status])}
                  </span>
                )}
                <a
                  className="vscode-link file-tree-vscode-link"
                  href={buildUri(workspaceRoot, node.fullPath, 1)}
                >
                  {t(locale, 'snippet.openEditor', { editor: editorLabel })}
                </a>
              </span>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function ChangedFileTreeInner({
  title,
  countBadge,
  ariaLabel,
  files,
  fileStatuses,
  workspaceRoot,
  locale,
  defaultCollapsedThreshold = 8,
}: ChangedFileTreeProps) {
  const unmappedFiles = useMemo(
    () => files.filter((file) => fileStatuses?.[file] === 'unmapped'),
    [files, fileStatuses],
  )
  const [manualOnly, setManualOnly] = useState<boolean>(false)
  const visibleFiles = manualOnly ? unmappedFiles : files
  const tree = useMemo(() => buildFileTree(visibleFiles), [visibleFiles])
  const dirPaths = useMemo(() => collectDirectoryPaths(tree), [tree])

  const [isOpen, setIsOpen] = useState<boolean>(() => files.length <= defaultCollapsedThreshold)
  const [collapsedDirs, setCollapsedDirs] = useState<Set<string>>(() => new Set())

  const allDirsCollapsed = dirPaths.length > 0 && collapsedDirs.size >= dirPaths.length

  const handleToggleManualOnly = () => {
    const next = !manualOnly
    setManualOnly(next)
    if (next) {
      // Expand all folders so filtered manual-review files appear immediately.
      setCollapsedDirs(new Set())
    }
  }

  const handleToggleOpen = () => {
    const next = !isOpen
    setIsOpen(next)
    if (!next) {
      // Reset active filter when collapsing so the collapsed count always reflects all files.
      setManualOnly(false)
    }
  }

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

  return (
    <section className="file-tree-card" aria-label={ariaLabel ?? title}>
      <div className="file-tree-header">
        <div className="file-tree-heading">
          <strong className="file-tree-title">{title}</strong>
          {countBadge !== undefined && <span className="meta-chip">{countBadge}</span>}
        </div>
        <div className="file-tree-actions">
          {isOpen && unmappedFiles.length > 0 && (
            <button
              type="button"
              className={`file-tree-filter-btn ${manualOnly ? 'is-active' : ''}`}
              aria-pressed={manualOnly}
              onClick={handleToggleManualOnly}
            >
              {t(locale, 'impact.fileFilterManualOnly', { count: unmappedFiles.length })}
            </button>
          )}
          {isOpen && dirPaths.length > 0 && (
            <button type="button" className="file-tree-action-btn" onClick={handleToggleAllDirs}>
              {t(
                locale,
                allDirsCollapsed ? 'impact.fileExpandAllDirs' : 'impact.fileCollapseAllDirs',
              )}
            </button>
          )}
          <button
            type="button"
            className="file-tree-toggle-btn"
            aria-expanded={isOpen}
            onClick={handleToggleOpen}
          >
            <ChevronIcon open={isOpen} />
            <span>
              {isOpen
                ? t(locale, 'impact.fileCollapseList')
                : t(locale, 'impact.fileExpandList', { count: files.length })}
            </span>
          </button>
        </div>
      </div>

      {isOpen && manualOnly && (
        <p className="file-tree-desc">{t(locale, 'impact.unmappedWarningBody')}</p>
      )}

      {isOpen && (
        <FileTreeNodes
          nodes={tree}
          depth={0}
          collapsedDirs={collapsedDirs}
          fileStatuses={fileStatuses}
          workspaceRoot={workspaceRoot}
          locale={locale}
          onToggleDir={handleToggleDir}
        />
      )}
    </section>
  )
}

/**
 * Reusable hierarchical file tree card with status badges, VS Code links, and
 * card/folder expand-collapse toggles. Keyed by the sorted file list so IR refreshes
 * reset collapse state cleanly without effects.
 */
// @func FUNC-UI-0003
export function ChangedFileTree(props: ChangedFileTreeProps) {
  const listKey = props.files.join('\n')
  return <ChangedFileTreeInner key={listKey} {...props} />
}
