<script setup lang="ts">
/** One day of a line: the completion, how far it may be off and because of which games, and what changed */
import { computed } from 'vue'

import type { Day } from '@/activityCalendar'
import type { CompletionHistory } from '@/api/types'
import { changesOn, isUncertain, offSharesAt, pointAt, type ShownLine } from '@/completionHistory'
import { useCompletionTexts } from '@/composables/useCompletionTexts'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { line, day, history, change } = defineProps<{
  line: ShownLine
  day: Day
  history: CompletionHistory
  /** The line shows changes, not the completion */
  change: boolean
}>()

const { t } = useI18n()
const { formatAverage, formatDifference, formatNumber, formatShare } = useNumberFormat()
const { formatWrittenDay } = useDateFormat()
const { reasonText, changeTexts } = useCompletionTexts(() => history.games)

/** null before the first unlock */
const point = computed(() => pointAt(line.points, day))
const uncertain = computed(() => point.value !== null && isUncertain(point.value, history.uncertain_points))

const offText = computed(() => {
  const shares = offSharesAt(line, day)
  if (!point.value || !shares.length) return null
  return t('progress.day.off', { points: formatAverage(point.value.off), reason: reasonText(shares) })
})

const changeText = computed(() => {
  if (!point.value?.changed || point.value.day !== day) return null
  const before = line.points[line.points.indexOf(point.value) - 1]
  if (!before) return t('progress.day.start')
  const { completion, games } = point.value
  return t('progress.day.changed', { change: formatDifference(completion - before.completion), count: formatNumber(games) }, games)
})

const MOST_CHANGES = 6
const changes = computed(() => changesOn(line, day).flatMap((change) => changeTexts(change, day)))
</script>

<template>
  <div class="text-body-secondary mb-1">{{ formatWrittenDay(day) }}</div>
  <div>
    <template v-if="point && change">
      <strong>{{ t('progress.day.points', { change: formatDifference(point.completion - line.base) }) }}</strong>
      <span class="text-body-secondary ms-1">· {{ t('progress.day.completion', { completion: formatShare(point.completion / 100) }) }}</span>
    </template>
    <strong v-else>{{ point ? formatShare(point.completion / 100) : '–' }}</strong>
  </div>
  <div v-if="offText" class="small" :class="uncertain ? 'text-warning-emphasis' : 'text-body-secondary'">{{ offText }}</div>
  <template v-if="changeText">
    <div>{{ changeText }}</div>
    <div v-for="text in changes.slice(0, MOST_CHANGES)" :key="text" class="small text-body-secondary">{{ text }}</div>
    <div v-if="changes.length > MOST_CHANGES" class="small text-body-secondary">
      {{ t('progress.day.more', { count: formatNumber(changes.length - MOST_CHANGES) }) }}
    </div>
  </template>
</template>
