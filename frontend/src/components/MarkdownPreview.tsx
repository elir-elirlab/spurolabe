import { Fragment, type ReactNode } from 'react'
import { HighlightedCode } from './HighlightedCode'

interface MarkdownPreviewProps {
  content: string
}

const HEADING_RE = /^(#{1,6})\s+(.+?)\s*#*$/
const FENCE_RE = /^\s*(```|~~~)\s*([^\s`~]*)\s*$/
const HR_RE = /^\s*(?:-\s*){3,}$|^\s*(?:\*\s*){3,}$|^\s*(?:_\s*){3,}$/
const UNORDERED_RE = /^\s*[-*+]\s+(.*)$/
const ORDERED_RE = /^\s*\d+[.)]\s+(.*)$/
const TASK_RE = /^\[( |x|X)\]\s+(.*)$/
const BLOCKQUOTE_RE = /^\s*>\s?(.*)$/
const TABLE_SEP_RE = /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/

const INLINE_TOKEN_RE = /(`[^`]+`|\*\*[^*]+\*\*|~~[^~]+~~|\*[^*\n]+\*|\[[^\]]+\]\([^)\s]+\))/g

function sanitizeUrl(rawUrl: string): string | null {
  const trimmed = rawUrl.trim()
  if (!trimmed) {
    return null
  }
  try {
    const parsed = new URL(trimmed)
    if (
      parsed.protocol === 'http:' ||
      parsed.protocol === 'https:' ||
      parsed.protocol === 'mailto:'
    ) {
      return parsed.href
    }
    return null
  } catch {
    // Disallow relative/scheme-less URLs or unsafe schemes (e.g. javascript:, data:).
    return null
  }
}

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = []
  let lastIndex = 0
  let tokenIndex = 0

  // Use a local regex instance so recursive calls (e.g. bold/italic nesting) never reset outer lastIndex.
  const tokenRe = new RegExp(INLINE_TOKEN_RE.source, 'g')
  let match: RegExpExecArray | null
  while ((match = tokenRe.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index))
    }

    const token = match[0]
    const key = `${keyPrefix}-${tokenIndex++}`

    if (token.startsWith('`') && token.endsWith('`')) {
      nodes.push(
        <code key={key} className="md-inline-code">
          {token.slice(1, -1)}
        </code>,
      )
    } else if (token.startsWith('**') && token.endsWith('**')) {
      nodes.push(<strong key={key}>{renderInline(token.slice(2, -2), key)}</strong>)
    } else if (token.startsWith('~~') && token.endsWith('~~')) {
      nodes.push(<del key={key}>{renderInline(token.slice(2, -2), key)}</del>)
    } else if (token.startsWith('*') && token.endsWith('*')) {
      nodes.push(<em key={key}>{renderInline(token.slice(1, -1), key)}</em>)
    } else if (token.startsWith('[')) {
      const linkMatch = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(token)
      if (linkMatch) {
        const safeHref = sanitizeUrl(linkMatch[2])
        if (safeHref) {
          nodes.push(
            <a
              key={key}
              className="md-link"
              href={safeHref}
              target="_blank"
              rel="noopener noreferrer"
            >
              {linkMatch[1]}
            </a>,
          )
        } else {
          // Render disallowed URL schemes strictly as inert text to prevent XSS.
          nodes.push(linkMatch[1])
        }
      } else {
        nodes.push(token)
      }
    } else {
      nodes.push(token)
    }

    lastIndex = match.index + token.length
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex))
  }
  return nodes
}

function splitTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '')
  return trimmed.split('|').map((cell) => cell.trim())
}

function isBlockStart(lines: string[], idx: number): boolean {
  const line = lines[idx]
  if (!line.trim()) {
    return true
  }
  if (
    HEADING_RE.test(line) ||
    FENCE_RE.test(line) ||
    HR_RE.test(line) ||
    BLOCKQUOTE_RE.test(line) ||
    UNORDERED_RE.test(line) ||
    ORDERED_RE.test(line)
  ) {
    return true
  }
  if (line.includes('|') && idx + 1 < lines.length && TABLE_SEP_RE.test(lines[idx + 1])) {
    return true
  }
  return false
}

function renderHeading(level: number, text: string, key: string): ReactNode {
  const content = renderInline(text, key)
  switch (level) {
    case 1:
      return <h1 key={key}>{content}</h1>
    case 2:
      return <h2 key={key}>{content}</h2>
    case 3:
      return <h3 key={key}>{content}</h3>
    case 4:
      return <h4 key={key}>{content}</h4>
    case 5:
      return <h5 key={key}>{content}</h5>
    default:
      return <h6 key={key}>{content}</h6>
  }
}

/**
 * XSS-safe Markdown renderer built strictly from React elements
 * (never uses dangerouslySetInnerHTML). Supports headings, paragraphs, syntax-highlighted
 * fenced code, blockquotes, lists with checkboxes, GFM tables, horizontal rules, and safe links.
 */
// @func FUNC-UI-0001
export function MarkdownPreview({ content }: MarkdownPreviewProps) {
  const lines = content.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')
  const blocks: ReactNode[] = []
  let idx = 0

  while (idx < lines.length) {
    const line = lines[idx]

    if (!line.trim()) {
      idx++
      continue
    }

    // Fenced code block (``` or ~~~)
    const fenceMatch = FENCE_RE.exec(line)
    if (fenceMatch) {
      const fenceMarker = fenceMatch[1]
      const lang = fenceMatch[2]
      const codeLines: string[] = []
      idx++
      while (idx < lines.length) {
        if (lines[idx].trim().startsWith(fenceMarker)) {
          idx++
          break
        }
        codeLines.push(lines[idx])
        idx++
      }
      blocks.push(
        <pre key={`code-${blocks.length}`} className="md-code-block" data-lang={lang || undefined}>
          <HighlightedCode code={codeLines.join('\n')} language={lang || null} />
        </pre>,
      )
      continue
    }

    // Heading (# .. ######)
    const headingMatch = HEADING_RE.exec(line)
    if (headingMatch) {
      blocks.push(renderHeading(headingMatch[1].length, headingMatch[2], `h-${blocks.length}`))
      idx++
      continue
    }

    // Horizontal rule
    if (HR_RE.test(line)) {
      blocks.push(<hr key={`hr-${blocks.length}`} className="md-hr" />)
      idx++
      continue
    }

    // GFM pipe table
    if (line.includes('|') && idx + 1 < lines.length && TABLE_SEP_RE.test(lines[idx + 1])) {
      const headers = splitTableRow(line)
      const rows: string[][] = []
      idx += 2
      while (idx < lines.length && lines[idx].trim() && lines[idx].includes('|')) {
        rows.push(splitTableRow(lines[idx]))
        idx++
      }
      const tableKey = `tbl-${blocks.length}`
      blocks.push(
        <div key={tableKey} className="md-table-wrap">
          <table className="md-table">
            <thead>
              <tr>
                {headers.map((header, cIdx) => (
                  <th key={`${tableKey}-h-${cIdx}`}>
                    {renderInline(header, `${tableKey}-h-${cIdx}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rIdx) => (
                <tr key={`${tableKey}-r-${rIdx}`}>
                  {headers.map((_, cIdx) => (
                    <td key={`${tableKey}-r-${rIdx}-c-${cIdx}`}>
                      {renderInline(row[cIdx] ?? '', `${tableKey}-r-${rIdx}-c-${cIdx}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    // Blockquote
    if (BLOCKQUOTE_RE.test(line)) {
      const quoteLines: string[] = []
      while (idx < lines.length) {
        const qMatch = BLOCKQUOTE_RE.exec(lines[idx])
        if (!qMatch) {
          break
        }
        quoteLines.push(qMatch[1])
        idx++
      }
      const quoteKey = `bq-${blocks.length}`
      blocks.push(
        <blockquote key={quoteKey} className="md-blockquote">
          <MarkdownPreview content={quoteLines.join('\n')} />
        </blockquote>,
      )
      continue
    }

    // Unordered list (including task checkboxes)
    if (UNORDERED_RE.test(line)) {
      const items: ReactNode[] = []
      const listKey = `ul-${blocks.length}`
      while (idx < lines.length) {
        const itemMatch = UNORDERED_RE.exec(lines[idx])
        if (!itemMatch) {
          break
        }
        const itemKey = `${listKey}-${items.length}`
        const taskMatch = TASK_RE.exec(itemMatch[1])
        if (taskMatch) {
          const checked = taskMatch[1].toLowerCase() === 'x'
          items.push(
            <li key={itemKey} className="md-task-item">
              <input
                type="checkbox"
                checked={checked}
                readOnly
                disabled
                aria-label={taskMatch[2]}
              />
              <span>{renderInline(taskMatch[2], itemKey)}</span>
            </li>,
          )
        } else {
          items.push(<li key={itemKey}>{renderInline(itemMatch[1], itemKey)}</li>)
        }
        idx++
      }
      blocks.push(
        <ul key={listKey} className="md-list">
          {items}
        </ul>,
      )
      continue
    }

    // Ordered list
    if (ORDERED_RE.test(line)) {
      const items: ReactNode[] = []
      const listKey = `ol-${blocks.length}`
      while (idx < lines.length) {
        const itemMatch = ORDERED_RE.exec(lines[idx])
        if (!itemMatch) {
          break
        }
        const itemKey = `${listKey}-${items.length}`
        items.push(<li key={itemKey}>{renderInline(itemMatch[1], itemKey)}</li>)
        idx++
      }
      blocks.push(
        <ol key={listKey} className="md-list">
          {items}
        </ol>,
      )
      continue
    }

    // Paragraph (join contiguous non-block lines)
    const paraLines: string[] = [line]
    idx++
    while (idx < lines.length && !isBlockStart(lines, idx)) {
      paraLines.push(lines[idx])
      idx++
    }
    const paraKey = `p-${blocks.length}`
    blocks.push(
      <p key={paraKey}>
        {paraLines.map((pLine, lIdx) => (
          <Fragment key={`${paraKey}-l-${lIdx}`}>
            {lIdx > 0 && <br />}
            {renderInline(pLine, `${paraKey}-l-${lIdx}`)}
          </Fragment>
        ))}
      </p>,
    )
  }

  return <div className="md-preview">{blocks}</div>
}
