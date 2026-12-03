<script setup lang="ts">
/**
 * The counter "k of n" of who of us has an achievement (T7, PLAN_frontend/prototyp_T7_V2.html, variant A), in an
 * expandable AchievementRow. A click on it opens the panel (AchievementOwners) like a click anywhere on the row; it is no
 * button of its own, the row's arrow is. Left out on a phone to give the text room; the panel has the numbers too.
 */
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const {
  have,
  of,
  expanded = false,
} = defineProps<{
  have: number
  /** Our players who started the game */
  of: number
  expanded?: boolean
}>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
</script>

<template>
  <span class="who-counter small num d-none d-sm-inline-block" :class="{ on: expanded }" :title="t('whoHasIt.title')">
    <i class="bi bi-people me-1" aria-hidden="true"></i>{{ t('whoHasIt.counter', { count: formatNumber(have), of: formatNumber(of) }) }}
  </span>
</template>

<style scoped>
.who-counter {
  flex-shrink: 0;
  border: 1px solid transparent;
  border-radius: var(--bs-border-radius-sm);
  color: var(--bs-secondary-color);
  padding: 0.1rem 0.35rem;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.who-counter:hover,
.who-counter.on {
  border-color: var(--bs-link-color);
  color: var(--bs-body-color);
}
</style>
