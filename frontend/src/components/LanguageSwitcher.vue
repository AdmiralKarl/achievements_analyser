<script setup lang="ts">
import { BDropdownItem, BNavItemDropdown } from 'bootstrap-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { languageOf, LANGUAGES, localeOf, nameOf, setLanguage } from '@/i18n'

const { t, locale } = useI18n()

const active = computed(() => languageOf(locale.value))
</script>

<template>
  <BNavItemDropdown :text="nameOf(active)" :title="t('language.label')" end>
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
