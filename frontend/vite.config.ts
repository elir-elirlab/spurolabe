import { readFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'
import { viteSingleFile } from 'vite-plugin-singlefile'
import { thirdPartyLicensesPlugin } from './scripts/thirdPartyLicenses.ts'

// Inject the shared pure-vector brand symbol as an inline SVG data-URI favicon
// so both FastAPI static delivery and single-file HTML snapshots stay self-contained.
function inlineSvgFavicon(): Plugin {
  return {
    name: 'spurolabe-inline-svg-favicon',
    transformIndexHtml() {
      const svgSource = readFileSync(
        new URL('./src/assets/spurolabe-symbol.svg', import.meta.url),
        'utf-8',
      )
      const compactSvg = svgSource
        .replace(/<\?xml[^>]*\?>\s*/g, '')
        .replace(/<!DOCTYPE[^>]*>\s*/g, '')
        .replace(/>\s+</g, '><')
        .trim()
      return [
        {
          tag: 'link',
          attrs: {
            rel: 'icon',
            type: 'image/svg+xml',
            href: `data:image/svg+xml,${encodeURIComponent(compactSvg)}`,
          },
          injectTo: 'head',
        },
      ]
    },
  }
}

// Support both standard static assets (served by FastAPI) and a self-contained single-file HTML snapshot.
export default defineConfig(({ mode }) => {
  const isSnapshot = mode === 'snapshot'

  return {
    // Enable vite-plugin-singlefile only in snapshot mode so FastAPI keeps normal chunked caching.
    // Place thirdPartyLicensesPlugin after viteSingleFile so its post generateBundle hook sees final index.html.
    plugins: isSnapshot
      ? [
          react(),
          inlineSvgFavicon(),
          viteSingleFile(),
          thirdPartyLicensesPlugin({ mode: 'snapshot' }),
        ]
      : [react(), inlineSvgFavicon(), thirdPartyLicensesPlugin({ mode: 'static' })],
    // Disable publicDir copy in snapshot mode because public files are not inlined into HTML.
    publicDir: isSnapshot ? false : 'public',
    build: {
      // Write normal static assets to dashboard/static and single-file template to templates/snapshot.
      outDir: isSnapshot
        ? '../src/spurolabe/templates/snapshot'
        : '../src/spurolabe/dashboard/static',
      // Clean only the target output directory before each build.
      emptyOutDir: true,
    },
  }
})
