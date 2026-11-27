<script setup lang="ts">
/** Language menu of the login page. After the login the language is chosen in the settings (SettingsDisplayView). */
import { BDropdownItem, BNavItemDropdown } from 'bootstrap-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { languageOf, LANGUAGES, localeOf, nameOf, setLanguage } from '@/i18n'

/** Where the menu opens: below the navbar, above the corner on the login page */
const { placement = 'bottom-end' } = defineProps<{ placement?: 'bottom-end' | 'top-end' }>()

const { t, locale } = useI18n()

const active = computed(() => languageOf(locale.value))
</script>

<template>
  <BNavItemDropdown :text="nameOf(active)" :title="t('language.label')" :placement="placement">
    <BDropdownItem
      v-for="language in LANGUAGES"
      :key="language"
      :active="language === active"
      :lang="localeOf(language)"
      @click="setLanguage(language)"
    >
      {{ nameOf(language) }}
    </BDropdownItem>
  </BNavItemDropdown>
</template>
