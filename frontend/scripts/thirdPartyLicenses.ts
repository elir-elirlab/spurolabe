import { existsSync, readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import type { Plugin } from 'vite'

export const ALLOWED_FRONTEND_LICENSES = new Set([
  'MIT',
  'ISC',
  'BSD-2-Clause',
  'BSD-3-Clause',
  'Apache-2.0',
  '0BSD',
  'MIT-0',
  'CC0-1.0',
  'Unlicense',
  'BlueOak-1.0.0',
])

const SECTION_SEPARATOR = '='.repeat(80)
const LICENSE_FILE_RE = /^(?:licen[sc]e|copying)(?:[._-].*)?$/i
const NOTICE_FILE_RE = /^notice(?:[._-].*)?$/i

interface PackageJsonMetadata {
  name?: string
  version?: string
  license?: string | { type?: string }
  homepage?: string
  repository?: string | { url?: string }
  dependencies?: Record<string, string>
}

interface CollectedLicenseEntry {
  name: string
  version: string
  license: string
  sourceUrl?: string
  licenseTexts: string[]
  noticeTexts: string[]
  notes: string[]
}

function normalizeNewlines(text: string): string {
  return text.replace(/\r\n?/g, '\n')
}

function tokenizeSpdx(expr: string): string[] {
  return expr.replace(/\(/g, ' ( ').replace(/\)/g, ' ) ').trim().split(/\s+/).filter(Boolean)
}

/**
 * Evaluate a simplified SPDX license expression containing parentheses,
 * OR (at least one branch allowed), and AND (all branches allowed).
 */
export function isAllowedFrontendLicense(expr: string): boolean {
  const tokens = tokenizeSpdx(expr)
  if (tokens.length === 0) return false

  let pos = 0

  function parsePrimary(): boolean {
    const token = tokens[pos]
    if (!token) return false
    if (token === '(') {
      pos += 1
      const value = parseOr()
      if (tokens[pos] !== ')') return false
      pos += 1
      return value
    }
    if (token === ')' || token === 'AND' || token === 'OR') {
      return false
    }
    pos += 1
    return ALLOWED_FRONTEND_LICENSES.has(token)
  }

  function parseAnd(): boolean {
    let result = parsePrimary()
    while (tokens[pos] === 'AND') {
      pos += 1
      const rhs = parsePrimary()
      result = result && rhs
    }
    return result
  }

  function parseOr(): boolean {
    let result = parseAnd()
    while (tokens[pos] === 'OR') {
      pos += 1
      const rhs = parseAnd()
      result = result || rhs
    }
    return result
  }

  const allowed = parseOr()
  return allowed && pos === tokens.length
}

function extractLicenseExpression(pkg: PackageJsonMetadata): string {
  if (typeof pkg.license === 'string') {
    return pkg.license.trim()
  }
  if (pkg.license && typeof pkg.license.type === 'string') {
    return pkg.license.type.trim()
  }
  return ''
}

function extractSourceUrl(pkg: PackageJsonMetadata): string | undefined {
  if (typeof pkg.repository === 'string' && pkg.repository.trim()) {
    return pkg.repository.trim()
  }
  if (
    typeof pkg.repository === 'object' &&
    pkg.repository !== null &&
    typeof pkg.repository.url === 'string' &&
    pkg.repository.url.trim()
  ) {
    return pkg.repository.url.trim()
  }
  if (typeof pkg.homepage === 'string' && pkg.homepage.trim()) {
    return pkg.homepage.trim()
  }
  return undefined
}

/**
 * Given a resolved Rollup/Rolldown module ID, return the enclosing npm package
 * root inside the deepest node_modules segment, or null if not from node_modules.
 */
function findPackageDirFromModuleId(moduleId: string): string | null {
  if (!moduleId || moduleId.startsWith('\0')) {
    return null
  }
  const cleanId = moduleId.split('?', 1)[0].split('#', 1)[0]
  const normalized = cleanId.replace(/\\/g, '/')
  const marker = '/node_modules/'
  const markerIndex = normalized.lastIndexOf(marker)
  if (markerIndex === -1) {
    return null
  }

  const afterNodeModules = normalized.slice(markerIndex + marker.length)
  const segments = afterNodeModules.split('/').filter(Boolean)
  if (segments.length === 0) {
    return null
  }

  const packageSegments = segments[0].startsWith('@') ? segments.slice(0, 2) : segments.slice(0, 1)
  if (
    packageSegments.length === 0 ||
    (packageSegments[0].startsWith('@') && packageSegments.length < 2)
  ) {
    return null
  }

  const pkgDir = normalized.slice(0, markerIndex + marker.length) + packageSegments.join('/')
  const pkgJsonPath = path.join(pkgDir, 'package.json')
  return existsSync(pkgJsonPath) ? pkgDir : null
}

function readMatchingFiles(dir: string, pattern: RegExp): string[] {
  const entries = readdirSync(dir, { withFileTypes: true })
  const matched = entries
    .filter((entry) => entry.isFile() && pattern.test(entry.name))
    .map((entry) => entry.name)
    .sort((a, b) => a.localeCompare(b))

  return matched.map((name) =>
    normalizeNewlines(readFileSync(path.join(dir, name), 'utf-8')).trim(),
  )
}

function resolveReactFallbackLicense(pkgDir: string): string | null {
  const siblingReactLicense = path.join(path.dirname(pkgDir), 'react', 'LICENSE')
  if (existsSync(siblingReactLicense)) {
    return normalizeNewlines(readFileSync(siblingReactLicense, 'utf-8')).trim()
  }
  const scriptDir = path.dirname(fileURLToPath(import.meta.url))
  const defaultReactLicense = path.resolve(scriptDir, '../node_modules/react/LICENSE')
  if (existsSync(defaultReactLicense)) {
    return normalizeNewlines(readFileSync(defaultReactLicense, 'utf-8')).trim()
  }
  return null
}

function collectPackageLicense(pkgDir: string): CollectedLicenseEntry {
  const pkgJsonPath = path.join(pkgDir, 'package.json')
  const pkg = JSON.parse(readFileSync(pkgJsonPath, 'utf-8')) as PackageJsonMetadata
  const name = pkg.name?.trim() || path.basename(pkgDir)
  const version = pkg.version?.trim() || 'unknown'
  const license = extractLicenseExpression(pkg)

  if (!license || !isAllowedFrontendLicense(license)) {
    throw new Error(
      `Disallowed or missing license "${license || '(none)'}" for bundled package ${name}@${version} (${pkgDir}).`,
    )
  }

  const licenseTexts = readMatchingFiles(pkgDir, LICENSE_FILE_RE)
  const noticeTexts = readMatchingFiles(pkgDir, NOTICE_FILE_RE)
  const notes: string[] = []

  if (licenseTexts.length === 0) {
    // react-compiler-runtime@1.0.0 omits a standalone LICENSE file from its npm tarball
    // while declaring MIT in package.json; pull the matching MIT text from react (same monorepo).
    if (name === 'react-compiler-runtime' && license === 'MIT') {
      const fallback = resolveReactFallbackLicense(pkgDir)
      if (!fallback) {
        throw new Error(
          `Missing LICENSE file for ${name}@${version} and fallback node_modules/react/LICENSE was not found.`,
        )
      }
      licenseTexts.push(fallback)
      notes.push(
        'License text inherited from facebook/react monorepo (node_modules/react/LICENSE).',
      )
    } else {
      throw new Error(
        `Missing LICENSE/LICENCE/COPYING file for bundled package ${name}@${version} (${pkgDir}).`,
      )
    }
  }

  return {
    name,
    version,
    license,
    sourceUrl: extractSourceUrl(pkg),
    licenseTexts,
    noticeTexts,
    notes,
  }
}

function formatThirdPartyLicenses(entries: CollectedLicenseEntry[]): string {
  const sorted = [...entries].sort((a, b) => {
    const keyA = `${a.name}@${a.version}`
    const keyB = `${b.name}@${b.version}`
    return keyA < keyB ? -1 : keyA > keyB ? 1 : 0
  })

  const lines: string[] = [
    'Spurolabe — Third-Party Software Licenses',
    '',
    'This file lists the copyright notices, license texts, and any NOTICE files',
    'for the third-party npm packages bundled into the Spurolabe dashboard.',
    `Total bundled packages: ${sorted.length}`,
  ]

  for (const entry of sorted) {
    lines.push('', SECTION_SEPARATOR)
    lines.push(`Package: ${entry.name}`)
    lines.push(`Version: ${entry.version}`)
    lines.push(`License: ${entry.license}`)
    if (entry.sourceUrl) {
      lines.push(`Repository: ${entry.sourceUrl}`)
    }
    for (const note of entry.notes) {
      lines.push(`Note: ${note}`)
    }
    for (const licenseText of entry.licenseTexts) {
      lines.push('', licenseText)
    }
    if (entry.noticeTexts.length > 0) {
      lines.push('', 'NOTICE:')
      for (const noticeText of entry.noticeTexts) {
        lines.push('', noticeText)
      }
    }
  }

  lines.push('')
  return lines.join('\n')
}

function escapeForHtmlComment(text: string): string {
  return normalizeNewlines(text)
    .replace(/<!--/g, '<!- -')
    .replace(/-->/g, '- ->')
    .replace(/--/g, '- -')
}

/**
 * Resolve a dependency package directory by walking upward through parent
 * node_modules folders, matching Node's package resolution algorithm.
 */
function resolveDependencyDir(fromPkgDir: string, depName: string): string | null {
  let current = path.resolve(fromPkgDir)
  while (true) {
    const candidate = path.join(current, 'node_modules', depName)
    if (existsSync(path.join(candidate, 'package.json'))) {
      return candidate
    }
    const parent = path.dirname(current)
    if (parent === current) {
      return null
    }
    current = parent
  }
}

/**
 * Expand discovered package directories with transitive runtime `dependencies`
 * so pre-bundled sub-dependencies (e.g. @dagrejs/graphlib inside @dagrejs/dagre)
 * are not missed when their modules do not appear individually in getModuleIds().
 */
function expandWithRuntimeDependencies(initialDirs: Set<string>): Set<string> {
  const visited = new Set<string>()
  const queue = [...initialDirs].map((dir) => path.resolve(dir))

  while (queue.length > 0) {
    const pkgDir = queue.shift()!
    if (visited.has(pkgDir)) {
      continue
    }
    visited.add(pkgDir)

    const pkgJsonPath = path.join(pkgDir, 'package.json')
    if (!existsSync(pkgJsonPath)) {
      continue
    }
    const pkg = JSON.parse(readFileSync(pkgJsonPath, 'utf-8')) as PackageJsonMetadata
    if (!pkg.dependencies) {
      continue
    }
    for (const depName of Object.keys(pkg.dependencies)) {
      // Type-only packages (@types/*, csstype) contain no runtime code and are never bundled.
      if (depName.startsWith('@types/') || depName === 'csstype') {
        continue
      }
      const depDir = resolveDependencyDir(pkgDir, depName)
      if (depDir && !visited.has(depDir)) {
        queue.push(depDir)
      }
    }
  }

  return visited
}

/**
 * Vite plugin that collects license and NOTICE texts from actually bundled
 * node_modules packages and emits them for static delivery or inline snapshots.
 */
export function thirdPartyLicensesPlugin(options: { mode: 'static' | 'snapshot' }): Plugin {
  const banner =
    options.mode === 'static'
      ? '/*! For third-party license information please see ../THIRD_PARTY_LICENSES.txt */\n'
      : '/*! For third-party license information please see the THIRD-PARTY LICENSES comment block in this HTML file. */\n'

  return {
    name: 'spurolabe-third-party-licenses',
    // Run after vite-plugin-singlefile (which also sets enforce: 'post') so inline
    // <script> tags are already populated before we insert banners and license comments.
    enforce: 'post',
    generateBundle: {
      order: 'post',
      handler(_outputOptions, bundle) {
        const directDirs = new Set<string>()
        for (const moduleId of this.getModuleIds()) {
          const pkgDir = findPackageDirFromModuleId(moduleId)
          if (pkgDir) {
            directDirs.add(pkgDir)
          }
        }

        const packageDirs = expandWithRuntimeDependencies(directDirs)
        if (packageDirs.size === 0) {
          throw new Error(
            'Expected bundled node_modules dependencies for third-party license collection, but found 0 packages.',
          )
        }

        const entries = [...packageDirs].map((pkgDir) => collectPackageLicense(pkgDir))
        const formattedText = formatThirdPartyLicenses(entries)

        if (options.mode === 'static') {
          this.emitFile({
            type: 'asset',
            fileName: 'THIRD_PARTY_LICENSES.txt',
            source: formattedText,
          })
          // Prepend after minification so Rolldown does not strip the legal reference comment.
          for (const outputItem of Object.values(bundle)) {
            if (outputItem.type === 'chunk') {
              outputItem.code = banner + outputItem.code
            }
          }
          return
        }

        const htmlAsset = bundle['index.html']
        if (!htmlAsset || htmlAsset.type !== 'asset') {
          throw new Error(
            'Snapshot build did not produce index.html asset before third-party license injection.',
          )
        }

        const rawHtml =
          typeof htmlAsset.source === 'string'
            ? htmlAsset.source
            : new TextDecoder('utf-8').decode(htmlAsset.source)
        const withInlineBanner = rawHtml.replace(
          /(<script\b(?![^>]*\bsrc=)[^>]*\btype=["']module["'][^>]*>)/i,
          `$1${banner}`,
        )
        if (withInlineBanner === rawHtml) {
          throw new Error(
            'Snapshot build did not contain an inlined module <script> tag for third-party license banner.',
          )
        }
        const safeCommentBody = escapeForHtmlComment(formattedText)
        const commentBlock = `\n<!--\nTHIRD-PARTY LICENSES\n\n${safeCommentBody}-->\n`

        const closingTagIndex = withInlineBanner.lastIndexOf('</html>')
        htmlAsset.source =
          closingTagIndex === -1
            ? withInlineBanner + commentBlock
            : `${withInlineBanner.slice(0, closingTagIndex)}${commentBlock}${withInlineBanner.slice(closingTagIndex)}`
      },
    },
  }
}
