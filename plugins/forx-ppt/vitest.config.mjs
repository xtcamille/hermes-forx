import { defineConfig } from 'vitest/config'
import { fileURLToPath } from 'node:url'

export default defineConfig({
  resolve: {
    alias: {
      '@hermes/plugin-sdk': fileURLToPath(new URL('./tests-ui/sdk.js', import.meta.url)),
      nanostores: fileURLToPath(new URL('../../apps/desktop/node_modules/nanostores', import.meta.url)),
      '@tanstack/react-query': fileURLToPath(new URL('../../apps/desktop/node_modules/@tanstack/react-query', import.meta.url)),
    },
  },
  test: { environment: 'jsdom', include: ['plugins/forx-ppt/tests-ui/*.test.js'], testTimeout: 15000 },
})
