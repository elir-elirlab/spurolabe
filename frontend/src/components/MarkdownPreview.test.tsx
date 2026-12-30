import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { MarkdownPreview } from './MarkdownPreview'

describe('MarkdownPreview', () => {
  // @req REQ-MOD-0006
  it('renders headings, emphasis, inline code, fenced code blocks, lists, checkboxes, blockquotes, and tables', () => {
    const md = [
      '# Design Spec',
      '',
      'Summary with **bold**, *italic*, ~~old~~, and `code()`.',
      '',
      '> Quoted note',
      '',
      '- First item',
      '- [x] Done task',
      '- [ ] Open task',
      '',
      '1. Step one',
      '2. Step two',
      '',
      '| Field | Type |',
      '| --- | --- |',
      '| path | string |',
      '',
      '```json',
      '{"ok": true}',
      '```',
      '',
      '---',
    ].join('\n')

    const { container } = render(<MarkdownPreview content={md} />)

    expect(screen.getByRole('heading', { level: 1, name: 'Design Spec' })).toBeInTheDocument()
    expect(screen.getByText('bold').tagName).toBe('STRONG')
    expect(screen.getByText('italic').tagName).toBe('EM')
    expect(screen.getByText('old').tagName).toBe('DEL')
    expect(screen.getByText('code()').tagName).toBe('CODE')
    expect(screen.getByText('Quoted note').closest('blockquote')).toBeInTheDocument()
    expect(screen.getByText('First item').tagName).toBe('LI')
    expect(screen.getByRole('checkbox', { name: 'Done task' })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Open task' })).not.toBeChecked()
    expect(screen.getByText('Step one').closest('ol')).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'Field' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'string' })).toBeInTheDocument()
    expect(container.querySelector('pre.md-code-block code')).toHaveTextContent('{"ok": true}')
    expect(container.querySelector('pre.md-code-block code.hljs.language-json')).toBeInTheDocument()
    expect(container.querySelector('pre.md-code-block .hljs-attr')).toHaveTextContent('"ok"')
    expect(container.querySelector('hr.md-hr')).toBeInTheDocument()
  })

  // @req REQ-MOD-0006
  it('highlights sysml fenced code blocks and keeps HTML payloads inert', () => {
    const md = [
      '```sysml',
      "requirement <'REQ-MOD-0006'> 'attachments' {",
      '  doc /* @attach REQ-MOD-0006/spec.md */',
      '}',
      '```',
      '',
      '```html',
      '<script>alert(1)</script>',
      '```',
    ].join('\n')

    const { container } = render(<MarkdownPreview content={md} />)

    expect(
      container.querySelector('pre.md-code-block[data-lang="sysml"] code.hljs.language-sysml'),
    ).toBeInTheDocument()
    expect(container.querySelector('.hljs-meta')).toHaveTextContent("<'REQ-MOD-0006'>")
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('pre.md-code-block[data-lang="html"] code')).toHaveTextContent(
      '<script>alert(1)</script>',
    )
  })

  // @req REQ-MOD-0006
  it('allows safe https links and strips unsafe javascript/data schemes and raw HTML tags', () => {
    const md = [
      'Read [Spurolabe](https://example.com/docs) for details.',
      'Unsafe [click me](javascript:alert(1)) and [data](data:text/html,<script>alert(1)</script>).',
      '<img src=x onerror=alert(1)>',
    ].join('\n')

    const { container } = render(<MarkdownPreview content={md} />)

    const safeLink = screen.getByRole('link', { name: 'Spurolabe' })
    expect(safeLink).toHaveAttribute('href', 'https://example.com/docs')
    expect(safeLink).toHaveAttribute('rel', 'noopener noreferrer')

    expect(screen.queryByRole('link', { name: 'click me' })).not.toBeInTheDocument()
    expect(screen.getByText(/Unsafe click me/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'data' })).not.toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('script')).toBeNull()
  })
})
