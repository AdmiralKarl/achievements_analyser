<script setup lang="ts">
import { BNavItemDropdown } from 'bootstrap-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import LanguageItems from '@/components/LanguageItems.vue'
import { languageOf, nameOf } from '@/i18n'

/** Where the menu opens: below the navbar, above the corner on the login page */
const { placement = 'bottom-end' } = defineProps<{ placement?: 'bottom-end' | 'top-end' }>()

const { t, locale } = useI18n()

const active = computed(() => languageOf(locale.value))
</script>

<template>
  <BNavItemDropdown :text="nameOf(active)" :title="t('language.label')" :placement="placement">
    <LanguageItems />
  </BNavItemDropdown>
</template>
