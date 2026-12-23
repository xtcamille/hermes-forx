import { fileURLToPath } from 'node:url'

const nm = p => fileURLToPath(new URL(`../../apps/desktop/node_modules/${p}`, import.meta.url))

export default {
  resolve: {
    alias: {
      '@hermes/plugin-sdk': fileURLToPath(new URL('./tests-ui/sdk.js', import.meta.url)),
      '@testing-library/react': nm('@testing-library/react'),
      '@tanstack/react-query': nm('@tanstack/react-query'),
      nanostores: nm('nanostores'),
      'react-dom': nm('react-dom'),
      react: nm('react'),
      vitest: nm('vitest'),
    },
  },
  test: { environment: 'jsdom', include: ['plugins/forx-ppt/tests-ui/*.test.js'], testTimeout: 15000 },
}
