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
 * Zoom as in PercentageHistogram (useAxisZoom). Zoomed in, the dots get more room, so the swarm flattens; the labels go
 * to the lowest and highest games of the visible range.
 * The chart has a fixed height in every mode and zoom: the lowest games are labeled above, the highest below the swarm.
 * A click on a dot (or Enter on the game chosen with the arrow keys) opens the game page (T7).
 *
 * A search (Fuse.js, text in the URL) highlights games: the others fade, and the labels go to the best hits. The values
 * as a table are the list of all games (T13), which can be sorted by them.
 */
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { useRouter } from 'vue-router'

import type { GameSummary } from '@/api/types'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import { useAxisZoom } from '@/composables/useAxisZoom'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useGameName } from '@/composables/useGameName'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { useI18n } from '@/i18n'
import { bothEnds, dodge, groupedByValue, labelPositions, sortedByValue, squeezed, type SwarmEntry, type SwarmGroup } from '@/swarmLayout'

/** Games without achievements have no place in the chart and are left out */
const { games } = defineProps<{ games: GameSummary[] }>()

const { t, locale } = useI18n()
const router = useRouter()
const { formatNumber, formatShare, formatSteamPercent, formatAxisPercent } = useNumberFormat()
const id = useId()
const displayName = useGameName()

/** Remembered by the browser */
const MODES = ['average', 'rarest', 'mostCommon'] as const
const mode = useStoredChoice('game-swarm-mode', MODES, 'average')

// --- Data ---

interface Entry extends SwarmEntry {
  /** Only in the modes rarest / most common */
  achievement: string | null
}

const entries = computed<Entry[]>(() =>
  games.flatMap((game) => {
    const { app_id: appId, percentages } = game
    if (percentages === null) return []
    const achievement = mode.value === 'rarest' ? percentages.rarest : mode.value === 'mostCommon' ? percentages.most_common : null
    return {
      appId,
      name: displayName(game),
      value: achievement ? achievement.global_percent : percentages.average,
      achievement: achievement ? (achievement.name ?? achievement.api_name) : null,
    }
  }),
)

const byValue = computed(() => sortedByValue(entries.value, locale.value))

// --- Highlighting: the games a search finds keep their color, the others fade ---

const query = useUrlSearch()
const { hits } = useFuzzySearch(() => games.filter((game) => game.percentages !== null), ['name', 'name_english'], query)
/** Best first; null without a search */
const hitIds = computed(() => hits.value?.map((hit) => hit.item.app_id) ?? null)
const highlighted = computed(() => hitIds.value && new Set(hitIds.value))
const isFaded = (entry: Entry) => highlighted.value !== null && !highlighted.value.has(entry.appId)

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

// Fixed layout from top to bottom: label rows, swarm, label rows, axis
const middle = LABEL_ROWS * LABEL_ROW + LABEL_GAP + SWARM_HALF_HEIGHT
const swarmBottom = middle + SWARM_HALF_HEIGHT
const axisY = swarmBottom + LABEL_GAP + LABEL_ROWS * LABEL_ROW + 8
const height = axisY + MARGIN.bottom

const MAX_ZOOM = 20
const svg = ref<SVGSVGElement | null>(null)
const { x, domain, zoomed, atMaximum, zooming, zoomBy, resetZoom, panTo } = useAxisZoom({
  svg,
  width: chartWidth,
  height,
  left: MARGIN.left,
  right: MARGIN.right,
  maxZoom: MAX_ZOOM,
})
const xTicks = computed(() => x.value.ticks(chartWidth.value < 480 ? 5 : 10))

/** Games inside the visible range (a little beyond, so a dot cut in half at the edge is still drawn) */
const visible = computed(() => {
  const [from, to] = domain.value
  const margin = ((to - from) * RADIUS) / (chartWidth.value - MARGIN.left - MARGIN.right)
  return byValue.value.filter((entry) => entry.value >= from - margin && entry.value <= to + margin)
})

/**
 * The dodged offsets, squeezed into the fixed height if the swarm is taller. Steam rounds to one decimal, so in the
 * mode "rarest" dozens of games share exactly 0.1 %; no zoom can pull those apart. Squeezed dots overlap, the
 * translucent fill still shows how dense it is.
 */
const offsets = computed(() => squeezed(dodge(visible.value, x.value, 2 * RADIUS + PADDING), SWARM_HALF_HEIGHT - RADIUS))

/**
 * The lowest and the highest values in the visible range are labeled, with one label for all games of a value; while
 * searching the best hits in it, as many as have room
 */
const labeledGroups = computed(() => {
  if (hitIds.value === null) return bothEnds(groupedByValue(visible.value), LABELED_PER_END)
  const byId = new Map(visible.value.map((entry) => [entry.appId, entry]))
  const best = new Set(hitIds.value.flatMap((appId) => byId.get(appId) ?? []).slice(0, 2 * LABELED_PER_END))
  return bothEnds(groupedByValue(visible.value.filter((entry) => best.has(entry))), LABELED_PER_END)
})

/** The highlighted dots last, so they lie on top */
const dots = computed(() => (highlighted.value === null ? visible.value : [...visible.value.filter(isFaded), ...visible.value.filter((entry) => !isFaded(entry))]))
/** Hits that zooming moved out of the picture */
const hitsOutside = computed(() => (highlighted.value === null ? 0 : highlighted.value.size - visible.value.filter((entry) => !isFaded(entry)).length))

const labeledIds = computed(
  () => new Set([...labeledGroups.value.low, ...labeledGroups.value.high].flatMap((group) => group.entries.map((entry) => entry.appId))),
)

function groupText(group: SwarmGroup<Entry>): string {
  const [first] = group.entries
  // Whoever looks for a game wants its value
  if (group.entries.length === 1 && first) return highlighted.value === null ? first.name : `${first.name} · ${percent(first.value)}`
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

const dotY = (appId: number) => middle + (offsets.value.get(appId) ?? 0)

/** The lowest values are labeled above the swarm, the highest below; row 0 is the one closest to the swarm */
const labels = computed<Label[]>(() => [
  ...placeLabels(labeledGroups.value.low, true, (row) => middle - SWARM_HALF_HEIGHT - LABEL_GAP - row * LABEL_ROW - 4),
  ...placeLabels(labeledGroups.value.high, false, (row) => swarmBottom + LABEL_GAP + (row + 1) * LABEL_ROW - 4),
])

// --- Tooltip: hover a dot, or move through the games with the arrow keys ---

const active = ref<number | null>(null)
/** Without a game that was dragged out of the visible range */
const activeEntry = computed(() => visible.value.find((entry) => entry.appId === active.value) ?? null)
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
  if (event.key === 'Enter' && activeEntry.value) {
    openGame(activeEntry.value.appId)
    return
  }
  const sorted = byValue.value
  const moves: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, Home: -Infinity, End: Infinity }
  const step = moves[event.key]
  if (step === undefined || sorted.length === 0) return
  event.preventDefault()
  const current = sorted.findIndex((entry) => entry.appId === active.value)
  const start = current === -1 ? (step > 0 ? -1 : sorted.length) : current
  const next = sorted[Math.min(Math.max(start + step, 0), sorted.length - 1)]
  if (!next) return
  active.value = next.appId
  // Zoomed in, the chart follows the chosen game
  if (next.value < domain.value[0] || next.value > domain.value[1]) panTo(next.value)
}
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
      <div class="btn-group btn-group-sm" role="group" :aria-label="t('games.swarm.zoom')">
        <button type="button" class="btn btn-outline-secondary" :aria-label="t('games.swarm.zoomIn')" :disabled="atMaximum" @click="zoomBy(2)">+</button>
        <button type="button" class="btn btn-outline-secondary" :aria-label="t('games.swarm.zoomOut')" :disabled="!zoomed" @click="zoomBy(0.5)">−</button>
        <button type="button" class="btn btn-outline-secondary" :disabled="!zoomed" @click="resetZoom">{{ t('games.swarm.zoomReset') }}</button>
      </div>
      <div>
        <FuzzySearchInput v-model="query" :placeholder="t('games.swarm.highlight')" />
      </div>
    </div>

    <p v-if="entries.length === 0" class="text-body-secondary">{{ t('games.swarm.empty') }}</p>

    <div v-else ref="container" class="position-relative">
      <p class="small text-body-secondary mb-1">
        <span aria-live="polite">
          <template v-if="highlighted">
            <strong>{{ t('games.swarm.hits', { count: formatNumber(highlighted.size) }, highlighted.size) }}</strong>
            <template v-if="hitsOutside > 0">, {{ t('games.swarm.hitsOutside', { count: formatNumber(hitsOutside) }, hitsOutside) }}</template>
            ·
          </template>
        </span>
        {{ t('games.swarm.zoomHint') }}
      </p>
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
            v-for="entry in dots"
            :key="entry.appId"
            :r="RADIUS"
            cx="0"
            cy="0"
            class="dot"
            :class="{ labeled: labeledIds.has(entry.appId), hit: highlighted?.has(entry.appId), faded: isFaded(entry), active: entry.appId === active, instant: zooming }"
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
.dot.faded {
  fill-opacity: 0.12;
  stroke-opacity: 0.3;
}
.dot.hit {
  fill: var(--app-highlight-color);
  fill-opacity: 1;
  stroke: var(--bs-emphasis-color);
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
</style>
