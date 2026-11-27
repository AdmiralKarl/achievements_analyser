<script setup lang="ts">
/** Color mode menu of the login page. After the login the mode is chosen in the settings (SettingsDisplayView). */
import { BDropdownItem, BNavItemDropdown } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'

import { COLOR_MODE_ICONS, COLOR_MODES, colorMode, setColorMode } from '@/colorMode'

/** Where the menu opens: below the navbar, above the corner on the login page */
const { placement = 'bottom-end' } = defineProps<{ placement?: 'bottom-end' | 'top-end' }>()

const { t } = useI18n()
</script>

<template>
  <BNavItemDropdown :title="t('colorMode.label')" :placement="placement">
    <template #button-content>
      <i :class="['bi', COLOR_MODE_ICONS[colorMode]]" aria-hidden="true"></i>
      <span class="visually-hidden">{{ t('colorMode.label') }}</span>
    </template>
    <BDropdownItem v-for="mode in COLOR_MODES" :key="mode" :active="mode === colorMode" @click="setColorMode(mode)">
      <i :class="['bi', COLOR_MODE_ICONS[mode], 'me-2']" aria-hidden="true"></i>{{ t(`colorMode.${mode}`) }}
    </BDropdownItem>
  </BNavItemDropdown>
</template>
