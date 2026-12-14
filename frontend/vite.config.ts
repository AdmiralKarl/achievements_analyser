import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

/** index.html is shipped as it is, comments included: they would tell visitors about the code behind it */
const withoutHtmlComments: Plugin = {
  name: 'without-html-comments',
  transformIndexHtml: { order: 'post', handler: (html) => html.replace(/[ \t]*<!--[\s\S]*?-->\n?/g, '') },
}

// Flask serves the built files from dist/ (PROJEKTWISSEN.md, Frontend). There is no dev server:
//   npm run build   production build (minified, type-checked)
//   npm run watch   rebuilds on every change, readable output for development
//   npm run check   types, ESLint and the tests (*.test.ts next to the file they test)
export default defineConfig(({ mode }) => {
  const development = mode === 'development'
  return {
    plugins: [vue(), withoutHtmlComments],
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
      // Readable JS while developing. CSS is minified anyway: it would otherwise keep Bootstrap's
      // sourceMappingURL comment, and the browser's DevTools would ask for a bootstrap.css.map we do not ship
      minify: !development,
      cssMinify: true,
    },
    test: {
      // Logic only, without a browser: no components, no DOM
      environment: 'node',
      include: ['src/**/*.test.ts'],
      // The same days and times everywhere
      env: { TZ: 'Europe/Berlin' },
    },
  }
})
