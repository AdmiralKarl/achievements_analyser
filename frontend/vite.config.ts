import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// Flask serves the built files from dist/ (TODO.md, Frontend). There is no dev server:
//   npm run build   production build (minified, type-checked)
//   npm run watch   rebuilds on every change, readable output for development
export default defineConfig(({ mode }) => {
  const development = mode === 'development'
  return {
    plugins: [vue()],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
    },
    define: {
      // Lets the Vue DevTools browser extension inspect the watch build
      __VUE_PROD_DEVTOOLS__: development,
    },
    build: {
      sourcemap: development,
      minify: !development,
    },
  }
})
