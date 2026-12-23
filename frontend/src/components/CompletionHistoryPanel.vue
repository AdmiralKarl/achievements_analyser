<script setup lang="ts">
/**
 * A completion history: how the average completion of one account, or of a group and its members, developed as a chart
 * or as a table, how sure that is, and the days on which it changed most. All days are days in UTC.
 *
 * What is shown is in the URL (useCompletionPeriod). The key figure and the biggest jumps are those of the group's line,
 * or of the only one; they are missing while the group's is hidden.
 */
import { vBTooltip } from 'bootstrap-vue-next'
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'

import { dayOf, type Day } from '@/activityCalendar'
import type { CompletionHistory } from '@/api/types'
import {
  pointAt,
  RANGES,
  startOf,
  tableDays,
  uncertainShares,
  uncertainSharesOn,
  wholePeriod,
  type HistoryLine,
  type ShownLine,
} from '@/completionHistory'
import ChoiceButtons from '@/components/ChoiceButtons.vue'
import CompletionChart from '@/components/CompletionChart.vue'
import CompletionJumps from '@/components/CompletionJumps.vue'
import CompletionNotice from '@/components/CompletionNotice.vue'
import CompletionOverview from '@/components/CompletionOverview.vue'
import CompletionTable from '@/components/CompletionTable.vue'
import { HISTORY_VALUES, useCompletionPeriod } from '@/composables/useCompletionPeriod'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { useI18n } from '@/i18n'

const {
  history,
  lines,
  allLines = null,
  group = false,
} = defineProps<{
  history: CompletionHistory
  /** Those to show, each with at least one point */
  lines: readonly Omit<ShownLine, 'base'>[]
  /** With the hidden ones: the whole time does not depend on which are shown */
  allLines?: readonly HistoryLine[] | null
  /** The lines of a group: they have names, and their changes can be compared */
  group?: boolean
}>()
defineSlots<{
  /** Between the choices and the chart */
  legend?: () => unknown
  /** Below the chart */
  hint?: () => unknown
}>()

const { t } = useI18n()
const { formatDifference, formatShare } = useNumberFormat()
const { formatWrittenDay } = useDateFormat()

// --- What is shown ---

const whole = computed(() => wholePeriod(allLines ?? lines, dayOf(new Date())))
const { period, range, isAllowed, value, canShowChange } = useCompletionPeriod(
  () => whole.value,
  () => group,
)
const change = computed(() => value.value === 'change')
const rangeOptions = computed(() => RANGES.map((option) => ({ value: option, text: t(`progress.range.${option}`), disabled: !isAllowed(option) })))
const valueOptions = computed(() =>
  HISTORY_VALUES.map((option) => ({ value: option, text: t(`progress.show.${option}`), disabled: option === 'change' && !canShowChange.value })),
)

const VIEWS = ['chart', 'table'] as const
const VIEW_ICONS = { chart: 'bi-graph-up', table: 'bi-table' }
const view = useStoredChoice('completion-history-view', VIEWS, 'chart')
const viewOptions = computed(() => VIEWS.map((option) => ({ value: option, text: t(`progress.view.${option}`), icon: VIEW_ICONS[option] })))

const shownLines = computed<ShownLine[]>(() =>
  lines.map((line) => ({ ...line, base: change.value ? (startOf(line.points, period.value)?.completion ?? 0) : 0 })),
)
const rowDays = computed(() => tableDays(period.value))
const shares = computed(() =>
  view.value === 'chart'
    ? uncertainShares(lines, period.value, history.uncertain_points)
    : uncertainSharesOn(lines, rowDays.value, history.uncertain_points),
)

// --- Key figure ---

const mainLine = computed(() => (group ? lines.find((line) => line.accountId === null) : lines[0]) ?? null)
const label = computed(() => (group ? t('progress.groupCompletion') : t('player.tiles.averageCompletion.label')))
const rule = computed(() =>
  [t('player.tiles.averageCompletion.info'), t('progress.rule'), ...(group ? [t('progress.ruleGroup')] : [])].join(' '),
)
const figure = computed(() => {
  const points = mainLine.value?.points ?? []
  const now = pointAt(points, period.value.to)
  const start = startOf(points, period.value)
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
      <ChoiceButtons v-if="group" v-model="value" :options="valueOptions" :label="t('progress.show.label')" />
      <ChoiceButtons v-model="view" :options="viewOptions" :label="t('progress.view.label')" class="ms-sm-auto" />
    </div>
    <slot name="legend" />

    <section class="card mb-3" :aria-label="t('progress.title')">
      <div v-if="shownLines.length" class="card-body">
        <CompletionNotice :history="history" :shares="shares" :marked="view === 'table'" :group="group" />

        <div v-if="figure" class="mb-3">
          <div class="small text-body-secondary">
            {{ figure.title }}
            <i v-b-tooltip="rule" class="bi bi-info-circle rule" role="img" tabindex="0" :aria-label="`${t('statCard.info')}: ${rule}`"></i>
          </div>
          <div class="figure-value fw-semibold">{{ figure.value }}</div>
          <div class="small">{{ figure.since }}</div>
        </div>
        <p v-if="change" class="small text-body-secondary">{{ t('progress.show.hint', { date: formatWrittenDay(period.from) }) }}</p>

        <div v-if="view === 'chart'" ref="plot">
          <CompletionChart v-model:day="day" :lines="shownLines" :period="period" :history="history" :change="change" />
        </div>
        <CompletionTable v-else :lines="shownLines" :days="rowDays" :uncertain-points="history.uncertain_points" :change="change" :named="group" />
        <CompletionOverview v-model:period="period" :lines="shownLines" :whole="whole" class="mt-2" />
        <slot name="hint" />
      </div>
      <div v-else class="card-body text-body-secondary">{{ t('progress.members.noLine') }}</div>
    </section>

    <CompletionJumps v-if="mainLine" :line="mainLine" :period="period" :history="history" @choose="showDay" />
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
