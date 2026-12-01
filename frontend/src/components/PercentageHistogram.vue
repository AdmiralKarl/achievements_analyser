<script setup lang="ts">
/**
 * Bar chart of the achievements by global unlock rate.
 *
 * The API sends fine bins (bin_width, e.g. 1 %); the chart merges them into the chosen width, so switching
 * needs no new request. d3 only computes the scales and tick values; Vue draws the SVG. Colors come from
 * Bootstrap's CSS variables (scoped style below), so the dark mode needs nothing extra.
 */
import { scaleLinear } from 'd3'
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type { PercentageDistribution } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'

const props = defineProps<{ distribution: PercentageDistribution }>()

const { t } = useI18n()
const { formatNumber, formatShare, formatAxisPercent } = useNumberFormat()
const id = useId()

// --- Choices, remembered by the browser like language and color mode ---

const WIDTHS = [1, 5, 10] as const
const DEFAULT_WIDTH = 5
const Y_MODES = ['count', 'share'] as const
type YMode = (typeof Y_MODES)[number]
const VIEWS = ['chart', 'table'] as const
type View = (typeof VIEWS)[number]
const WIDTH_KEY = 'achievement-histogram-width'
const Y_MODE_KEY = 'achievement-histogram-y'
const VIEW_KEY = 'achievement-histogram-view'

/** Only widths the API's bins add up to exactly */
const widths = computed(() => WIDTHS.filter((width) => width % props.distribution.bin_width === 0))

const storedWidth = Number(localStorage.getItem(WIDTH_KEY))
const width = ref<number>(storedWidth || DEFAULT_WIDTH)
const storedYMode = localStorage.getItem(Y_MODE_KEY)
const yMode = ref<YMode>((Y_MODES as readonly (string | null)[]).includes(storedYMode) ? (storedYMode as YMode) : 'count')

// A stored width the current answer cannot show (other bin_width) falls back without overwriting the choice
const shownWidth = computed(() =>
  widths.value.includes(width.value as (typeof WIDTHS)[number]) ? width.value : (widths.value[0] ?? props.distribution.bin_width),
)
watch(width, (value) => localStorage.setItem(WIDTH_KEY, String(value)))
watch(yMode, (value) => localStorage.setItem(Y_MODE_KEY, value))
const storedView = localStorage.getItem(VIEW_KEY)
const view = ref<View>((VIEWS as readonly (string | null)[]).includes(storedView) ? (storedView as View) : 'chart')
watch(view, (value) => localStorage.setItem(VIEW_KEY, value))

// --- Data ---

interface Bin {
  from: number
  to: number
  count: number
  share: number
}

const total = computed(() => props.distribution.counts.reduce((sum, count) => sum + count, 0))

const bins = computed<Bin[]>(() => {
  const perBin = shownWidth.value / props.distribution.bin_width
  const result: Bin[] = []
  for (let start = 0; start < props.distribution.counts.length; start += perBin) {
    const count = props.distribution.counts.slice(start, start + perBin).reduce((sum, value) => sum + value, 0)
    const from = start * props.distribution.bin_width
    result.push({ from, to: from + shownWidth.value, count, share: total.value ? count / total.value : 0 })
  }
  return result
})

/** The table view in columns of 10 rows side by side (1 %: 10 columns, 5 %: 2, 10 %: 1); they wrap when narrow */
const TABLE_ROWS = 10
const tableColumns = computed(() => {
  const columns: Bin[][] = []
  for (let start = 0; start < bins.value.length; start += TABLE_ROWS) {
    columns.push(bins.value.slice(start, start + TABLE_ROWS))
  }
  return columns
})

const value = (bin: Bin) => (yMode.value === 'count' ? bin.count : bin.share)

// --- Layout ---

const HEIGHT = 320
const MARGIN = { top: 12, right: 12, bottom: 44, left: 64 }
const GAP = 2 // surface gap between neighboring bars
const RADIUS = 4 // rounded top of a bar, square at the baseline

const container = ref<HTMLElement | null>(null)
const chartWidth = ref(600)
const resizeObserver = new ResizeObserver(([entry]) => {
  if (entry) chartWidth.value = Math.max(entry.contentRect.width, 240)
})
// The container only exists while the chart is shown, not in the table view
watch(container, (element, previous) => {
  if (previous) resizeObserver.unobserve(previous)
  if (element) resizeObserver.observe(element)
})
onBeforeUnmount(() => resizeObserver.disconnect())

const plotBottom = HEIGHT - MARGIN.bottom
const x = computed(() => scaleLinear().domain([0, 100]).range([MARGIN.left, chartWidth.value - MARGIN.right]))
const y = computed(() => {
  const max = Math.max(...bins.value.map(value))
  return scaleLinear()
    .domain([0, max || 1])
    .nice()
    .range([plotBottom, MARGIN.top])
})

const xTicks = computed(() => (chartWidth.value < 480 ? [0, 20, 40, 60, 80, 100] : [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]))
const yTicks = computed(() => {
  const ticks = y.value.ticks(5)
  // Counts are whole numbers: no 0.5 achievements on the axis
  return yMode.value === 'count' ? ticks.filter(Number.isInteger) : ticks
})
const formatY = (tick: number) => (yMode.value === 'count' ? formatNumber(tick) : formatAxisPercent(tick))

/** Path of a bar with a rounded top; empty for a bar of height 0 */
function barPath(bin: Bin): string {
  const left = x.value(bin.from) + GAP / 2
  const barWidth = Math.max(x.value(bin.to) - x.value(bin.from) - GAP, 1)
  const top = y.value(value(bin))
  const height = plotBottom - top
  if (height <= 0) return ''
  const r = Math.min(RADIUS, barWidth / 2, height)
  const right = left + barWidth
  return `M${left},${plotBottom}V${top + r}Q${left},${top} ${left + r},${top}H${right - r}Q${right},${top} ${right},${top + r}V${plotBottom}Z`
}

// --- Tooltip: the whole column is the hit target, the arrow keys move it for the keyboard ---

const active = ref<number | null>(null)
const activeBin = computed(() => (active.value === null ? null : (bins.value[active.value] ?? null)))
watch(shownWidth, () => (active.value = null))

function rangeText(bin: Bin): string {
  return t('games.distribution.range', { from: formatNumber(bin.from), to: formatNumber(bin.to) })
}
function tooltipText(bin: Bin): string {
  const achievements = t('games.distribution.achievements', { count: formatNumber(bin.count) }, bin.count)
  return `${rangeText(bin)}: ${achievements} (${formatShare(bin.share)})`
}

const tooltipStyle = computed(() => {
  const bin = activeBin.value
  if (!bin) return {}
  const center = (x.value(bin.from) + x.value(bin.to)) / 2
  // Keep it inside the chart: anchored left, centered or right depending on where the bar is
  const shift = center < chartWidth.value * 0.2 ? '0%' : center > chartWidth.value * 0.8 ? '-100%' : '-50%'
  return { left: `${center}px`, top: `${Math.min(y.value(value(bin)), plotBottom - 24)}px`, transform: `translate(${shift}, calc(-100% - 8px))` }
})

function onKeydown(event: KeyboardEvent): void {
  const last = bins.value.length - 1
  const moves: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, Home: -Infinity, End: Infinity }
  const step = moves[event.key]
  if (step === undefined) return
  event.preventDefault()
  active.value = Math.min(Math.max((active.value ?? (step > 0 ? -1 : last + 1)) + step, 0), last)
}
</script>

<template>
  <div>
    <div class="d-flex flex-wrap gap-3 mb-3">
      <div class="btn-group btn-group-sm" role="group" :aria-label="t('games.distribution.binWidth')">
        <template v-for="option in widths" :key="option">
          <input :id="`${id}-w${option}`" v-model="width" type="radio" class="btn-check" :value="option" :name="`${id}-width`" />
          <label class="btn btn-outline-secondary" :for="`${id}-w${option}`">{{ t('games.distribution.width', { width: formatNumber(option) }) }}</label>
        </template>
      </div>
      <!-- The table shows count and share at once -->
      <div v-if="view === 'chart'" class="btn-group btn-group-sm" role="group" :aria-label="t('games.distribution.yAxis')">
        <template v-for="option in Y_MODES" :key="option">
          <input :id="`${id}-y${option}`" v-model="yMode" type="radio" class="btn-check" :value="option" :name="`${id}-y`" />
          <label class="btn btn-outline-secondary" :for="`${id}-y${option}`">{{ t(`games.distribution.${option}`) }}</label>
        </template>
      </div>
      <div class="btn-group btn-group-sm" role="group" :aria-label="t('games.distribution.view')">
        <template v-for="option in VIEWS" :key="option">
          <input :id="`${id}-v${option}`" v-model="view" type="radio" class="btn-check" :value="option" :name="`${id}-view`" />
          <label class="btn btn-outline-secondary" :for="`${id}-v${option}`">{{ t(`games.distribution.${option}`) }}</label>
        </template>
      </div>
    </div>

    <div v-if="view === 'chart'" ref="container" class="position-relative">
      <svg
        :width="chartWidth"
        :height="HEIGHT"
        role="img"
        :aria-label="t('games.distribution.title')"
        tabindex="0"
        class="histogram d-block"
        @keydown="onKeydown"
        @blur="active = null"
        @pointerleave="active = null"
      >
        <g class="grid">
          <line v-for="tick in yTicks" :key="tick" :x1="MARGIN.left" :x2="chartWidth - MARGIN.right" :y1="y(tick)" :y2="y(tick)" />
        </g>
        <g class="axis-text">
          <text v-for="tick in yTicks" :key="tick" :x="MARGIN.left - 8" :y="y(tick)" text-anchor="end" dominant-baseline="middle">
            {{ formatY(tick) }}
          </text>
          <text v-for="tick in xTicks" :key="tick" :x="x(tick)" :y="plotBottom + 16" text-anchor="middle">{{ formatNumber(tick) }}</text>
          <text :x="(MARGIN.left + chartWidth - MARGIN.right) / 2" :y="HEIGHT - 4" text-anchor="middle">
            {{ t('games.distribution.xLabel') }}
          </text>
        </g>
        <g>
          <path v-for="(bin, index) in bins" :key="bin.from" :d="barPath(bin)" class="bar" :class="{ active: index === active }" />
        </g>
        <line class="baseline" :x1="MARGIN.left" :x2="chartWidth - MARGIN.right" :y1="plotBottom" :y2="plotBottom" />
        <g>
          <rect
            v-for="(bin, index) in bins"
            :key="bin.from"
            :x="x(bin.from)"
            :y="MARGIN.top"
            :width="x(bin.to) - x(bin.from)"
            :height="plotBottom - MARGIN.top"
            class="hit"
            @pointerenter="active = index"
          />
        </g>
      </svg>
      <div v-if="activeBin" class="chart-tooltip small bg-body border rounded shadow-sm px-2 py-1" :style="tooltipStyle" role="status">
        {{ tooltipText(activeBin) }}
      </div>
    </div>

    <div v-else class="table-columns">
      <table v-for="column in tableColumns" :key="column[0]?.from" class="table table-sm">
        <thead>
          <tr>
            <th scope="col">{{ t('games.distribution.xLabel') }}</th>
            <th scope="col" class="text-end">{{ t('games.distribution.count') }}</th>
            <th scope="col" class="text-end">{{ t('games.distribution.share') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="bin in column" :key="bin.from">
            <td>{{ rangeText(bin) }}</td>
            <td class="text-end">{{ formatNumber(bin.count) }}</td>
            <td class="text-end">{{ formatShare(bin.share) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.histogram {
  max-width: 100%;
  touch-action: pan-y;
}
.histogram:focus-visible {
  outline: 2px solid var(--bs-focus-ring-color);
  outline-offset: 2px;
}
.bar {
  fill: var(--bs-primary);
}
.bar.active {
  opacity: 0.75;
}
.hit {
  fill: transparent;
}
.grid line {
  stroke: var(--bs-border-color-translucent);
  stroke-width: 1;
}
.baseline {
  stroke: var(--bs-border-color);
  stroke-width: 1;
}
.axis-text text {
  fill: var(--bs-secondary-color);
  font-size: 0.75rem;
}
.table-columns {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr));
  column-gap: 1.5rem;
}
.chart-tooltip {
  position: absolute;
  pointer-events: none;
  white-space: nowrap;
}
</style>
