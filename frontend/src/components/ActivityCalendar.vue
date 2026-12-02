<script setup lang="ts">
/**
 * When an account unlocked its achievements (T10, PLAN_frontend/prototyp_T10.html): small bars per year, key figures and
 * one band of fields in the style of activitymap, weeks from left to right and weekdays from top to bottom.
 *
 * - One year: every field is a day, its color the number of unlocks.
 * - All years (default): every field is a weekday in one of 52 fixed weeks, its color in how many of the years the
 *   account was active then. So one sees when in the year somebody plays, e.g. only at Christmas.
 * - With a single year there is nothing to sum up: no bars and no "all years".
 * - A click on a field with unlocks chooses it for the list below (v-model:pick), a second one lets go of it.
 * - With the keyboard the arrow keys move over the fields, Enter or the space bar chooses.
 *
 * All computing is in activityCalendar.ts; Vue draws the SVG. The colors are --app-activity-0 to -5 in theme.css.
 */
import { max } from 'd3'
import { computed, onMounted, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import {
  activityFigures,
  allYearsFields,
  DAY_LEVEL_STARTS,
  dayOf,
  fixedWeekBounds,
  monthColumns,
  samePick,
  SHARE_LEVEL_ENDS,
  today,
  WEEKDAYS,
  yearFields,
  type CalendarPick,
  type DayField,
  type WeekdayField,
} from '@/activityCalendar'
import type { DayCount } from '@/api/types'
import StatCard from '@/components/StatCard.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'

const { days, undated, years } = defineProps<{
  /** Days with unlocks, earliest first; at least one */
  days: readonly DayCount[]
  /** Unlocks without a time, which are in no field */
  undated: number
  /** Every year to choose from with its unlocks, earliest first */
  years: readonly { year: number; count: number }[]
}>()

/** null: all years; with a single year never null */
const year = defineModel<number | null>('year', { required: true })
const pick = defineModel<CalendarPick | null>('pick', { required: true })

const { t } = useI18n()
const { formatNumber, formatAverage, formatAxisPercent } = useNumberFormat()
const { formatDay, formatLongDay, formatDayOfYear, formatMonth, formatWeekday } = useDateFormat()
const id = useId()

const severalYears = computed(() => years.length > 1)
const yearIndex = computed(() => years.findIndex((entry) => entry.year === year.value))

/** The arrows next to the choice: from "all years" back to the latest one */
const previousYear = computed(() => (yearIndex.value === -1 ? years.at(-1) : years[yearIndex.value - 1])?.year ?? null)
const nextYear = computed(() => (yearIndex.value === -1 ? null : (years[yearIndex.value + 1]?.year ?? null)))

// --- Years ---

const BAR_HEIGHT = 48
const mostPerYear = computed(() => max(years, ({ count }) => count) || 1)
const barHeight = (count: number) => (count ? Math.max(2, (count / mostPerYear.value) * BAR_HEIGHT) : 0)
const yearTitle = (entry: { year: number; count: number }) => `${entry.year}: ${unlocksText(entry.count)}`

// On a phone the bars scroll; the latest years are the interesting ones
const yearBars = ref<HTMLElement | null>(null)
onMounted(() => yearBars.value?.scrollTo({ left: yearBars.value.scrollWidth }))

// --- Key figures ---

const unlocksText = (count: number) => t('feed.count', { count: formatNumber(count) }, count)

const tiles = computed(() => {
  const figures = activityFigures(days, year.value)
  const { best, streak } = figures
  // Unlocks without a time belong to no year
  const withUndated = undated > 0 && (year.value === null || !severalYears.value)
  return [
    {
      key: 'unlocks',
      label: year.value === null ? t('activity.figures.unlocks') : t('activity.figures.unlocksInYear', { year: String(year.value) }),
      value: formatNumber(figures.unlocks),
      sub: withUndated ? t('activity.figures.undated', { count: formatNumber(undated) }) : null,
    },
    {
      key: 'activeDays',
      label: t('activity.figures.activeDays'),
      value: formatNumber(figures.activeDays),
      sub: figures.activeDays ? t('activity.figures.perActiveDay', { average: formatAverage(figures.unlocks / figures.activeDays) }) : null,
    },
    {
      key: 'bestDay',
      label: t('activity.figures.bestDay'),
      value: best ? formatNumber(best.count) : '–',
      sub: best ? formatDay(best.day) : null,
    },
    {
      key: 'streak',
      label: t('activity.figures.streak'),
      value: streak ? t('activity.figures.streakDays', { count: formatNumber(streak.days) }, streak.days) : '–',
      sub: streak ? t('activity.figures.streakUntil', { date: formatDay(streak.last) }) : null,
    },
  ]
})

// --- Fields ---

const CELL = 16
const STEP = CELL + 2
const LEFT = 26
const TOP = 20
const HEIGHT = TOP + 7 * STEP
/** Every other weekday has its name at the left */
const NAMED_WEEKDAYS = WEEKDAYS.filter((weekday) => weekday % 2 === 1)

const fields = computed<(DayField | WeekdayField)[]>(() =>
  year.value === null ? allYearsFields(days, today()) : yearFields(days, year.value, today()),
)
const months = computed(() => monthColumns(year.value))
const width = computed(() => LEFT + ((max(fields.value, ({ column }) => column) ?? 0) + 1) * STEP)
// Below this width the band scrolls instead of getting too small for a finger
const minWidth = computed(() => `${Math.round(width.value * 0.8)}px`)

/** January 1, 2024 was a Monday */
const weekdayName = (weekday: number) => formatWeekday(dayOf(new Date(Date.UTC(2024, 0, weekday))))

function fieldText(field: DayField | WeekdayField): string {
  if ('day' in field) {
    const unlocks = field.future ? t('activity.field.future') : field.count ? unlocksText(field.count) : t('activity.field.nothing')
    return `${formatLongDay(field.day)}: ${unlocks}`
  }
  const { first, last } = fixedWeekBounds(field.week)
  const when = t('activity.field.week', { weekday: weekdayName(field.weekday), from: formatDayOfYear(first), to: formatDayOfYear(last) })
  if (!field.activeYears) return `${when}: ${t('activity.field.never')}`
  const active = t('activity.field.years', { active: formatNumber(field.activeYears), years: formatNumber(field.years) }, field.years)
  return `${when}: ${active} (${unlocksText(field.count)})`
}

function choose(field: DayField | WeekdayField): void {
  if (field.count) pick.value = samePick(field.pick, pick.value) ? null : field.pick
}

// --- Tooltip: for the pointer and for the arrow keys ---

const scroller = ref<HTMLElement | null>(null)
const svg = ref<SVGSVGElement | null>(null)
const active = ref<number | null>(null)
const activeField = computed(() => (active.value === null ? null : (fields.value[active.value] ?? null)))
watch(year, () => (active.value = null))

/** One listener for all fields: which one is at the pointer */
function indexAt(event: Event): number | null {
  const index = (event.target as Element).getAttribute('data-index')
  return index === null ? null : Number(index)
}
function onPointer(event: PointerEvent): void {
  active.value = indexAt(event)
}
function onClick(event: MouseEvent): void {
  active.value = indexAt(event)
  if (activeField.value) choose(activeField.value)
}

/** The tooltip is outside the scrolled part, so that this does not cut it off: it has to follow the scrolling */
const scrolled = ref(0)
const tooltipStyle = computed(() => {
  const field = activeField.value
  if (!field || !svg.value || !scroller.value) return {}
  const scale = svg.value.getBoundingClientRect().width / width.value
  const center = (LEFT + field.column * STEP + CELL / 2) * scale - scrolled.value
  // Keep it inside the visible part: anchored left, centered or right depending on where the field is
  const position = center / scroller.value.clientWidth
  const shift = position < 0.3 ? '0%' : position > 0.7 ? '-100%' : '-50%'
  return { left: `${center}px`, top: `${(TOP + (field.row + 1) * STEP) * scale + 4}px`, transform: `translateX(${shift})` }
})

const MOVES: Record<string, [columns: number, rows: number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }

function onKeydown(event: KeyboardEvent): void {
  if ((event.key === 'Enter' || event.key === ' ') && activeField.value) {
    event.preventDefault()
    choose(activeField.value)
    return
  }
  const move = MOVES[event.key]
  if (!move) return
  event.preventDefault()
  const index = active.value === null ? startIndex() : active.value + move[0] * 7 + move[1]
  if (!fields.value[index]) return
  active.value = index
  svg.value?.querySelector(`[data-index="${index}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}
/** The first key goes to the chosen field, else to the first one with unlocks */
function startIndex(): number {
  const chosen = fields.value.findIndex((field) => samePick(field.pick, pick.value))
  return chosen !== -1 ? chosen : Math.max(0, fields.value.findIndex((field) => field.count > 0))
}

// --- Legend ---

const legend = computed(() => {
  if (year.value === null) {
    const steps = SHARE_LEVEL_ENDS.map((share) => t('activity.legend.upTo', { percent: formatAxisPercent(share) }))
    return { title: t('activity.legend.share'), labels: [t('activity.legend.never'), ...steps, t('activity.legend.more')] }
  }
  const steps = DAY_LEVEL_STARTS.map((start, index) => {
    const next = DAY_LEVEL_STARTS[index + 1]
    if (next === undefined) return t('activity.legend.from', { count: formatNumber(start) })
    return next - start === 1 ? formatNumber(start) : `${formatNumber(start)}–${formatNumber(next - 1)}`
  })
  return { title: t('activity.legend.perDay'), labels: [formatNumber(0), ...steps] }
})

const label = computed(() => (year.value === null ? t('activity.labelAll') : t('activity.labelYear', { year: String(year.value) })))
const isDimmed = (field: DayField | WeekdayField) => 'future' in field && field.future
</script>

<template>
  <section class="card">
    <div class="card-header d-flex flex-wrap align-items-center gap-2">
      <h2 class="h6 mb-0 me-auto"><i class="bi bi-calendar3 me-2" aria-hidden="true"></i>{{ t('activity.title') }}</h2>
      <div class="input-group input-group-sm w-auto">
        <button
          type="button"
          class="btn btn-outline-secondary"
          :aria-label="t('activity.previousYear')"
          :title="t('activity.previousYear')"
          :disabled="!severalYears || previousYear === null"
          @click="year = previousYear"
        >
          <i class="bi bi-chevron-left" aria-hidden="true"></i>
        </button>
        <select v-model="year" class="form-select" :aria-label="t('activity.year')">
          <option v-if="severalYears" :value="null">{{ t('activity.allYears') }}</option>
          <option v-for="entry in [...years].reverse()" :key="entry.year" :value="entry.year">{{ entry.year }}</option>
        </select>
        <button
          type="button"
          class="btn btn-outline-secondary"
          :aria-label="t('activity.nextYear')"
          :title="t('activity.nextYear')"
          :disabled="nextYear === null"
          @click="year = nextYear"
        >
          <i class="bi bi-chevron-right" aria-hidden="true"></i>
        </button>
      </div>
    </div>

    <div class="card-body">
      <div v-if="severalYears" ref="yearBars" class="year-bars mb-3" role="group" :aria-label="t('activity.perYear')">
        <button
          v-for="entry in years"
          :key="entry.year"
          type="button"
          class="year-bar"
          :class="{ on: entry.year === year }"
          :aria-pressed="entry.year === year"
          :aria-label="yearTitle(entry)"
          :title="yearTitle(entry)"
          @click="year = entry.year === year ? null : entry.year"
        >
          <span class="num">{{ formatNumber(entry.count) }}</span>
          <span class="bar" :style="{ height: `${barHeight(entry.count)}px` }"></span>
          <span class="name">{{ entry.year }}</span>
        </button>
      </div>

      <div class="row g-2 mb-3">
        <div v-for="tile in tiles" :key="tile.key" class="col-6 col-lg-3">
          <StatCard :label="tile.label" :value="tile.value" :sub="tile.sub" />
        </div>
      </div>

      <div class="position-relative mb-2">
        <div ref="scroller" class="scroller" @scroll="scrolled = ($event.target as HTMLElement).scrollLeft">
          <svg
            ref="svg"
            :viewBox="`0 0 ${width} ${HEIGHT}`"
            :style="{ minWidth }"
            class="calendar d-block w-100"
            role="img"
            tabindex="0"
            :aria-label="label"
            :aria-describedby="activeField ? `${id}-tooltip` : undefined"
            @pointermove="onPointer"
            @pointerleave="active = null"
            @click="onClick"
            @keydown="onKeydown"
            @blur="active = null"
          >
            <text v-for="entry in months" :key="entry.month" :x="LEFT + entry.column * STEP" y="13">{{ formatMonth(entry.month) }}</text>
            <text v-for="weekday in NAMED_WEEKDAYS" :key="weekday" x="0" :y="TOP + (weekday - 1) * STEP + 12">{{ weekdayName(weekday) }}</text>
            <rect
              v-for="(field, index) in fields"
              :key="index"
              :data-index="index"
              :x="LEFT + field.column * STEP"
              :y="TOP + field.row * STEP"
              :width="CELL"
              :height="CELL"
              rx="2"
              :class="[`level-${field.level}`, { future: isDimmed(field), filled: field.count > 0, active: index === active, picked: samePick(field.pick, pick) }]"
            />
          </svg>
        </div>
        <div v-if="activeField" :id="`${id}-tooltip`" class="chart-tooltip small bg-body border rounded shadow-sm px-2 py-1" :style="tooltipStyle" role="status">
          {{ fieldText(activeField) }}
        </div>
      </div>

      <div class="legend small text-body-secondary">
        {{ legend.title }}
        <span v-for="(text, level) in legend.labels" :key="level"><i :class="`level-${level}`" aria-hidden="true"></i>{{ text }}</span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.year-bars {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  overflow-x: auto;
}

.year-bar {
  all: unset;
  cursor: pointer;
  box-sizing: border-box;
  flex: 1 0 2.6rem;
  max-width: 5rem;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  padding: 2px;
  border-radius: var(--bs-border-radius-sm);
  font-size: 0.72rem;
  color: var(--bs-secondary-color);
}

.year-bar .bar {
  width: 100%;
  background-color: var(--app-activity-3);
  border-radius: 3px 3px 0 0;
}

.year-bar .name {
  width: 100%;
  text-align: center;
  border-top: 1px solid var(--bs-border-color);
}

.year-bar:hover,
.year-bar.on {
  color: var(--bs-body-color);
  background-color: var(--bs-tertiary-bg);
}

.year-bar.on .bar {
  background-color: var(--app-activity-4);
}

.year-bar.on .name {
  font-weight: 700;
}

.year-bar:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: -2px;
}

.scroller {
  overflow-x: auto;
}

.calendar text {
  font-size: 11px;
  fill: var(--bs-secondary-color);
}

.calendar:focus-visible {
  outline: 2px solid var(--bs-focus-ring-color);
  outline-offset: -2px;
}

.level-0 {
  --level: var(--app-activity-0);
}
.level-1 {
  --level: var(--app-activity-1);
}
.level-2 {
  --level: var(--app-activity-2);
}
.level-3 {
  --level: var(--app-activity-3);
}
.level-4 {
  --level: var(--app-activity-4);
}
.level-5 {
  --level: var(--app-activity-5);
}

.calendar rect {
  fill: var(--level);
}

.calendar .future {
  opacity: 0.35;
}

.calendar .filled {
  cursor: pointer;
}

.calendar .active {
  stroke: var(--bs-body-color);
  stroke-width: 1.5;
}

.calendar .picked {
  stroke: var(--app-watch-color);
  stroke-width: 2.5;
}

.chart-tooltip {
  position: absolute;
  pointer-events: none;
  white-space: nowrap;
  z-index: 3;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem 0.9rem;
  align-items: center;
}

.legend i {
  display: inline-block;
  width: 0.75rem;
  height: 0.75rem;
  margin-right: 0.3rem;
  border-radius: 2px;
  vertical-align: -1px;
  background-color: var(--level);
}

.num {
  font-variant-numeric: tabular-nums;
}
</style>
