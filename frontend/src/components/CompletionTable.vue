<script setup lang="ts">
/** The values of a completion history, the newest first; ≈ marks what may be off too far */
import { computed } from 'vue'

import type { Day } from '@/activityCalendar'
import { isUncertain, pointAt, type HistoryLine } from '@/completionHistory'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { line, days, uncertainPoints } = defineProps<{
  line: HistoryLine
  days: readonly Day[]
  uncertainPoints: number
}>()

const { t } = useI18n()
const { formatAverage, formatShare } = useNumberFormat()
const { formatShortDay, formatWrittenDay } = useDateFormat()

const rows = computed(() => days.map((day) => ({ day, point: pointAt(line.points, day) })))
</script>

<template>
  <div class="table-responsive">
    <table class="table table-sm table-hover mb-0">
      <thead>
        <tr>
          <th scope="col">{{ t('progress.table.day') }}</th>
          <th scope="col" class="text-end">{{ t('progress.table.completion') }}</th>
          <th scope="col" class="text-end">
            <span class="d-none d-sm-inline">{{ t('progress.table.off') }}</span>
            <span class="d-sm-none">{{ t('progress.table.offShort') }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="{ day, point } in rows" :key="day">
          <th scope="row" class="fw-normal">
            <span class="d-none d-sm-inline">{{ formatWrittenDay(day) }}</span>
            <span class="d-sm-none">{{ formatShortDay(day) }}</span>
          </th>
          <template v-if="point">
            <td class="text-end">
              <span
                v-if="isUncertain(point, uncertainPoints)"
                class="text-warning-emphasis"
                :title="t('progress.table.uncertain', { points: formatAverage(point.off) })"
                >≈</span
              >
              {{ formatShare(point.completion / 100) }}
            </td>
            <td class="text-end">{{ t('progress.table.points', { points: formatAverage(point.off) }) }}</td>
          </template>
          <template v-else>
            <td class="text-end">–</td>
            <td class="text-end">–</td>
          </template>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
table {
  font-variant-numeric: tabular-nums;
}
th,
td {
  white-space: nowrap;
}
</style>
