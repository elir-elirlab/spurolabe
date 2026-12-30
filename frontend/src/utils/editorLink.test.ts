import { beforeEach, describe, expect, it } from 'vitest'
import {
  buildEditorUri,
  DEFAULT_EDITOR_LINK_CONFIG,
  detectInitialEditorLinkConfig,
  EDITOR_LINK_STORAGE_KEY,
  EDITOR_PRESETS,
  isExplicitUriPrefix,
  isWslRemoteActiveForRoot,
  persistEditorLinkConfig,
} from './editorLink'

describe('editorLink utilities', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  // @req REQ-UI-0001
  it('builds local URIs for macOS, Linux, and Windows native paths across all 6 editors', () => {
    for (const preset of EDITOR_PRESETS) {
      const cfg = { editor: preset.id, remoteMode: 'auto' as const, wslDistro: '' }
      expect(buildEditorUri('/Users/me/app', 'src/api.py', 42, cfg, null)).toBe(
        `${preset.scheme}://file/Users/me/app/src/api.py:42`,
      )
      expect(buildEditorUri('/home/me/app', 'src/api.py', 10, cfg, null)).toBe(
        `${preset.scheme}://file/home/me/app/src/api.py:10`,
      )
      expect(buildEditorUri('C:\\dev\\app\\', 'src\\api.py', 9, cfg, null)).toBe(
        `${preset.scheme}://file/C:/dev/app/src/api.py:9`,
      )
    }
  })

  // @req REQ-UI-0001
  it('builds WSL2 remote URIs automatically from detected distro and respects manual override', () => {
    expect(
      buildEditorUri('/home/me/app', 'src/api.py', 12, DEFAULT_EDITOR_LINK_CONFIG, 'Ubuntu-24.04'),
    ).toBe('vscode://vscode-remote/wsl+Ubuntu-24.04/home/me/app/src/api.py:12')

    // WSL2 /mnt/c paths stay POSIX inside WSL and receive wsl+ prefix when WSL mode is active.
    expect(
      buildEditorUri(
        '/mnt/c/dev/app',
        'src/api.py',
        5,
        { editor: 'cursor', remoteMode: 'auto', wslDistro: '' },
        'Ubuntu',
      ),
    ).toBe('cursor://vscode-remote/wsl+Ubuntu/mnt/c/dev/app/src/api.py:5')

    // Explicit WSL2 mode uses manual distro even without backend auto-detection.
    expect(
      buildEditorUri(
        '/home/me/app',
        'src/api.py',
        7,
        { editor: 'antigravity', remoteMode: 'wsl', wslDistro: 'Debian' },
        null,
      ),
    ).toBe('antigravity://vscode-remote/wsl+Debian/home/me/app/src/api.py:7')

    // Explicit Local mode forces file:// even when running under WSL2.
    expect(
      buildEditorUri(
        '/home/me/app',
        'src/api.py',
        7,
        { editor: 'vscode', remoteMode: 'local', wslDistro: 'Ubuntu' },
        'Ubuntu',
      ),
    ).toBe('vscode://file/home/me/app/src/api.py:7')

    // Zed does not support vscode-remote WSL URIs and falls back to file://.
    expect(
      buildEditorUri(
        '/home/me/app',
        'src/api.py',
        7,
        { editor: 'zed', remoteMode: 'wsl', wslDistro: 'Ubuntu' },
        'Ubuntu',
      ),
    ).toBe('zed://file/home/me/app/src/api.py:7')
    expect(
      isWslRemoteActiveForRoot(
        '/home/me/app',
        { editor: 'zed', remoteMode: 'wsl', wslDistro: 'Ubuntu' },
        'Ubuntu',
      ),
    ).toBe(false)
  })

  // @req REQ-UI-0001
  it('never applies WSL2 remote prefix to native Windows drive paths', () => {
    const wslCfg = { editor: 'vscode' as const, remoteMode: 'wsl' as const, wslDistro: 'Ubuntu' }
    expect(buildEditorUri('C:\\dev\\app', 'src\\api.py', 3, wslCfg, 'Ubuntu')).toBe(
      'vscode://file/C:/dev/app/src/api.py:3',
    )
    expect(isWslRemoteActiveForRoot('C:\\dev\\app', wslCfg, 'Ubuntu')).toBe(false)
  })

  // @req REQ-UI-0001
  it('encodes spaces, non-ASCII characters, # and ? per segment while keeping drive colon', () => {
    expect(
      buildEditorUri(
        'C:\\Users\\山田\\My App',
        'docs/設計 #1/test?.py',
        15,
        DEFAULT_EDITOR_LINK_CONFIG,
      ),
    ).toBe(
      `vscode://file/C:/Users/${encodeURIComponent('山田')}/${encodeURIComponent('My App')}/docs/${encodeURIComponent('設計 #1')}/${encodeURIComponent('test?.py')}:15`,
    )
  })

  // @req REQ-UI-0001
  it('passes through safe explicit URI prefixes and blocks dangerous schemes', () => {
    const sshRoot = 'vscode://vscode-remote/ssh-remote+box/srv/app/'
    expect(isExplicitUriPrefix(sshRoot)).toBe(true)
    expect(
      buildEditorUri(sshRoot, 'src/main.py', 22, {
        editor: 'cursor',
        remoteMode: 'wsl',
        wslDistro: 'Ubuntu',
      }),
    ).toBe('vscode://vscode-remote/ssh-remote+box/srv/app/src/main.py:22')

    for (const badRoot of ['javascript://alert(1)', 'data://text/html,foo', 'vbscript://msgbox']) {
      expect(isExplicitUriPrefix(badRoot)).toBe(false)
      expect(buildEditorUri(badRoot, 'src/api.py', 4, DEFAULT_EDITOR_LINK_CONFIG)).toBe(
        'vscode://file/src/api.py:4',
      )
    }
  })

  // @req REQ-UI-0001
  it('persists valid preferences in localStorage and safely recovers from invalid JSON', () => {
    const custom = {
      editor: 'cursor' as const,
      remoteMode: 'wsl' as const,
      wslDistro: 'Ubuntu-24.04',
    }
    persistEditorLinkConfig(custom)
    expect(detectInitialEditorLinkConfig()).toEqual(custom)

    window.localStorage.setItem(EDITOR_LINK_STORAGE_KEY, '{invalid-json')
    expect(detectInitialEditorLinkConfig()).toEqual(DEFAULT_EDITOR_LINK_CONFIG)

    window.localStorage.setItem(
      EDITOR_LINK_STORAGE_KEY,
      JSON.stringify({ editor: 'unknown', remoteMode: 'ssh', wslDistro: 123 }),
    )
    expect(detectInitialEditorLinkConfig()).toEqual(DEFAULT_EDITOR_LINK_CONFIG)
  })
})
