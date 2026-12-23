<script setup lang="ts">
/**
 * Completion over time as steps, one line per account. Where a line may be off too far, it is dashed.
 *
 * - The pointer shows any day and snaps to one with a change; the arrow keys go from change to change, Escape hides the
 *   day. The parent can show one, too (v-model:day).
 * - The info on the day is next to it, on a narrow screen below the chart.
 * - The values are also in the table (CompletionTable), so the drawing itself is hidden from screen readers.
 */
import { bisectCenter, curveStepAfter, line as linePath, scaleLinear, scaleUtc, utcDay, utcYear } from 'd3'
import { computed, useTemplateRef } from 'vue'

import { dateOf, dayOf, yearOf, type Day } from '@/activityCalendar'
import type { CompletionHistory } from '@/api/types'
import { axisRange, piecesIn, pointAt, pointsIn, stopByKey, stopsIn, type ColoredLine, type HistoryPoint, type Period } from '@/completionHistory'
import CompletionDayInfo from '@/components/CompletionDayInfo.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useElementWidth } from '@/composables/useElementWidth'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { lines, period, history } = defineProps<{
  lines: readonly ColoredLine[]
  period: Period
  history: CompletionHistory
}>()

/** The day whose info is shown */
const day = defineModel<Day | null>('day', { required: true })

const { t } = useI18n()
const { formatAxisPercent } = useNumberFormat()
const { formatMonthOfYear, formatShortDayOfYear, formatWrittenDay } = useDateFormat()

// --- Layout ---

const MARGIN = { top: 14, right: 14, bottom: 26, left: 48 }
const NARROW = 500

const container = useTemplateRef('container')
const containerWidth = useElementWidth(container)
const width = computed(() => Math.max(containerWidth.value, 260))
const narrow = computed(() => width.value < NARROW)
const height = computed(() => (narrow.value ? 260 : 340))
const right = computed(() => width.value - MARGIN.right)
const bottom = computed(() => height.value - MARGIN.bottom)

const x = computed(() => scaleUtc([dateOf(period.from), dateOf(period.to)], [MARGIN.left, right.value]))
const y = computed(() => {
  const completions = lines.flatMap(({ points }) => pointsIn(points, period).map(({ completion }) => completion))
  return scaleLinear(axisRange(completions), [bottom.value, MARGIN.top]).nice(5)
})

// --- Axes ---

/** From more days than this on, the ticks are years, or months */
const YEARS_FROM = 900
const MONTHS_FROM = 200
const YEAR_WIDTH = 45
const TICK_WIDTH = 100

const xTicks = computed(() => {
  const length = utcDay.count(dateOf(period.from), dateOf(period.to))
  const plotWidth = right.value - MARGIN.left
  const years = Math.max(1, Math.ceil((length / 365) * (YEAR_WIDTH / plotWidth)))
  const dates = length > YEARS_FROM ? x.value.ticks(utcYear.every(years) ?? utcYear) : x.value.ticks(Math.max(2, Math.floor(plotWidth / TICK_WIDTH)))
  return dates.map((date) => {
    const tick = dayOf(date)
    const position = x.value(date)
    return {
      tick,
      position,
      text: length > YEARS_FROM ? String(yearOf(tick)) : length > MONTHS_FROM ? formatMonthOfYear(tick) : formatShortDayOfYear(tick),
      // Not beyond the ends of the chart
      anchor: position > right.value - 28 ? 'end' : position < MARGIN.left + 20 ? 'start' : 'middle',
    }
  })
})
const yTicks = computed(() => y.value.ticks(5))

// --- Lines ---

const steps = computed(() =>
  linePath<HistoryPoint>()
    .x((point) => x.value(dateOf(point.day)))
    .y((point) => y.value(point.completion))
    .curve(curveStepAfter),
)
const pieces = computed(() =>
  lines.flatMap((line) =>
    piecesIn(line, period, history.uncertain_points).map(({ uncertain, points }) => ({ uncertain, color: line.color, path: steps.value(points) ?? '' })),
  ),
)

// --- The shown day ---

const svg = useTemplateRef('svg')
const stops = computed(() => stopsIn(lines, period))
const stopPositions = computed(() => stops.value.map((stop) => x.value(dateOf(stop))))
/** So close to a stop (px) the pointer snaps to it: a single day is often narrower than a pixel */
const SNAP = 8

function onPointer(event: PointerEvent): void {
  if (!svg.value) return
  const position = Math.max(MARGIN.left, Math.min(right.value, event.clientX - svg.value.getBoundingClientRect().left))
  const nearest = bisectCenter(stopPositions.value, position)
  const distance = Math.abs((stopPositions.value[nearest] ?? Infinity) - position)
  day.value = distance < SNAP ? (stops.value[nearest] ?? null) : dayOf(utcDay.round(x.value.invert(position)))
}
/** Pointer or focus are gone. Below the chart the info stays: without it the page would move under the finger. */
function onLeave(): void {
  if (!narrow.value) day.value = null
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') day.value = null
  const stop = stopByKey(stops.value, day.value, event.key)
  if (stop === null) return
  event.preventDefault()
  day.value = stop
}

const dayPosition = computed(() => (day.value === null ? 0 : x.value(dateOf(day.value))))
const dots = computed(() =>
  lines.flatMap(({ points, color }) => {
    const point = day.value === null ? null : pointAt(points, day.value)
    return point ? [{ color, position: y.value(point.completion) }] : []
  }),
)

const INFO_GAP = 14
/** On the side of the day with more room */
const infoStyle = computed(() => {
  if (narrow.value) return {}
  const position = dayPosition.value
  return position < width.value / 2
    ? { left: `${position + INFO_GAP}px`, maxWidth: `min(20rem, ${width.value - position - INFO_GAP}px)` }
    : { right: `${width.value - position + INFO_GAP}px`, maxWidth: `min(20rem, ${position - INFO_GAP}px)` }
})
</script>

<template>
  <div ref="container" class="position-relative">
    <svg
      ref="svg"
      :width="width"
      :height="height"
      role="application"
      :aria-roledescription="t('progress.chart.role')"
      :aria-label="t('progress.chart.label', { from: formatWrittenDay(period.from), to: formatWrittenDay(period.to) })"
      tabindex="0"
      class="chart d-block"
      @pointerdown="onPointer"
      @pointermove="onPointer"
      @pointerleave="onLeave"
      @keydown="onKeydown"
      @blur="onLeave"
    >
      <g aria-hidden="true">
        <g class="grid">
          <line v-for="tick in yTicks" :key="tick" :x1="MARGIN.left" :x2="right" :y1="y(tick)" :y2="y(tick)" />
        </g>
        <g class="axis-text">
          <text v-for="tick in yTicks" :key="tick" :x="MARGIN.left - 8" :y="y(tick)" text-anchor="end" dominant-baseline="middle">
            {{ formatAxisPercent(tick / 100) }}
          </text>
          <text v-for="{ tick, position, text, anchor } in xTicks" :key="tick" :x="position" :y="height - 7" :text-anchor="anchor">{{ text }}</text>
        </g>
        <path v-for="(piece, index) in pieces" :key="index" :d="piece.path" class="line" :class="{ uncertain: piece.uncertain }" :style="{ stroke: piece.color }" />
        <g v-if="day !== null">
          <line class="cross" :x1="dayPosition" :x2="dayPosition" :y1="MARGIN.top" :y2="bottom" />
          <circle v-for="(dot, index) in dots" :key="index" class="dot" :cx="dayPosition" :cy="dot.position" r="4.5" :style="{ fill: dot.color }" />
        </g>
      </g>
    </svg>
    <!-- Always there, so that screen readers notice when its content changes -->
    <div role="status">
      <div v-if="day !== null" class="info border rounded px-2 py-2" :class="narrow ? 'mt-2 bg-body-tertiary' : 'beside bg-body shadow'" :style="infoStyle">
        <CompletionDayInfo v-for="line in lines" :key="line.accountId ?? 0" :line="line" :day="day" :history="history" />
      </div>
      <div v-else-if="narrow" class="info border rounded px-2 py-2 mt-2 bg-body-tertiary text-body-secondary">{{ t('progress.chart.tap') }}</div>
    </div>
  </div>
</template>

<style scoped>
.chart {
  max-width: 100%;
  touch-action: pan-y;
}
.chart:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}
/* Chromium outlines an SVG after a click, too */
.chart:focus:not(:focus-visible) {
  outline: none;
}
.grid line {
  stroke: var(--bs-border-color);
  stroke-width: 1;
}
.axis-text text {
  fill: var(--bs-secondary-color);
  font-size: 0.75rem;
}
.line {
  fill: none;
  stroke-width: 2;
  stroke-linejoin: round;
}
.line.uncertain {
  stroke-dasharray: 5 4;
}
.cross {
  stroke: var(--bs-secondary-color);
  stroke-width: 1;
}
.dot {
  stroke: var(--bs-body-bg);
  stroke-width: 2;
}
.info {
  font-size: 0.84rem;
}
.info.beside {
  position: absolute;
  top: 0;
  z-index: 3;
  width: max-content;
  pointer-events: none;
}
</style>
