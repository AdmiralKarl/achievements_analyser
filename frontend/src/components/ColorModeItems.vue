<script setup lang="ts">
/** The color modes as dropdown items: inside ColorModeSwitcher (login page) and the user menu. */
import { BDropdownItem } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'

import { COLOR_MODE_ICONS, COLOR_MODES, colorMode, setColorMode } from '@/colorMode'

const { t } = useI18n()
</script>

<template>
  <BDropdownItem v-for="mode in COLOR_MODES" :key="mode" :active="mode === colorMode" @click="setColorMode(mode)">
    <i :class="['bi', COLOR_MODE_ICONS[mode], 'me-2']" aria-hidden="true"></i>{{ t(`colorMode.${mode}`) }}
  </BDropdownItem>
</template>
