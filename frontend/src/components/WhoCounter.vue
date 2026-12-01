<script setup lang="ts">
/**
 * The counter "k of n" of who of us has an achievement (T7, PLAN_frontend/prototyp_T7_V2.html, variant A): a button
 * that opens the panel below the row (AchievementOwners). Used on the game page and in the lists of single
 * achievements. Left out on a phone to give the text room; a tap on the row opens the panel there.
 */
import { useI18n } from 'vue-i18n'

import { useNumberFormat } from '@/composables/useNumberFormat'

const {
  have,
  of,
  expanded = false,
  panelId,
} = defineProps<{
  have: number
  /** Our players who started the game */
  of: number
  expanded?: boolean
  /** id of the panel, for aria-controls */
  panelId: string
}>()

const emit = defineEmits<{ toggle: [] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
</script>

<template>
  <button
    type="button"
    class="who-button small num d-none d-sm-inline-block"
    :class="{ on: expanded }"
    :aria-expanded="expanded"
    :aria-controls="panelId"
    :title="t('whoHasIt.title')"
    @click="emit('toggle')"
  >
    <i class="bi bi-people me-1" aria-hidden="true"></i>{{ t('whoHasIt.counter', { count: formatNumber(have), of: formatNumber(of) }) }}
  </button>
</template>

<style scoped>
.who-button {
  flex-shrink: 0;
  background: none;
  border: 1px solid transparent;
  border-radius: var(--bs-border-radius-sm);
  color: var(--bs-secondary-color);
  padding: 0.1rem 0.35rem;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.who-button:hover,
.who-button:focus-visible,
.who-button.on {
  border-color: var(--bs-link-color);
  color: var(--bs-body-color);
}
</style>
