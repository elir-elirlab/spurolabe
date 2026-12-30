import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { HighlightedCode } from '../components/HighlightedCode'
import {
  detectLanguageFromPath,
  hljsHtmlToReactNodes,
  normalizeLanguageHint,
} from './syntaxHighlight'

describe('syntaxHighlight', () => {
  // @req REQ-UI-0001
  it('detects registered languages from file extensions including nested dot-directories', () => {
    expect(detectLanguageFromPath('src/app.v1/main.py')).toBe('python')
    expect(detectLanguageFromPath('frontend/src/App.tsx')).toBe('typescript')
    expect(detectLanguageFromPath('crates/core/src/lib.rs')).toBe('rust')
    expect(detectLanguageFromPath('firmware/motor.cpp')).toBe('cpp')
    expect(detectLanguageFromPath('.spurolabe/config.toml')).toBe('ini')
    expect(detectLanguageFromPath('.spurolabe/model/system.sysml')).toBe('sysml')
    expect(detectLanguageFromPath('notes/unknown.xyz')).toBeNull()
    expect(detectLanguageFromPath('Makefile')).toBeNull()
  })

  // @req REQ-UI-0001
  // @req REQ-MOD-0006
  it('normalizes Markdown fence aliases and rejects unknown hints', () => {
    expect(normalizeLanguageHint('py')).toBe('python')
    expect(normalizeLanguageHint(' TS ')).toBe('typescript')
    expect(normalizeLanguageHint('sh')).toBe('bash')
    expect(normalizeLanguageHint('yml')).toBe('yaml')
    expect(normalizeLanguageHint('c++')).toBe('cpp')
    expect(normalizeLanguageHint('sysmlv2')).toBe('sysml')
    expect(normalizeLanguageHint('unknown-lang')).toBeNull()
    expect(normalizeLanguageHint('')).toBeNull()
  })

  // @req REQ-UI-0001
  it('renders Python, TypeScript, JSON, and custom SysML v2 tokens as React elements', () => {
    const py = render(
      <HighlightedCode code={'def greet(name: str):\n    return f"hi {name}"'} filePath="a.py" />,
    )
    expect(py.container.querySelector('code.hljs.language-python')).toBeInTheDocument()
    expect(py.container.querySelector('.hljs-keyword')).toHaveTextContent('def')

    const ts = render(
      <HighlightedCode code={'export const count: number = 42'} filePath="src/counter.ts" />,
    )
    expect(ts.container.querySelector('code.hljs.language-typescript')).toBeInTheDocument()
    expect(ts.container.querySelector('.hljs-keyword')).toHaveTextContent('export')

    const json = render(<HighlightedCode code={'{"ok": true, "n": 1}'} language="json" />)
    expect(json.container.querySelector('code.hljs.language-json')).toBeInTheDocument()
    expect(json.container.querySelector('.hljs-attr')).toHaveTextContent('"ok"')

    const sysml = render(
      <HighlightedCode
        code={[
          "requirement <'REQ-MOD-0001'> 'sampleReq' {",
          '  doc /* [INFERRED] draft note',
          '  @attach REQ-MOD-0001/spec.md Spec */',
          '}',
        ].join('\n')}
        filePath=".spurolabe/model/system.sysml"
      />,
    )
    expect(sysml.container.querySelector('code.hljs.language-sysml')).toBeInTheDocument()
    expect(sysml.container.querySelector('.hljs-keyword')).toHaveTextContent('requirement')
    expect(sysml.container.querySelector('.hljs-meta')).toHaveTextContent("<'REQ-MOD-0001'>")
    const doctags = Array.from(sysml.container.querySelectorAll('.hljs-doctag')).map(
      (el) => el.textContent,
    )
    expect(doctags).toContain('[INFERRED]')
    expect(doctags).toContain('@attach')
  })

  // @req REQ-UI-0001
  it('falls back to plain text for unknown languages and prevents HTML/script injection', () => {
    const unknown = render(<HighlightedCode code="plain text" filePath="notes.xyz" />)
    const codeEl = unknown.container.querySelector('code')
    expect(codeEl).toHaveTextContent('plain text')
    expect(codeEl).not.toHaveClass('hljs')

    const xssSample = '<script>alert(1)</script> &lt;tag&gt;'
    const xss = render(<HighlightedCode code={xssSample} language="xml" />)
    expect(xss.container.querySelector('script')).toBeNull()
    expect(xss.container.querySelector('code')).toHaveTextContent(xssSample)

    // Verify single-pass entity decoding does not double-unescape "&amp;lt;".
    const nodes = hljsHtmlToReactNodes('<span class="hljs-string">&amp;lt;safe&amp;gt;</span>')
    const rendered = render(<>{nodes}</>)
    expect(rendered.container.querySelector('.hljs-string')).toHaveTextContent('&lt;safe&gt;')
  })
})
