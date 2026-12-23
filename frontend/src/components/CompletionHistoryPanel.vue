<script setup lang="ts">
/**
 * A completion history: how the average completion developed as a chart or as a table, how sure that is, and the days on
 * which it changed most.
 *
 * The period lives in the URL: range=1y, or from=2025-01-01&to=2025-06-30 for one drawn in the overview; without them it
 * is the whole time. Values that make no sense count as missing. All days are days in UTC.
 */
import { vBTooltip } from 'bootstrap-vue-next'
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'

import { dayOf, type Day } from '@/activityCalendar'
import type { CompletionHistory } from '@/api/types'
import {
  periodBetween,
  periodOf,
  pointAt,
  RANGES,
  startOf,
  tableDays,
  uncertainShares,
  uncertainSharesOn,
  wholePeriod,
  type ColoredLine,
  type Period,
  type Range,
} from '@/completionHistory'
import ChoiceButtons from '@/components/ChoiceButtons.vue'
import CompletionChart from '@/components/CompletionChart.vue'
import CompletionJumps from '@/components/CompletionJumps.vue'
import CompletionNotice from '@/components/CompletionNotice.vue'
import CompletionOverview from '@/components/CompletionOverview.vue'
import CompletionTable from '@/components/CompletionTable.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { useI18n } from '@/i18n'

const { history, line } = defineProps<{
  history: CompletionHistory
  /** With at least one point */
  line: ColoredLine
}>()

const { t } = useI18n()
const { formatDifference, formatShare } = useNumberFormat()
const { formatWrittenDay } = useDateFormat()
const params = useQueryParams()

const lines = computed(() => [line])

// --- The period, from the URL ---

const whole = computed(() => wholePeriod(lines.value, dayOf(new Date())))
const drawn = computed(() => periodBetween(params.get('from'), params.get('to'), whole.value))
const range = computed<Range | null>({
  get: () => (drawn.value ? null : params.getChoice('range', { choices: RANGES, fallback: 'all' })),
  set: (chosen) => params.set({ range: chosen === null || chosen === 'all' ? undefined : chosen, from: undefined, to: undefined }),
})
const period = computed<Period>({
  get: () => drawn.value ?? periodOf(range.value ?? 'all', whole.value),
  set: ({ from, to }) => {
    if (from === whole.value.from && to === whole.value.to) range.value = 'all'
    else params.set({ range: undefined, from, to })
  },
})
const rangeOptions = computed(() => RANGES.map((value) => ({ value, text: t(`progress.range.${value}`) })))

// --- Chart or table ---

const VIEWS = ['chart', 'table'] as const
const VIEW_ICONS = { chart: 'bi-graph-up', table: 'bi-table' }
const view = useStoredChoice('completion-history-view', VIEWS, 'chart')
const viewOptions = computed(() => VIEWS.map((value) => ({ value, text: t(`progress.view.${value}`), icon: VIEW_ICONS[value] })))

const rowDays = computed(() => tableDays(period.value))
const shares = computed(() =>
  view.value === 'chart'
    ? uncertainShares(lines.value, period.value, history.uncertain_points)
    : uncertainSharesOn(lines.value, rowDays.value, history.uncertain_points),
)

// --- Key figure ---

const label = computed(() => t('player.tiles.averageCompletion.label'))
const rule = computed(() => `${t('player.tiles.averageCompletion.info')} ${t('progress.rule')}`)
const figure = computed(() => {
  const now = pointAt(line.points, period.value.to)
  const start = startOf(line.points, period.value)
  if (!now || !start) return null
  const { to } = period.value
  return {
    title: to === whole.value.to ? t('progress.today', { label: label.value }) : t('progress.onDay', { label: label.value, date: formatWrittenDay(to) }),
    value: formatShare(now.completion / 100),
    since: t('progress.since', { change: formatDifference(now.completion - start.completion), date: formatWrittenDay(start.day) }),
  }
})

// --- The day shown in the chart ---

const day = ref<Day | null>(null)
watch(period, () => (day.value = null))

const plot = useTemplateRef('plot')
async function showDay(chosen: Day): Promise<void> {
  view.value = 'chart'
  // After a table the chart is not there yet
  await nextTick()
  day.value = chosen
  plot.value?.scrollIntoView({ block: 'center' })
}
</script>

<template>
  <div>
    <div class="d-flex flex-wrap gap-2 mb-3">
      <ChoiceButtons v-model="range" :options="rangeOptions" :label="t('progress.range.label')" />
      <ChoiceButtons v-model="view" :options="viewOptions" :label="t('progress.view.label')" class="ms-sm-auto" />
    </div>

    <section class="card mb-3" :aria-label="t('progress.title')">
      <div class="card-body">
        <CompletionNotice :history="history" :shares="shares" :marked="view === 'table'" />

        <div v-if="figure" class="mb-3">
          <div class="small text-body-secondary">
            {{ figure.title }}
            <i v-b-tooltip="rule" class="bi bi-info-circle rule" role="img" tabindex="0" :aria-label="`${t('statCard.info')}: ${rule}`"></i>
          </div>
          <div class="figure-value fw-semibold">{{ figure.value }}</div>
          <div class="small">{{ figure.since }}</div>
        </div>

        <div v-if="view === 'chart'" ref="plot">
          <CompletionChart v-model:day="day" :lines="lines" :period="period" :history="history" />
        </div>
        <CompletionTable v-else :line="line" :days="rowDays" :uncertain-points="history.uncertain_points" />
        <CompletionOverview v-model:period="period" :lines="lines" :whole="whole" class="mt-2" />
      </div>
    </section>

    <CompletionJumps :line="line" :period="period" :history="history" @choose="showDay" />
  </div>
</template>

<style scoped>
.figure-value {
  color: var(--app-figure-color);
  font-size: 2rem;
  line-height: 1.1;
}
.rule {
  cursor: help;
}
</style>
