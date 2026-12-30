import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Keep Vitest config separate from vite.config.ts so singlefile inlining does not affect tests.
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    css: false,
  },
})
