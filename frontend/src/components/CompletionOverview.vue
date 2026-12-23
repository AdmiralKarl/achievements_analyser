<script setup lang="ts">
/**
 * The completion of the lines over the whole time in a small strip. Drawing a period on it chooses that, a click asks for
 * everything again; the parent may choose another period instead.
 */
import { brushX, curveStepAfter, line as linePath, scaleLinear, scaleUtc, select, utcDay, type D3BrushEvent } from 'd3'
import { computed, onMounted, useTemplateRef, watch } from 'vue'

import { dateOf, dayOf } from '@/activityCalendar'
import { isWhole, periodBetween, pointsIn, type HistoryPoint, type Period, type ShownLine } from '@/completionHistory'
import { useElementWidth } from '@/composables/useElementWidth'
import { useI18n } from '@/i18n'

const { lines, whole } = defineProps<{
  lines: readonly ShownLine[]
  whole: Period
}>()

/** The same as `whole` for everything */
const period = defineModel<Period>('period', { required: true })

const { t } = useI18n()

const HEIGHT = 46
const SIDE = 4

const container = useTemplateRef('container')
const containerWidth = useElementWidth(container)
const width = computed(() => Math.max(containerWidth.value, 260))
const x = computed(() => scaleUtc([dateOf(whole.from), dateOf(whole.to)], [SIDE, width.value - SIDE]))
const y = scaleLinear([0, 100], [HEIGHT - 3, 3])

const paths = computed(() => {
  const steps = linePath<HistoryPoint>()
    .x((point) => x.value(dateOf(point.day)))
    .y((point) => y(point.completion))
    .curve(curveStepAfter)
  return lines.map(({ points, color }) => ({ color, path: steps(pointsIn(points, whole)) ?? '' }))
})

// --- Drawing a period (d3-brush) ---

const brushed = useTemplateRef<SVGGElement>('brushed')
const brush = brushX<unknown>().on('end', onDrawn)

function show(shown: Period): void {
  if (!brushed.value) return
  select<SVGGElement, unknown>(brushed.value).call(brush.move, isWhole(shown, whole) ? null : [x.value(dateOf(shown.from)), x.value(dateOf(shown.to))])
}

function onDrawn({ sourceEvent, selection }: D3BrushEvent<unknown>): void {
  // Moved by show(), not by the user
  if (!sourceEvent) return
  const [from, to] = (selection ?? []).map((position) => dayOf(utcDay.round(x.value.invert(Number(position)))))
  const drawn = periodBetween(from, to, whole) ?? whole
  // At once and also if the period stays the same: a drawn one has whole days and a least length
  show(isWhole(drawn, whole) ? period.value : drawn)
  period.value = drawn
}

onMounted(() => {
  watch(
    [x, period],
    () => {
      if (!brushed.value) return
      brush.extent([
        [SIDE, 1],
        [width.value - SIDE, HEIGHT - 1],
      ])
      select<SVGGElement, unknown>(brushed.value).call(brush)
      show(period.value)
    },
    { immediate: true },
  )
})
</script>

<template>
  <div ref="container">
    <svg :width="width" :height="HEIGHT" role="img" :aria-label="t('progress.chart.overview')" class="overview d-block">
      <path v-for="(line, index) in paths" :key="index" :d="line.path" class="line" :style="{ stroke: line.color }" />
      <g ref="brushed"></g>
    </svg>
  </div>
</template>

<style scoped>
.overview {
  max-width: 100%;
  border-radius: 4px;
  background: var(--bs-tertiary-bg);
}
.line {
  fill: none;
  stroke-width: 1.25;
  stroke-linejoin: round;
}
</style>
