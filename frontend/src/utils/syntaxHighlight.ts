import hljs from 'highlight.js/lib/core'
import type { LanguageFn } from 'highlight.js'
import bash from 'highlight.js/lib/languages/bash'
import c from 'highlight.js/lib/languages/c'
import cpp from 'highlight.js/lib/languages/cpp'
import csharp from 'highlight.js/lib/languages/csharp'
import css from 'highlight.js/lib/languages/css'
import go from 'highlight.js/lib/languages/go'
import ini from 'highlight.js/lib/languages/ini'
import java from 'highlight.js/lib/languages/java'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import kotlin from 'highlight.js/lib/languages/kotlin'
import php from 'highlight.js/lib/languages/php'
import python from 'highlight.js/lib/languages/python'
import ruby from 'highlight.js/lib/languages/ruby'
import rust from 'highlight.js/lib/languages/rust'
import sql from 'highlight.js/lib/languages/sql'
import swift from 'highlight.js/lib/languages/swift'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'
import yaml from 'highlight.js/lib/languages/yaml'
import { createElement, type ReactNode } from 'react'

/** Skip highlighting above this threshold to keep Inspector rendering responsive. */
export const MAX_HIGHLIGHT_CHARS = 50_000

const sysmlLanguage: LanguageFn = (hljsInstance) => ({
  name: 'SysML v2',
  aliases: ['sysmlv2', 'kerml'],
  keywords: {
    keyword:
      'package import private public protected part def port item attribute action perform state exhibit transition entry first then accept if else decide merge fork join flow of from to start done connect requirement subject require constraint satisfy by allocate verify verification analysis objective return use case in out inout doc comment about ref redefines subsets specializes abstract enum struct calc view viewpoint metadata filter',
    built_in:
      'Boolean Integer Real String Natural Positive ScalarValues VerificationCases VerdictKind',
    literal: 'true false null',
  },
  contains: [
    hljsInstance.C_LINE_COMMENT_MODE,
    hljsInstance.COMMENT('/\\*', '\\*/', {
      contains: [{ className: 'doctag', begin: /@attach\b|\[INFERRED(?::[^\]]*)?\]/ }],
    }),
    // Short-name immutable usage IDs such as <'REQ-CLI-0001'> or <'FUNC-UI-0001'>.
    { className: 'meta', begin: /<'[^'\n]+'>/ },
    // Unrestricted single-quoted element names (e.g. Japanese identifiers).
    { className: 'title', begin: /'[^'\n]+'/ },
    hljsInstance.QUOTE_STRING_MODE,
    hljsInstance.C_NUMBER_MODE,
  ],
})

const STANDARD_LANGUAGES: Array<[string, LanguageFn]> = [
  ['python', python],
  ['typescript', typescript],
  ['javascript', javascript],
  ['rust', rust],
  ['go', go],
  ['java', java],
  ['kotlin', kotlin],
  ['ruby', ruby],
  ['csharp', csharp],
  ['c', c],
  ['cpp', cpp],
  ['swift', swift],
  ['php', php],
  ['sql', sql],
  ['json', json],
  ['yaml', yaml],
  ['ini', ini],
  ['bash', bash],
  ['xml', xml],
  ['css', css],
]

for (const [name, definition] of STANDARD_LANGUAGES) {
  hljs.registerLanguage(name, definition)
}
hljs.registerLanguage('sysml', sysmlLanguage)

const EXTENSION_TO_LANGUAGE: Record<string, string> = {
  '.py': 'python',
  '.pyi': 'python',
  '.pyw': 'python',
  '.ts': 'typescript',
  '.tsx': 'typescript',
  '.mts': 'typescript',
  '.cts': 'typescript',
  '.js': 'javascript',
  '.jsx': 'javascript',
  '.mjs': 'javascript',
  '.cjs': 'javascript',
  '.rs': 'rust',
  '.go': 'go',
  '.java': 'java',
  '.kt': 'kotlin',
  '.kts': 'kotlin',
  '.rb': 'ruby',
  '.cs': 'csharp',
  '.c': 'c',
  '.h': 'c',
  '.cpp': 'cpp',
  '.cc': 'cpp',
  '.cxx': 'cpp',
  '.hpp': 'cpp',
  '.hh': 'cpp',
  '.hxx': 'cpp',
  '.swift': 'swift',
  '.php': 'php',
  '.sql': 'sql',
  '.json': 'json',
  '.jsonc': 'json',
  '.yml': 'yaml',
  '.yaml': 'yaml',
  '.toml': 'ini',
  '.ini': 'ini',
  '.cfg': 'ini',
  '.conf': 'ini',
  '.sh': 'bash',
  '.bash': 'bash',
  '.zsh': 'bash',
  '.xml': 'xml',
  '.html': 'xml',
  '.htm': 'xml',
  '.svg': 'xml',
  '.xhtml': 'xml',
  '.css': 'css',
  '.scss': 'css',
  '.sysml': 'sysml',
  '.kerml': 'sysml',
}

const LANGUAGE_ALIASES: Record<string, string> = {
  py: 'python',
  ts: 'typescript',
  tsx: 'typescript',
  js: 'javascript',
  jsx: 'javascript',
  mjs: 'javascript',
  cjs: 'javascript',
  rs: 'rust',
  golang: 'go',
  kt: 'kotlin',
  kts: 'kotlin',
  rb: 'ruby',
  cs: 'csharp',
  'c#': 'csharp',
  'c++': 'cpp',
  cxx: 'cpp',
  cc: 'cpp',
  hpp: 'cpp',
  yml: 'yaml',
  toml: 'ini',
  cfg: 'ini',
  conf: 'ini',
  sh: 'bash',
  shell: 'bash',
  zsh: 'bash',
  html: 'xml',
  htm: 'xml',
  svg: 'xml',
  xhtml: 'xml',
  scss: 'css',
  sysml: 'sysml',
  sysmlv2: 'sysml',
  kerml: 'sysml',
  jsonc: 'json',
}

const HTML_TOKEN_RE = /<span class="([^"]*)">|<\/span>|([^<]+|<)/g
const HTML_ENTITY_RE = /&(?:#x27|#39|quot|gt|lt|amp);/g
const SAFE_CLASS_TOKEN_RE = /^[a-z0-9_-]+$/i

const ENTITY_MAP: Record<string, string> = {
  '&amp;': '&',
  '&lt;': '<',
  '&gt;': '>',
  '&quot;': '"',
  '&#39;': "'",
  '&#x27;': "'",
}

function decodeHtmlEntities(text: string): string {
  // Single-pass decoding ensures sequences like "&amp;lt;" remain literal "&lt;".
  return text.replace(HTML_ENTITY_RE, (entity) => ENTITY_MAP[entity] ?? entity)
}

/**
 * Resolve a registered highlight.js language name from a file path extension.
 */
// @func FUNC-UI-0001
export function detectLanguageFromPath(filePath: string | null | undefined): string | null {
  if (!filePath) {
    return null
  }
  const cleanPath = filePath.split('?', 1)[0].split('#', 1)[0]
  const slashIdx = Math.max(cleanPath.lastIndexOf('/'), cleanPath.lastIndexOf('\\'))
  const baseName = slashIdx === -1 ? cleanPath : cleanPath.slice(slashIdx + 1)
  const dotIdx = baseName.lastIndexOf('.')
  if (dotIdx <= 0) {
    return null
  }
  const ext = baseName.slice(dotIdx).toLowerCase()
  return EXTENSION_TO_LANGUAGE[ext] ?? null
}

/**
 * Normalize a Markdown fence or explicit language hint to a registered language name.
 */
// @func FUNC-UI-0001
export function normalizeLanguageHint(hint: string | null | undefined): string | null {
  if (!hint) {
    return null
  }
  const normalized = hint.trim().toLowerCase()
  if (!normalized) {
    return null
  }
  const mapped = LANGUAGE_ALIASES[normalized] ?? normalized
  return hljs.getLanguage(mapped) ? mapped : null
}

/**
 * Convert highlight.js HTML span output into pure React elements without dangerouslySetInnerHTML.
 */
// @func FUNC-UI-0001
export function hljsHtmlToReactNodes(html: string): ReactNode[] {
  interface StackFrame {
    className: string
    children: ReactNode[]
    key: string
  }

  const rootChildren: ReactNode[] = []
  const stack: StackFrame[] = []
  let keyCounter = 0

  const appendNode = (node: ReactNode) => {
    if (stack.length > 0) {
      stack[stack.length - 1].children.push(node)
    } else {
      rootChildren.push(node)
    }
  }

  const tokenRe = new RegExp(HTML_TOKEN_RE.source, 'g')
  let match: RegExpExecArray | null
  while ((match = tokenRe.exec(html)) !== null) {
    const token = match[0]
    if (match[1] !== undefined) {
      const safeClasses = match[1]
        .split(/\s+/)
        .filter((cls) => cls.length > 0 && SAFE_CLASS_TOKEN_RE.test(cls))
        .join(' ')
      stack.push({
        className: safeClasses,
        children: [],
        key: `hl-${keyCounter++}`,
      })
    } else if (token === '</span>') {
      const frame = stack.pop()
      if (frame) {
        appendNode(
          createElement(
            'span',
            frame.className ? { key: frame.key, className: frame.className } : { key: frame.key },
            ...frame.children,
          ),
        )
      }
    } else {
      appendNode(decodeHtmlEntities(token))
    }
  }

  // Close any unclosed frames defensively to preserve all emitted text.
  while (stack.length > 0) {
    const frame = stack.pop()!
    appendNode(
      createElement(
        'span',
        frame.className ? { key: frame.key, className: frame.className } : { key: frame.key },
        ...frame.children,
      ),
    )
  }

  return rootChildren
}

/**
 * Highlight code into safe React elements, falling back to plain text when unsupported or oversized.
 */
// @func FUNC-UI-0001
export function highlightCodeToReact(
  code: string,
  language: string | null,
): { nodes: ReactNode[]; language: string | null } {
  if (!code || !language || code.length > MAX_HIGHLIGHT_CHARS || !hljs.getLanguage(language)) {
    return { nodes: [code], language: null }
  }

  try {
    const result = hljs.highlight(code, { language, ignoreIllegals: true })
    return { nodes: hljsHtmlToReactNodes(result.value), language }
  } catch {
    return { nodes: [code], language: null }
  }
}
