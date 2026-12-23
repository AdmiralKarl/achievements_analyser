<script setup lang="ts">
/** The values of a completion history, the newest first; ≈ marks what may be off too far. A single line also says how far. */
import { computed } from 'vue'

import type { Day } from '@/activityCalendar'
import { isUncertain, pointAt, type ShownLine } from '@/completionHistory'
import LineKey from '@/components/LineKey.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { lines, days, uncertainPoints, change, named } = defineProps<{
  lines: readonly ShownLine[]
  days: readonly Day[]
  uncertainPoints: number
  /** Shows how much the completion changed since the beginning of the period */
  change: boolean
  /** The columns have the names of the lines */
  named: boolean
}>()

const { t } = useI18n()
const { formatAverage, formatDifference, formatShare } = useNumberFormat()
const { formatShortDay, formatWrittenDay } = useDateFormat()

const withOff = computed(() => lines.length === 1)
const rows = computed(() =>
  days.map((day) => ({
    day,
    cells: lines.map(({ accountId, points, base }) => {
      const point = pointAt(points, day)
      const key = accountId ?? 0
      if (!point) return { key, text: '–', off: '–', uncertain: null }
      const off = formatAverage(point.off)
      return {
        key,
        text: change ? formatDifference(point.completion - base) : formatShare(point.completion / 100),
        off: t('progress.table.points', { points: off }),
        uncertain: isUncertain(point, uncertainPoints) ? t('progress.table.uncertain', { points: off }) : null,
      }
    }),
  })),
)
</script>

<template>
  <div class="table-responsive">
    <table class="table table-sm table-hover mb-0">
      <thead>
        <tr>
          <th scope="col">{{ t('progress.table.day') }}</th>
          <th v-for="line in lines" :key="line.accountId ?? 0" scope="col" class="text-end">
            <template v-if="named">
              <LineKey :color="line.color" :thick="line.accountId === null" />
              <span class="name text-truncate" :title="line.name">{{ line.name }}</span>
            </template>
            <template v-else>{{ t('progress.table.completion') }}</template>
          </th>
          <th v-if="withOff" scope="col" class="text-end">
            <span class="d-none d-sm-inline">{{ t('progress.table.off') }}</span>
            <span class="d-sm-none">{{ t('progress.table.offShort') }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="{ day, cells } in rows" :key="day">
          <th scope="row" class="fw-normal">
            <span class="d-none d-sm-inline">{{ formatWrittenDay(day) }}</span>
            <span class="d-sm-none">{{ formatShortDay(day) }}</span>
          </th>
          <td v-for="cell in cells" :key="cell.key" class="text-end">
            <span v-if="cell.uncertain" class="text-warning-emphasis" :title="cell.uncertain">≈</span>
            {{ cell.text }}
          </td>
          <td v-if="withOff" class="text-end">{{ cells[0]?.off }}</td>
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
.name {
  display: inline-block;
  max-width: 8rem;
  vertical-align: bottom;
}
</style>
