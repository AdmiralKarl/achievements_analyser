<script setup lang="ts">
/** One day of several lines: their values and how far the uncertain ones may be off. Lines that begin later are left out. */
import { computed } from 'vue'

import type { Day } from '@/activityCalendar'
import type { CompletionHistory } from '@/api/types'
import { isUncertain, offSharesAt, pointAt, type HistoryPoint, type ShownLine } from '@/completionHistory'
import LineKey from '@/components/LineKey.vue'
import { useCompletionTexts } from '@/composables/useCompletionTexts'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { lines, day, history, change } = defineProps<{
  lines: readonly ShownLine[]
  day: Day
  history: CompletionHistory
  /** The lines show changes, not the completion */
  change: boolean
}>()

const { t } = useI18n()
const { formatAverage, formatDifference, formatShare } = useNumberFormat()
const { formatWrittenDay } = useDateFormat()
const { reasonText } = useCompletionTexts(() => history.games)

/** With more lines only the group's names the games, else the info gets higher than the chart */
const MOST_REASONS = 5

function offText(line: ShownLine, point: HistoryPoint): string | null {
  if (!isUncertain(point, history.uncertain_points)) return null
  const points = formatAverage(point.off)
  const named = lines.length <= MOST_REASONS || line.accountId === null
  return named ? t('progress.day.offBecause', { points, reason: reasonText(offSharesAt(line, day)) }) : t('progress.day.offBy', { points })
}

const entries = computed(() =>
  lines.flatMap((line) => {
    const point = pointAt(line.points, day)
    if (!point) return []
    const value = change ? t('progress.day.points', { change: formatDifference(point.completion - line.base) }) : formatShare(point.completion / 100)
    return [{ line, value, off: offText(line, point) }]
  }),
)
</script>

<template>
  <div class="text-body-secondary mb-1">{{ formatWrittenDay(day) }}</div>
  <ul class="list-unstyled mb-0">
    <li v-for="{ line, value, off } in entries" :key="line.accountId ?? 0">
      <LineKey :color="line.color" :thick="line.accountId === null" />
      <strong>{{ value }}</strong> <span class="text-body-secondary">{{ line.name }}</span>
      <div v-if="off" class="small text-body-secondary off">{{ off }}</div>
    </li>
  </ul>
</template>

<style scoped>
/* Below the value, behind the key */
.off {
  padding-left: calc(14px + 0.4rem);
}
</style>
