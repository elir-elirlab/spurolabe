import { describe, expect, it } from 'vitest'
import { buildFileTree, collectDirectoryPaths } from './fileTree'

describe('buildFileTree', () => {
  // @req REQ-UI-0002
  it('compacts single-child directory chains and sorts directories before files', () => {
    const tree = buildFileTree([
      'frontend/src/components/ComponentNode.tsx',
      'frontend/src/components/SystemOverviewView.tsx',
      'frontend/src/index.css',
      'README.md',
    ])

    expect(tree).toEqual([
      {
        kind: 'dir',
        path: 'frontend/src',
        label: 'frontend/src',
        fileCount: 3,
        children: [
          {
            kind: 'dir',
            path: 'frontend/src/components',
            label: 'components',
            fileCount: 2,
            children: [
              {
                kind: 'file',
                fullPath: 'frontend/src/components/ComponentNode.tsx',
                name: 'ComponentNode.tsx',
              },
              {
                kind: 'file',
                fullPath: 'frontend/src/components/SystemOverviewView.tsx',
                name: 'SystemOverviewView.tsx',
              },
            ],
          },
          {
            kind: 'file',
            fullPath: 'frontend/src/index.css',
            name: 'index.css',
          },
        ],
      },
      {
        kind: 'file',
        fullPath: 'README.md',
        name: 'README.md',
      },
    ])

    expect(collectDirectoryPaths(tree)).toEqual(['frontend/src', 'frontend/src/components'])
  })

  // @req REQ-UI-0002
  it('normalizes backslashes, leading slashes, dot-slashes, and deduplicates entries', () => {
    const tree = buildFileTree([
      './src\\spurolabe\\cli.py',
      '/src/spurolabe/cli.py',
      'src/spurolabe/__init__.py',
      '',
    ])

    expect(tree).toEqual([
      {
        kind: 'dir',
        path: 'src/spurolabe',
        label: 'src/spurolabe',
        fileCount: 2,
        children: [
          {
            kind: 'file',
            fullPath: 'src/spurolabe/__init__.py',
            name: '__init__.py',
          },
          {
            kind: 'file',
            fullPath: 'src/spurolabe/cli.py',
            name: 'cli.py',
          },
        ],
      },
    ])
  })
})
