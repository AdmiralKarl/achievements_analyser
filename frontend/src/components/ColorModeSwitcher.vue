<script setup lang="ts">
import { BDropdownItem, BNavItemDropdown } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'

import { COLOR_MODES, colorMode, setColorMode, type ColorMode } from '@/colorMode'

/** Where the menu opens: below the navbar, above the corner on the login page */
const { placement = 'bottom-end' } = defineProps<{ placement?: 'bottom-end' | 'top-end' }>()

const { t } = useI18n()

// Plain characters instead of an icon package
const SYMBOLS: Record<ColorMode, string> = { light: '☀', dark: '☾', auto: '◐' }
</script>

<template>
  <BNavItemDropdown :title="t('colorMode.label')" :placement="placement">
    <template #button-content>
      <span aria-hidden="true">{{ SYMBOLS[colorMode] }}</span>
      <span class="visually-hidden">{{ t('colorMode.label') }}</span>
    </template>
    <BDropdownItem v-for="mode in COLOR_MODES" :key="mode" :active="mode === colorMode" @click="setColorMode(mode)">
      <span aria-hidden="true" class="me-2">{{ SYMBOLS[mode] }}</span>{{ t(`colorMode.${mode}`) }}
    </BDropdownItem>
  </BNavItemDropdown>
</template>
