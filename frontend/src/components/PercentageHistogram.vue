<script setup lang="ts">
/**
 * Bar chart of the achievements by global unlock rate, on /games/distribution and in a profile (AccountPercentageHistogram).
 *
 * The API sends fine bins (bin_width 0.1 %, as fine as Steam's values); the chart merges them into the chosen width, so
 * switching needs no new request. d3 only computes the scales and tick values; Vue draws the SVG. Colors come from
 * Bootstrap's CSS variables (scoped style below), so the dark mode needs nothing extra.
 *
 * Zoom as in GamePercentageSwarm (useAxisZoom), plus "only rare" for 0–10 % (Steam calls achievements below 10 % rare).
 * The height follows the shown range. At 0.1 % the bars are thinner than a pixel until zoomed in, only the outline
 * shows, and there is no table: it would have 1000 rows.
 * All bars of one color are a single path: up to 1000 of them are drawn anew in every frame of a zoom.
 *
 * In a profile there are two kinds of achievements, unlocked and open ones. `open` stacks the open ones on top of
 * `distribution` (then the unlocked ones); tooltip and table say "k of n unlocked". Alone, either kind is simply the
 * `distribution`, the open ones with `gray` in their color. The slot `controls` comes before the buttons.
 */
import { scaleLinear } from 'd3'
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'

import type { PercentageDistribution } from '@/api/types'
import { useAxisZoom } from '@/composables/useAxisZoom'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { useI18n } from '@/i18n'
import { RARE_BELOW } from '@/rarity'

const {
  distribution,
  open = null,
  gray = false,
  markRare = false,
  summary = null,
  storageKey = 'achievement-histogram',
  defaultWidth = '5',
} = defineProps<{
  distribution: PercentageDistribution
  /** The open achievements per bin, stacked on those of `distribution` */
  open?: number[] | null
  gray?: boolean
  /** Says how many achievements are rare and gives them another color; not together with `open` or `gray` */
  markRare?: boolean
  /** Line above the chart or table */
  summary?: string | null
  /** What the choices are stored under in the browser; fixed while the chart is shown */
  storageKey?: string
  defaultWidth?: '0.1' | '1' | '5' | '10'
}>()

const { t } = useI18n()
const { formatNumber, formatShare, formatSteamPercent, formatAxisPercent } = useNumberFormat()
const id = useId()

// --- Choices, remembered by the browser like language and color mode ---

const WIDTHS = ['0.1', '1', '5', '10'] as const
type Width = (typeof WIDTHS)[number]
const FINEST: Width = '0.1'
const Y_MODES = ['count', 'share'] as const
const VIEWS = ['chart', 'table'] as const
type View = (typeof VIEWS)[number]

const width = useStoredChoice<Width>(`${storageKey}-width`, WIDTHS, defaultWidth)
const yMode = useStoredChoice(`${storageKey}-y`, Y_MODES, 'count')
const view = useStoredChoice<View>(`${storageKey}-view`, VIEWS, 'chart')
/** The finest width has no table; the stored choice stays for the other widths */
const shownView = computed<View>(() => (width.value === FINEST ? 'chart' : view.value))

// --- Data ---

interface Bin {
  from: number
  to: number
  /** With `open`: both kinds together */
  count: number
  /** Of all achievements in the chart */
  share: number
  /** Only differs from count with `open` */
  unlocked: number
}

const sumOf = (counts: readonly number[]) => counts.reduce((sum, count) => sum + count, 0)
const total = computed(() => sumOf(distribution.counts) + sumOf(open ?? []))

/** Whole tenths of a percent: 0.1 is no exact float, so 5 % 0.1 is not 0 and 3 * 0.1 is not 0.3 */
const tenths = (percent: number) => Math.round(percent * 10)

const bins = computed<Bin[]>(() => {
  const { counts, bin_width: fineWidth } = distribution
  const perBin = tenths(Number(width.value)) / tenths(fineWidth)
  const result: Bin[] = []
  for (let start = 0; start < counts.length; start += perBin) {
    const unlocked = sumOf(counts.slice(start, start + perBin))
    const count = unlocked + sumOf(open?.slice(start, start + perBin) ?? [])
    const from = (start * tenths(fineWidth)) / 10
    const to = ((start + perBin) * tenths(fineWidth)) / 10
    result.push({ from, to, count, share: total.value ? count / total.value : 0, unlocked })
  }
  return result
})

/** Every width of a bar divides 10 %, so a bar is rare as a whole or not at all */
const isRare = (bin: Bin) => markRare && bin.to <= RARE_BELOW
const rareCount = computed(() => sumOf(bins.value.filter(isRare).map((bin) => bin.count)))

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
/** Height of the lower part of a stacked bar */
const unlockedValue = (bin: Bin) => (bin.unlocked === bin.count ? value(bin) : (value(bin) * bin.unlocked) / bin.count)
/** "60,00 %" of the achievements in the bin are unlocked */
const unlockedShare = (bin: Bin) => (bin.count ? formatShare(bin.unlocked / bin.count) : '–')

// --- Layout ---

const HEIGHT = 320
const MARGIN = { top: 12, right: 12, bottom: 44, left: 64 }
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

// --- Zoom ---

const MAX_ZOOM = 50 // shows 2 %, 20 bars of 0.1 %
const svg = ref<SVGSVGElement | null>(null)
const { x, domain, zoomed, atMaximum, zooming, zoomBy, zoomTo, resetZoom, panTo } = useAxisZoom({
  svg,
  width: chartWidth,
  height: HEIGHT,
  left: MARGIN.left,
  right: MARGIN.right,
  maxZoom: MAX_ZOOM,
})

/** The buttons keep the left end if it is shown: the rare achievements there are what most people zoom in for */
const zoomStep = (factor: number) => zoomBy(factor, domain.value[0] < 0.01 ? 0 : undefined)

const EPSILON = 1e-6 // the zoomed range is not exact, a bar that only touches its end is not in it
const visibleBins = computed(() => bins.value.filter((bin) => bin.to > domain.value[0] + EPSILON && bin.from < domain.value[1] - EPSILON))

const y = computed(() => {
  const max = Math.max(...visibleBins.value.map(value))
  return scaleLinear()
    .domain([0, max || 1])
    .nice()
    .range([plotBottom, MARGIN.top])
})

const xTicks = computed(() => x.value.ticks(chartWidth.value < 480 ? 5 : 10))
const yTicks = computed(() => {
  const ticks = y.value.ticks(5)
  // Counts are whole numbers: no 0.5 achievements on the axis
  return yMode.value === 'count' ? ticks.filter(Number.isInteger) : ticks
})
const formatY = (tick: number) => (yMode.value === 'count' ? formatNumber(tick) : formatAxisPercent(tick))

/** Surface gap between neighboring bars, less for thin ones */
const gap = computed(() => {
  const slot = x.value(Number(width.value)) - x.value(0)
  return slot > 6 ? 2 : slot > 3 ? 1 : 0
})

/** Path of a bar from one height to another, with a rounded top where the bar ends; empty for a height of 0 */
function barPath(bin: Bin, from: number, to: number): string {
  const left = x.value(bin.from) + gap.value / 2
  const barWidth = Math.max(x.value(bin.to) - x.value(bin.from) - gap.value, 1)
  const bottom = y.value(from)
  const top = y.value(to)
  const height = bottom - top
  if (height <= 0) return ''
  const r = to < value(bin) ? 0 : Math.min(RADIUS, barWidth / 2, height)
  const right = left + barWidth
  return `M${left},${bottom}V${top + r}Q${left},${top} ${left + r},${top}H${right - r}Q${right},${top} ${right},${top + r}V${bottom}Z`
}

/** Without `open` the unlocked part is the whole bar */
const pathOf = (shown: readonly Bin[]) => shown.map((bin) => barPath(bin, 0, unlockedValue(bin))).join('')
const barsPath = computed(() => pathOf(visibleBins.value.filter((bin) => !isRare(bin))))
const rarePath = computed(() => pathOf(visibleBins.value.filter(isRare)))
const openPath = computed(() => (open ? visibleBins.value.map((bin) => barPath(bin, unlockedValue(bin), value(bin))).join('') : ''))

// --- Tooltip: the whole column is the hit target, the arrow keys move it for the keyboard ---

const active = ref<number | null>(null)
const activeBin = computed(() => (active.value === null ? null : (bins.value[active.value] ?? null)))
watch(width, () => (active.value = null))

function onPointer(event: PointerEvent): void {
  // While dragging the chart moves, not the pointer over it
  if (zooming.value || !svg.value) {
    active.value = null
    return
  }
  const percent = x.value.invert(event.clientX - svg.value.getBoundingClientRect().left)
  const index = percent < domain.value[0] || percent > domain.value[1] ? -1 : bins.value.findIndex((bin) => percent >= bin.from && percent < bin.to)
  active.value = index === -1 ? null : index
}

function rangeText(bin: Bin): string {
  // A bar of 0.1 % is one value of Steam; only the last one holds two (99.9 % and 100 %)
  if (width.value === FINEST && bin.to < 100) return formatSteamPercent(bin.from)
  return t('games.distribution.range', { from: formatNumber(bin.from), to: formatNumber(bin.to) })
}
function tooltipText(bin: Bin): string {
  if (open) {
    const counts = t('games.distribution.unlockedOf', { unlocked: formatNumber(bin.unlocked), count: formatNumber(bin.count) })
    return `${rangeText(bin)}: ${counts}${bin.count ? ` (${unlockedShare(bin)})` : ''}`
  }
  const achievements = t('games.distribution.achievements', { count: formatNumber(bin.count) }, bin.count)
  return `${rangeText(bin)}: ${achievements} (${formatShare(bin.share)})`
}

const tooltipStyle = computed(() => {
  const bin = activeBin.value
  if (!bin) return {}
  // A bar may be cut off by the zoom
  const center = Math.min(Math.max((x.value(bin.from) + x.value(bin.to)) / 2, MARGIN.left), chartWidth.value - MARGIN.right)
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
  // The first key starts at the end of the shown range it moves away from
  const [firstShown, lastShown] = [visibleBins.value[0], visibleBins.value.at(-1)].map((bin) => (bin ? bins.value.indexOf(bin) : 0)) as [number, number]
  const start = active.value ?? (step > 0 ? firstShown - 1 : lastShown + 1)
  const index = Math.min(Math.max(start + step, 0), last)
  active.value = index
  // Zoomed in, the chart follows the chosen bar
  const bin = bins.value[index]
  if (bin && (bin.from < domain.value[0] - EPSILON || bin.to > domain.value[1] + EPSILON)) panTo((bin.from + bin.to) / 2)
}
</script>

<template>
  <div>
    <div class="d-flex flex-wrap gap-3 mb-2">
      <slot name="controls" />
      <div class="btn-group btn-group-sm" role="group" :aria-label="t('games.distribution.binWidth')">
        <template v-for="option in WIDTHS" :key="option">
          <input :id="`${id}-w${option}`" v-model="width" type="radio" class="btn-check" :value="option" :name="`${id}-width`" />
          <label class="btn btn-outline-secondary" :for="`${id}-w${option}`">{{ formatSteamPercent(Number(option)) }}</label>
        </template>
      </div>
      <!-- The table shows count and share at once -->
      <div v-if="shownView === 'chart'" class="btn-group btn-group-sm" role="group" :aria-label="t('games.distribution.yAxis')">
        <template v-for="option in Y_MODES" :key="option">
          <input :id="`${id}-y${option}`" v-model="yMode" type="radio" class="btn-check" :value="option" :name="`${id}-y`" />
          <label class="btn btn-outline-secondary" :for="`${id}-y${option}`">{{ t(`games.distribution.${option}`) }}</label>
        </template>
      </div>
      <div
        class="btn-group btn-group-sm"
        role="group"
        :aria-label="t('games.distribution.view')"
        :title="width === FINEST ? t('games.distribution.noTable') : undefined"
      >
        <template v-for="option in VIEWS" :key="option">
          <input
            :id="`${id}-v${option}`"
            type="radio"
            class="btn-check"
            :value="option"
            :name="`${id}-view`"
            :checked="shownView === option"
            :disabled="width === FINEST && option === 'table'"
            @change="view = option"
          />
          <label class="btn btn-outline-secondary" :for="`${id}-v${option}`">{{ t(`games.distribution.${option}`) }}</label>
        </template>
      </div>
      <div v-if="shownView === 'chart'" class="btn-group btn-group-sm" role="group" :aria-label="t('games.distribution.zoom')">
        <button type="button" class="btn btn-outline-secondary" :aria-label="t('games.distribution.zoomIn')" :disabled="atMaximum" @click="zoomStep(2)">+</button>
        <button type="button" class="btn btn-outline-secondary" :aria-label="t('games.distribution.zoomOut')" :disabled="!zoomed" @click="zoomStep(0.5)">−</button>
        <button type="button" class="btn btn-outline-secondary" @click="zoomTo(0, RARE_BELOW)">{{ t('games.distribution.onlyRare', { limit: RARE_BELOW }) }}</button>
        <button type="button" class="btn btn-outline-secondary" :disabled="!zoomed" @click="resetZoom">{{ t('games.distribution.zoomReset') }}</button>
      </div>
    </div>

    <p v-if="summary || open" class="small text-body-secondary mb-1">
      {{ summary }}
      <span v-if="open && shownView === 'chart'" class="legend">
        <i class="swatch-unlocked" aria-hidden="true"></i>{{ t('games.distribution.unlocked') }}
        <i class="swatch-open" aria-hidden="true"></i>{{ t('games.distribution.open') }}
      </span>
      <template v-else-if="open">· {{ t('games.distribution.tableHint') }}</template>
    </p>

    <p v-if="markRare" class="small text-body-secondary mb-1 legend">
      <i class="swatch-rare" aria-hidden="true"></i>{{ t('games.distribution.rare', { limit: formatSteamPercent(RARE_BELOW) }) }}
      <strong>{{ formatNumber(rareCount) }}</strong> ({{ formatShare(total ? rareCount / total : 0) }})
      <i class="swatch-unlocked" aria-hidden="true"></i>{{ t('games.distribution.others') }} {{ formatNumber(total - rareCount) }}
    </p>

    <div v-if="shownView === 'chart'" ref="container" class="position-relative">
      <p class="small text-body-secondary mb-1">{{ t('games.distribution.zoomHint') }}</p>
      <svg
        ref="svg"
        :width="chartWidth"
        :height="HEIGHT"
        role="img"
        :aria-label="t('games.distribution.title')"
        tabindex="0"
        class="histogram d-block"
        :class="{ zoomed }"
        @keydown="onKeydown"
        @blur="active = null"
        @pointerdown="onPointer"
        @pointermove="onPointer"
        @pointerleave="active = null"
      >
        <clipPath :id="`${id}-plot`">
          <rect :x="MARGIN.left" y="0" :width="chartWidth - MARGIN.left - MARGIN.right" :height="plotBottom" />
        </clipPath>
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
        <g :clip-path="`url(#${id}-plot)`">
          <rect
            v-if="activeBin"
            class="column"
            :x="x(activeBin.from)"
            :y="MARGIN.top"
            :width="Math.max(x(activeBin.to) - x(activeBin.from), 1)"
            :height="plotBottom - MARGIN.top"
          />
          <path :d="barsPath" class="bar" :class="{ gray }" />
          <path v-if="markRare" :d="rarePath" class="bar rare" />
          <path v-if="open" :d="openPath" class="bar gray" />
        </g>
        <line class="baseline" :x1="MARGIN.left" :x2="chartWidth - MARGIN.right" :y1="plotBottom" :y2="plotBottom" />
      </svg>
      <div v-if="activeBin" class="chart-tooltip small bg-body border rounded shadow-sm px-2 py-1" :style="tooltipStyle" role="status">
        {{ tooltipText(activeBin) }}
      </div>
    </div>

    <div v-else class="table-columns" :class="{ 'mark-rare': markRare }">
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
            <td :class="{ 'rare-cell': isRare(bin) }">{{ rangeText(bin) }}</td>
            <td class="text-end">{{ open ? `${formatNumber(bin.unlocked)} / ${formatNumber(bin.count)}` : formatNumber(bin.count) }}</td>
            <td class="text-end">{{ open ? unlockedShare(bin) : formatShare(bin.share) }}</td>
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
.histogram.zoomed {
  cursor: grab;
}
.histogram.zoomed:active {
  cursor: grabbing;
}
.histogram:focus-visible {
  outline: 2px solid var(--bs-focus-ring-color);
  outline-offset: 2px;
}
.bar {
  fill: var(--bs-primary);
}
.bar.gray {
  fill: var(--app-open-color);
}
.bar.rare {
  fill: var(--app-highlight-color);
}
/* Room for the mark of the rare rows; the others stay aligned with them */
.mark-rare tr > :first-child {
  padding-left: 0.6rem;
}
.rare-cell {
  box-shadow: inset 4px 0 var(--app-highlight-color);
}
.legend i {
  display: inline-block;
  width: 0.8rem;
  height: 0.8rem;
  margin: 0 0.3rem 0 0.6rem;
  border-radius: 2px;
  vertical-align: -1px;
}
.swatch-unlocked {
  background-color: var(--bs-primary);
}
.swatch-rare {
  background-color: var(--app-highlight-color);
}
.swatch-open {
  background-color: var(--app-open-color);
}
.column {
  fill: var(--bs-emphasis-color);
  fill-opacity: 0.1;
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
