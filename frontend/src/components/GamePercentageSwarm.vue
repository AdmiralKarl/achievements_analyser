<script setup lang="ts">
/**
 * Beeswarm of the games by global unlock rate: one dot per game on an axis from 0 to 100 %.
 *
 * The value is switchable: the average of the game's achievements, its rarest or its most common one. Dots with
 * nearly the same value move up and down instead of covering each other (swarmLayout.ts). The five lowest and five
 * highest values are labeled, with a line to their dots. Steam rounds to one decimal, so many games can share a value
 * (about 40 have a rarest achievement of 0.1 %); such a tie gets one label "N games · value" with the names in
 * its tooltip instead of an arbitrary pick.
 * Like PercentageHistogram.vue: d3 only computes the scale, Vue draws the SVG, colors come from Bootstrap's CSS
 * variables, and the choices are remembered by the browser.
 *
 * Zoom (d3-zoom) stretches only the percentage axis: dragging pans, Ctrl + mouse wheel or pinch zooms, plus buttons.
 * Without Ctrl the wheel scrolls the page as usual. Zoomed in, the dots get more room, so the swarm flattens; the
 * labels go to the lowest and highest games of the visible range.
 * The chart has a fixed height in every mode and zoom: the lowest games are labeled above, the highest below the swarm.
 * A click on a dot (or Enter on the game chosen with the arrow keys) and the names in the table open the game page (T7).
 */
import { scaleLinear, select, zoom, zoomIdentity, type D3ZoomEvent, type ZoomTransform } from 'd3'
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { useRouter } from 'vue-router'

import type { GameSummary } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { bothEnds, dodge, groupedByValue, labelPositions, sortedByValue, squeezed, type SwarmEntry, type SwarmGroup } from '@/swarmLayout'

/** Games without achievements have no place in the chart and are left out */
const props = defineProps<{ games: GameSummary[] }>()

const { t, locale } = useI18n()
const router = useRouter()
const { formatShare, formatSteamPercent, formatAxisPercent } = useNumberFormat()
const id = useId()

// --- Choices, remembered by the browser ---

const MODES = ['average', 'rarest', 'mostCommon'] as const
type Mode = (typeof MODES)[number]
const VIEWS = ['chart', 'table'] as const
type View = (typeof VIEWS)[number]
const MODE_KEY = 'game-swarm-mode'
const VIEW_KEY = 'game-swarm-view'

function stored<T extends string>(key: string, options: readonly T[], fallback: T): T {
  const value = localStorage.getItem(key)
  return (options as readonly (string | null)[]).includes(value) ? (value as T) : fallback
}
const mode = ref<Mode>(stored(MODE_KEY, MODES, 'average'))
const view = ref<View>(stored(VIEW_KEY, VIEWS, 'chart'))
watch(mode, (value) => localStorage.setItem(MODE_KEY, value))
watch(view, (value) => localStorage.setItem(VIEW_KEY, value))

// --- Data ---

interface Entry extends SwarmEntry {
  /** Only in the modes rarest / most common */
  achievement: string | null
}

const entries = computed<Entry[]>(() =>
  props.games.flatMap(({ app_id: appId, name, percentages }) => {
    if (percentages === null) return []
    const achievement = mode.value === 'rarest' ? percentages.rarest : mode.value === 'mostCommon' ? percentages.most_common : null
    return {
      appId,
      name: name ?? t('games.swarm.unnamed', { appId }),
      value: achievement ? achievement.global_percent : percentages.average,
      achievement: achievement ? (achievement.name ?? achievement.api_name) : null,
    }
  }),
)

const byValue = computed(() => sortedByValue(entries.value, locale.value))

const LABELED_PER_END = 5

/** "average" is our mean over the achievements of a game; the rarest and most common are values from Steam */
const percent = (value: number) => (mode.value === 'average' ? formatShare(value / 100) : formatSteamPercent(value))

// --- Layout ---

const RADIUS = 5
const PADDING = 1.5 // gap between two dots
const MARGIN = { right: 16, bottom: 40, left: 16 }
const LABEL_ROW = 16 // height of one row of labels
const LABEL_GAP = 12 // between the labels and the swarm
// Fixed, so the chart keeps its height in every mode and zoom: a taller swarm is squeezed (see offsets)
const SWARM_HALF_HEIGHT = 220
const LABEL_ROWS = LABELED_PER_END // one side never needs more rows than it has labels
const CHAR_WIDTH = 6.6 // estimated width of a character at 0.75rem, enough to keep labels apart

const container = ref<HTMLElement | null>(null)
const chartWidth = ref(600)
const resizeObserver = new ResizeObserver(([entry]) => {
  if (entry) chartWidth.value = Math.max(entry.contentRect.width, 240)
})
watch(container, (element, previous) => {
  if (previous) resizeObserver.unobserve(previous)
  if (element) resizeObserver.observe(element)
})
onBeforeUnmount(() => resizeObserver.disconnect())

const baseX = computed(() => scaleLinear().domain([0, 100]).range([MARGIN.left, chartWidth.value - MARGIN.right]))
const transform = ref<ZoomTransform>(zoomIdentity)
const x = computed(() => transform.value.rescaleX(baseX.value))
const xTicks = computed(() => x.value.ticks(chartWidth.value < 480 ? 5 : 10))

/** Games inside the visible range (a little beyond, so a dot cut in half at the edge is still drawn) */
const visible = computed(() => {
  const [from, to] = x.value.domain() as [number, number]
  const margin = ((to - from) * RADIUS) / (chartWidth.value - MARGIN.left - MARGIN.right)
  return byValue.value.filter((entry) => entry.value >= from - margin && entry.value <= to + margin)
})

/**
 * The dodged offsets, squeezed into the fixed height if the swarm is taller. Steam rounds to one decimal, so in the
 * mode "rarest" dozens of games share exactly 0.1 %; no zoom can pull those apart. Squeezed dots overlap, the
 * translucent fill still shows how dense it is.
 */
const offsets = computed(() => squeezed(dodge(visible.value, x.value, 2 * RADIUS + PADDING), SWARM_HALF_HEIGHT - RADIUS))

/** The lowest and the highest values in the visible range are labeled, with one label for all games of a value */
const labeledGroups = computed(() => bothEnds(groupedByValue(visible.value), LABELED_PER_END))

const labeledIds = computed(
  () => new Set([...labeledGroups.value.low, ...labeledGroups.value.high].flatMap((group) => group.entries.map((entry) => entry.appId))),
)

function groupText(group: SwarmGroup<Entry>): string {
  const [first] = group.entries
  if (group.entries.length === 1 && first) return first.name
  return t('games.swarm.group', { count: group.entries.length, value: percent(group.value) })
}

interface Label {
  group: SwarmGroup<Entry>
  text: string
  /** Center of the text, kept inside the chart */
  x: number
  /** Baseline of the text */
  y: number
  /** Where the line starts at the text, and where it ends: the top dot of the group above the swarm, the bottom one below */
  lineY: number
  dotY: number
}

function placeLabels(labeled: SwarmGroup<Entry>[], above: boolean, rowY: (row: number) => number): Label[] {
  const sized = labeled.map((group) => {
    const text = groupText(group)
    return { group, text, x: x.value(group.value), width: text.length * CHAR_WIDTH + 8 }
  })
  return labelPositions(sized, MARGIN.left, chartWidth.value - MARGIN.right).map(({ group, text, center, row }) => {
    const dots = group.entries.map((entry) => dotY(entry.appId))
    return {
      group,
      text,
      x: center,
      y: rowY(row),
      // Below, the text hangs from its row, so the line ends above the text
      lineY: above ? rowY(row) + 4 : rowY(row) - 12,
      dotY: above ? Math.min(...dots) - RADIUS : Math.max(...dots) + RADIUS,
    }
  })
}

// Fixed layout from top to bottom: label rows, swarm, label rows, axis
const middle = LABEL_ROWS * LABEL_ROW + LABEL_GAP + SWARM_HALF_HEIGHT
const swarmBottom = middle + SWARM_HALF_HEIGHT
const axisY = swarmBottom + LABEL_GAP + LABEL_ROWS * LABEL_ROW + 8
const height = axisY + MARGIN.bottom

const dotY = (appId: number) => middle + (offsets.value.get(appId) ?? 0)

/** The lowest values are labeled above the swarm, the highest below; row 0 is the one closest to the swarm */
const labels = computed<Label[]>(() => [
  ...placeLabels(labeledGroups.value.low, true, (row) => middle - SWARM_HALF_HEIGHT - LABEL_GAP - row * LABEL_ROW - 4),
  ...placeLabels(labeledGroups.value.high, false, (row) => swarmBottom + LABEL_GAP + (row + 1) * LABEL_ROW - 4),
])

// --- Zoom ---

const MAX_ZOOM = 20
const svg = ref<SVGSVGElement | null>(null)
const zooming = ref(false)
const zoomBehavior = zoom<SVGSVGElement, unknown>()
  .scaleExtent([1, MAX_ZOOM])
  // The wheel only zooms with Ctrl, else it scrolls the page; other mouse buttons than the main one are left alone
  .filter((event: Event) => (event.type === 'wheel' ? (event as WheelEvent).ctrlKey : !(event as MouseEvent).button))
  .on('start', () => (zooming.value = true))
  .on('zoom', (event: D3ZoomEvent<SVGSVGElement, unknown>) => (transform.value = event.transform))
  .on('end', () => (zooming.value = false))

/** Panning stops at 0 % and 100 %; the extents follow the width of the chart */
function updateExtents(): void {
  const right = chartWidth.value - MARGIN.right
  zoomBehavior.extent([[MARGIN.left, 0], [right, height]]).translateExtent([[MARGIN.left, 0], [right, height]])
}
watch(chartWidth, updateExtents)

watch(svg, (element, previous) => {
  if (previous) select(previous).on('.zoom', null)
  if (element) {
    updateExtents()
    select(element).call(zoomBehavior).call(zoomBehavior.transform, transform.value)
  }
})
onBeforeUnmount(() => {
  if (svg.value) select(svg.value).on('.zoom', null)
})

function zoomBy(factor: number): void {
  if (svg.value) select(svg.value).transition().duration(250).call(zoomBehavior.scaleBy, factor)
}
function resetZoom(): void {
  if (svg.value) select(svg.value).transition().duration(250).call(zoomBehavior.transform, zoomIdentity)
}
const zoomed = computed(() => transform.value.k > 1)

// --- Tooltip: hover a dot, or move through the games with the arrow keys ---

const active = ref<number | null>(null)
const activeEntry = computed(() => entries.value.find((entry) => entry.appId === active.value) ?? null)
/** A hovered label of several games: its tooltip lists them */
const activeLabel = ref<Label | null>(null)
watch(mode, () => {
  active.value = null
  activeLabel.value = null
})

function hoverLabel(label: Label): void {
  const [first] = label.group.entries
  if (label.group.entries.length === 1 && first) {
    activeLabel.value = null
    active.value = first.appId
  } else {
    active.value = null
    activeLabel.value = label
  }
}
function hoverDot(appId: number): void {
  activeLabel.value = null
  active.value = appId
}
function clearHover(): void {
  active.value = null
  activeLabel.value = null
}

const TOOLTIP_NAMES = 10
const groupTooltip = computed(() => {
  const label = activeLabel.value
  if (!label) return null
  const names = label.group.entries.map((entry) => entry.name)
  const hidden = names.length - TOOLTIP_NAMES
  return {
    title: label.text,
    names: names.slice(0, TOOLTIP_NAMES),
    more: hidden > 0 ? t('games.swarm.more', { count: hidden }) : null,
    style: {
      left: `${label.x}px`,
      top: `${label.y}px`,
      transform: `translate(${label.x < chartWidth.value * 0.2 ? '0%' : label.x > chartWidth.value * 0.8 ? '-100%' : '-50%'}, ${label.lineY < middle ? 'calc(-100% - 14px)' : '6px'})`,
    },
  }
})

function tooltipText(entry: Entry): string {
  const value = `${entry.name}: ${percent(entry.value)}`
  return entry.achievement ? `${value} (${entry.achievement})` : value
}

const tooltipStyle = computed(() => {
  const entry = activeEntry.value
  if (!entry) return {}
  const cx = x.value(entry.value)
  const shift = cx < chartWidth.value * 0.2 ? '0%' : cx > chartWidth.value * 0.8 ? '-100%' : '-50%'
  return { left: `${cx}px`, top: `${dotY(entry.appId) - RADIUS}px`, transform: `translate(${shift}, calc(-100% - 6px))` }
})

function openGame(appId: number): void {
  void router.push({ name: 'game', params: { appId } })
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && active.value !== null) {
    openGame(active.value)
    return
  }
  const sorted = byValue.value
  const moves: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, Home: -Infinity, End: Infinity }
  const step = moves[event.key]
  if (step === undefined || sorted.length === 0) return
  event.preventDefault()
  const current = sorted.findIndex((entry) => entry.appId === active.value)
  const start = current === -1 ? (step > 0 ? -1 : sorted.length) : current
  const index = Math.min(Math.max(start + step, 0), sorted.length - 1)
  active.value = sorted[index]?.appId ?? null
}

// --- Table: sorted by a column head, lowest value first by default ---

type SortKey = 'name' | 'value'
const sortKey = ref<SortKey>('value')
const ascending = ref(true)

function sortBy(key: SortKey): void {
  if (sortKey.value === key) {
    ascending.value = !ascending.value
  } else {
    sortKey.value = key
    ascending.value = true
  }
}

const tableRows = computed(() => {
  const rows = sortKey.value === 'value' ? [...byValue.value] : [...entries.value].sort((a, b) => a.name.localeCompare(b.name, locale.value))
  return ascending.value ? rows : rows.reverse()
})

const ariaSort = (key: SortKey): 'ascending' | 'descending' | 'none' =>
  sortKey.value === key ? (ascending.value ? 'ascending' : 'descending') : 'none'
const sortArrow = (key: SortKey) => (sortKey.value === key ? (ascending.value ? '▲' : '▼') : '')
</script>

<template>
  <div>
    <div class="d-flex flex-wrap gap-3 mb-3">
      <div class="btn-group btn-group-sm" role="group" :aria-label="t('games.swarm.mode')">
        <template v-for="option in MODES" :key="option">
          <input :id="`${id}-m${option}`" v-model="mode" type="radio" class="btn-check" :value="option" :name="`${id}-mode`" />
          <label class="btn btn-outline-secondary" :for="`${id}-m${option}`">{{ t(`games.swarm.${option}`) }}</label>
        </template>
      </div>
      <div v-if="view === 'chart'" class="btn-group btn-group-sm" role="group" :aria-label="t('games.swarm.zoom')">
        <button type="button" class="btn btn-outline-secondary" :aria-label="t('games.swarm.zoomIn')" :disabled="transform.k >= MAX_ZOOM" @click="zoomBy(2)">+</button>
        <button type="button" class="btn btn-outline-secondary" :aria-label="t('games.swarm.zoomOut')" :disabled="!zoomed" @click="zoomBy(0.5)">−</button>
        <button type="button" class="btn btn-outline-secondary" :disabled="!zoomed" @click="resetZoom">{{ t('games.swarm.zoomReset') }}</button>
      </div>
      <div class="btn-group btn-group-sm" role="group" :aria-label="t('games.swarm.view')">
        <template v-for="option in VIEWS" :key="option">
          <input :id="`${id}-v${option}`" v-model="view" type="radio" class="btn-check" :value="option" :name="`${id}-view`" />
          <label class="btn btn-outline-secondary" :for="`${id}-v${option}`">{{ t(`games.swarm.${option}`) }}</label>
        </template>
      </div>
    </div>

    <p v-if="entries.length === 0" class="text-body-secondary">{{ t('games.swarm.empty') }}</p>

    <div v-else-if="view === 'chart'" ref="container" class="position-relative">
      <p class="small text-body-secondary mb-1">{{ t('games.swarm.zoomHint') }}</p>
      <svg
        ref="svg"
        :width="chartWidth"
        :height="height"
        role="img"
        :aria-label="t('games.swarm.title')"
        tabindex="0"
        class="swarm d-block"
        :class="{ zoomed }"
        @keydown="onKeydown"
        @blur="clearHover"
        @pointerleave="clearHover"
      >
        <g class="leaders">
          <line
            v-for="label in labels"
            :key="label.group.value"
            :x1="label.x"
            :y1="label.lineY"
            :x2="x(label.group.value)"
            :y2="label.dotY"
          />
        </g>
        <g class="label-text">
          <text
            v-for="label in labels"
            :key="label.group.value"
            :x="label.x"
            :y="label.y"
            text-anchor="middle"
            :class="{ group: label.group.entries.length > 1 }"
            @pointerenter="hoverLabel(label)"
          >
            {{ label.text }}
          </text>
        </g>
        <g>
          <circle
            v-for="entry in visible"
            :key="entry.appId"
            :r="RADIUS"
            cx="0"
            cy="0"
            class="dot"
            :class="{ labeled: labeledIds.has(entry.appId), active: entry.appId === active, instant: zooming }"
            :style="{ transform: `translate(${x(entry.value)}px, ${dotY(entry.appId)}px)` }"
            @pointerenter="hoverDot(entry.appId)"
            @click="openGame(entry.appId)"
          />
        </g>
        <line class="baseline" :x1="MARGIN.left" :x2="chartWidth - MARGIN.right" :y1="axisY" :y2="axisY" />
        <g class="axis-text">
          <text v-for="tick in xTicks" :key="tick" :x="x(tick)" :y="axisY + 16" text-anchor="middle">{{ formatAxisPercent(tick / 100) }}</text>
          <text :x="(MARGIN.left + chartWidth - MARGIN.right) / 2" :y="height - 4" text-anchor="middle">{{ t('games.swarm.xLabel') }}</text>
        </g>
      </svg>
      <div v-if="activeEntry" class="chart-tooltip small bg-body border rounded shadow-sm px-2 py-1" :style="tooltipStyle" role="status">
        {{ tooltipText(activeEntry) }}
      </div>
      <div v-if="groupTooltip" class="chart-tooltip small bg-body border rounded shadow-sm px-2 py-1" :style="groupTooltip.style" role="status">
        <div class="fw-semibold">{{ groupTooltip.title }}</div>
        <div v-for="name in groupTooltip.names" :key="name">{{ name }}</div>
        <div v-if="groupTooltip.more" class="text-body-secondary">{{ groupTooltip.more }}</div>
      </div>
    </div>

    <div v-else class="table-responsive table-scroll">
      <table class="table table-sm align-middle">
        <thead class="sticky-top">
          <tr>
            <th scope="col" :aria-sort="ariaSort('name')">
              <button type="button" class="btn btn-link btn-sm p-0 fw-semibold" :aria-label="t('games.swarm.sortBy', { column: t('games.swarm.game') })" @click="sortBy('name')">
                {{ t('games.swarm.game') }} {{ sortArrow('name') }}
              </button>
            </th>
            <th scope="col" class="value-column" :aria-sort="ariaSort('value')">
              <button type="button" class="btn btn-link btn-sm p-0 fw-semibold" :aria-label="t('games.swarm.sortBy', { column: t('games.swarm.value') })" @click="sortBy('value')">
                {{ t(`games.swarm.${mode}`) }} {{ sortArrow('value') }}
              </button>
            </th>
            <th v-if="mode !== 'average'" scope="col">{{ t('games.swarm.achievement') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="entry in tableRows" :key="entry.appId">
            <td>
              <RouterLink :to="{ name: 'game', params: { appId: entry.appId } }" class="text-decoration-none">{{ entry.name }}</RouterLink>
            </td>
            <td>
              <div class="d-flex align-items-center gap-2">
                <div class="progress flex-grow-1" role="progressbar" :aria-valuenow="entry.value" aria-valuemin="0" aria-valuemax="100" :aria-label="entry.name">
                  <div class="progress-bar" :style="{ width: `${entry.value}%` }"></div>
                </div>
                <span class="text-end percent">{{ percent(entry.value) }}</span>
              </div>
            </td>
            <td v-if="mode !== 'average'">{{ entry.achievement }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.swarm {
  max-width: 100%;
  touch-action: pan-y;
  cursor: grab;
}
.swarm:active {
  cursor: grabbing;
}
.swarm:focus-visible {
  outline: 2px solid var(--bs-focus-ring-color);
  outline-offset: 2px;
}
.dot {
  cursor: pointer;
  fill: var(--bs-primary);
  fill-opacity: 0.55;
  stroke: var(--bs-primary);
  stroke-width: 1;
  transition: transform 0.4s ease;
}
.dot.instant {
  transition: none;
}
.dot.labeled {
  fill-opacity: 1;
}
.dot.active {
  stroke: var(--bs-emphasis-color);
  stroke-width: 2;
}
@media (prefers-reduced-motion: reduce) {
  .dot {
    transition: none;
  }
}
.leaders line {
  stroke: var(--bs-secondary-color);
  stroke-width: 1;
}
.label-text text {
  fill: var(--bs-body-color);
  font-size: 0.75rem;
}
.label-text text.group {
  font-weight: 600;
  cursor: help;
}
.baseline {
  stroke: var(--bs-border-color);
  stroke-width: 1;
}
.axis-text text {
  fill: var(--bs-secondary-color);
  font-size: 0.75rem;
}
.chart-tooltip {
  position: absolute;
  pointer-events: none;
  white-space: nowrap;
}
.table-scroll {
  max-height: 32rem;
  overflow-y: auto;
}
.value-column {
  min-width: 14rem;
}
.percent {
  min-width: 4.5rem;
}
</style>
