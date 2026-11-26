<script setup lang="ts">
import { BNavItemDropdown } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'

import ColorModeItems from '@/components/ColorModeItems.vue'
import { COLOR_MODE_ICONS, colorMode } from '@/colorMode'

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
    <ColorModeItems />
  </BNavItemDropdown>
</template>
