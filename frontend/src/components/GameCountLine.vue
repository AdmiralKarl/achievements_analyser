<script setup lang="ts">
/**
 * The line above a list of games searched with useFuzzySearch: how many games or hits it shows, and while searching a
 * link to the hits its filters hide (`showAll`) and that the best come first. The slot adds more at the end.
 */
import { computed } from 'vue'

import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { count, query, hidden } = defineProps<{
  /** Games in the list */
  count: number
  /** Text of the search field */
  query: string
  /** Hits the page's filters hide; 0 without a search */
  hidden: number
}>()

const emit = defineEmits<{ showAll: [] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()

const searched = computed(() => query.trim())
const countText = computed(() =>
  searched.value
    ? t('playerGames.hits', { count: formatNumber(count), query: searched.value }, count)
    : t('playerGames.count', { count: formatNumber(count) }, count),
)
</script>

<template>
  <span class="small text-body-secondary" aria-live="polite">
    {{ countText }}
    <template v-if="hidden > 0">
      ·
      <a href="#" @click.prevent="emit('showAll')">{{ t('playerGames.elsewhere', { count: formatNumber(hidden) }, hidden) }}</a>
    </template>
    <template v-if="searched && count > 1"> · {{ t('playerGames.bestFirst') }}</template>
    <slot />
  </span>
</template>
