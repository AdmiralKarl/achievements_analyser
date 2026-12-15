<script setup lang="ts">
/** The mean global unlock rate of a game's achievements as number and bar; a dash for a game without achievements */
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { value } = defineProps<{
  /** 0–100 */
  value: number | null
}>()

const { t } = useI18n()
const { formatShare } = useNumberFormat()
</script>

<template>
  <span v-if="value === null" class="text-body-secondary">–</span>
  <div v-else class="d-flex align-items-center gap-2">
    <span class="small number">{{ formatShare(value / 100) }}</span>
    <div class="progress flex-grow-1" role="progressbar" :aria-valuenow="value" aria-valuemin="0" aria-valuemax="100" :aria-label="t('games.all.sort.average')">
      <div class="progress-bar" :style="{ width: `${value}%` }"></div>
    </div>
  </div>
</template>

<style scoped>
.number {
  min-width: 3.5rem;
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.progress {
  height: 6px;
  min-width: 3rem;
}

.progress-bar {
  background-color: var(--app-progress-color);
}
</style>
