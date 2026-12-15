import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'
import { globalIgnores } from 'eslint/config'

// ESLint looks for mistakes only. How the code is laid out is up to whoever writes it, so all rules about that are off.
const layoutRulesOff = Object.fromEntries(
  Object.entries(pluginVue.rules)
    .filter(([, rule]) => rule.meta.type === 'layout')
    .map(([name]) => [`vue/${name}`, 'off']),
)

export default defineConfigWithVueTs(
  { files: ['**/*.{ts,vue}'] },
  globalIgnores(['dist/**', 'node_modules/**']),

  pluginVue.configs['flat/recommended-error'],
  // The strictest set, with the types known: forgotten await, conditions that are always true, "!" without a check
  vueTsConfigs.strictTypeChecked,

  {
    rules: {
      ...layoutRulesOff,

      // Numbers in URLs and styles are fine, objects and null are not
      '@typescript-eslint/restrict-template-expressions': ['error', { allowNumber: true }],
      // () => doSomething() is fine
      '@typescript-eslint/no-confusing-void-expression': ['error', { ignoreArrowShorthand: true }],
      // Wrong for props: without `showBar = true` a missing boolean prop is false, not undefined
      '@typescript-eslint/no-useless-default-assignment': 'off',
      // d3 is made to be used like this: selection.call(zoom.transform, …)
      '@typescript-eslint/unbound-method': 'off',

      // no-non-null-assertion does not look into templates
      'vue/no-restricted-syntax': ['error', { selector: 'TSNonNullExpression', message: 'Check for undefined or null instead of using "!".' }],
      'no-restricted-imports': [
        'error',
        { paths: [{ name: 'vue-i18n', importNames: ['useI18n'], message: "Use the one from '@/i18n': it checks the message keys." }] },
      ],
    },
  },
)
