import { useMemo } from 'react'
import {
  detectLanguageFromPath,
  highlightCodeToReact,
  normalizeLanguageHint,
} from '../utils/syntaxHighlight'

interface HighlightedCodeProps {
  code: string
  language?: string | null
  filePath?: string | null
  className?: string
}

/**
 * Renders syntax-highlighted code strictly as React elements (no dangerouslySetInnerHTML).
 */
// @func FUNC-UI-0001
export function HighlightedCode({ code, language, filePath, className }: HighlightedCodeProps) {
  const resolvedLang = useMemo(
    () => normalizeLanguageHint(language) ?? detectLanguageFromPath(filePath),
    [filePath, language],
  )
  const highlighted = useMemo(() => highlightCodeToReact(code, resolvedLang), [code, resolvedLang])

  const classes = [className]
  if (highlighted.language) {
    classes.push('hljs', `language-${highlighted.language}`)
  }
  const combinedClassName = classes.filter(Boolean).join(' ') || undefined

  return (
    <code className={combinedClassName} data-language={highlighted.language ?? undefined}>
      {highlighted.nodes}
    </code>
  )
}
