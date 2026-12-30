/**
 * Pure hierarchical file-tree builder with single-child directory compaction
 * (matching GitHub PR "Files changed" tree presentation).
 */

export interface FileTreeDirNode {
  kind: 'dir'
  path: string
  label: string
  children: FileTreeNode[]
  fileCount: number
}

export interface FileTreeFileNode {
  kind: 'file'
  fullPath: string
  name: string
}

export type FileTreeNode = FileTreeDirNode | FileTreeFileNode

interface MutableDirNode {
  name: string
  path: string
  dirs: Map<string, MutableDirNode>
  files: Map<string, string>
}

function normalizeTreePath(raw: string): string {
  return raw
    .replace(/\\/g, '/')
    .replace(/^(\.\/)+/, '')
    .replace(/^\/+/, '')
    .trim()
}

function finalizeDirNode(node: MutableDirNode): FileTreeDirNode {
  // Compact single-child directory chains (e.g. src -> spurolabe -> model becomes src/spurolabe/model).
  let current = node
  let label = node.name
  while (current.dirs.size === 1 && current.files.size === 0) {
    const onlyChild = current.dirs.values().next().value as MutableDirNode
    label = `${label}/${onlyChild.name}`
    current = onlyChild
  }

  const childDirs = Array.from(current.dirs.values())
    .map(finalizeDirNode)
    .sort((a, b) => a.label.localeCompare(b.label, 'en'))
  const childFiles: FileTreeFileNode[] = Array.from(current.files.entries())
    .map(([name, fullPath]) => ({ kind: 'file' as const, fullPath, name }))
    .sort((a, b) => a.name.localeCompare(b.name, 'en'))

  const children: FileTreeNode[] = [...childDirs, ...childFiles]
  const fileCount = childFiles.length + childDirs.reduce((sum, dir) => sum + dir.fileCount, 0)

  return {
    kind: 'dir',
    path: current.path,
    label,
    children,
    fileCount,
  }
}

/**
 * Convert a flat list of relative file paths into a sorted, compacted directory tree.
 */
// @func FUNC-UI-0003
export function buildFileTree(paths: string[]): FileTreeNode[] {
  const root: MutableDirNode = {
    name: '',
    path: '',
    dirs: new Map(),
    files: new Map(),
  }

  const seen = new Set<string>()
  for (const raw of paths) {
    const normalized = normalizeTreePath(raw)
    if (!normalized || seen.has(normalized)) {
      continue
    }
    seen.add(normalized)

    const segments = normalized.split('/').filter(Boolean)
    if (segments.length === 0) {
      continue
    }

    let current = root
    for (let idx = 0; idx < segments.length - 1; idx += 1) {
      const seg = segments[idx]
      const segPath = current.path ? `${current.path}/${seg}` : seg
      let childDir = current.dirs.get(seg)
      if (!childDir) {
        childDir = { name: seg, path: segPath, dirs: new Map(), files: new Map() }
        current.dirs.set(seg, childDir)
      }
      current = childDir
    }

    const fileName = segments[segments.length - 1]
    current.files.set(fileName, normalized)
  }

  const topDirs = Array.from(root.dirs.values())
    .map(finalizeDirNode)
    .sort((a, b) => a.label.localeCompare(b.label, 'en'))
  const topFiles: FileTreeFileNode[] = Array.from(root.files.entries())
    .map(([name, fullPath]) => ({ kind: 'file' as const, fullPath, name }))
    .sort((a, b) => a.name.localeCompare(b.name, 'en'))

  return [...topDirs, ...topFiles]
}

/**
 * Collect every compacted directory path inside a built file tree.
 */
export function collectDirectoryPaths(nodes: FileTreeNode[]): string[] {
  const result: string[] = []
  for (const node of nodes) {
    if (node.kind === 'dir') {
      result.push(node.path)
      result.push(...collectDirectoryPaths(node.children))
    }
  }
  return result
}
