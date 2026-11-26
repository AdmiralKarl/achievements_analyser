<script setup lang="ts">
/** The languages as dropdown items: inside LanguageSwitcher (login page) and the user menu. */
import { BDropdownItem } from 'bootstrap-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { languageOf, LANGUAGES, localeOf, nameOf, setLanguage } from '@/i18n'

const { locale } = useI18n()

const active = computed(() => languageOf(locale.value))
</script>

<template>
  <BDropdownItem
    v-for="language in LANGUAGES"
    :key="language"
    :active="language === active"
    :lang="localeOf(language)"
    @click="setLanguage(language)"
  >
    {{ nameOf(language) }}
  </BDropdownItem>
</template>
