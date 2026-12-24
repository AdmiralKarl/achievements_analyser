<script setup lang="ts">
/**
 * Says that a history is an estimate: blue in general, yellow as soon as something shown is uncertain, and then because
 * of which games. What is estimated and how can be opened.
 */
import { computed } from 'vue'

import type { CompletionHistory } from '@/api/types'
import type { GameShare } from '@/completionHistory'
import { useCompletionTexts } from '@/composables/useCompletionTexts'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { history, shares, marked, group } = defineProps<{
  history: CompletionHistory
  /** The games because of which something shown is uncertain; null if nothing is */
  shares: GameShare[] | null
  /** Uncertain values are marked with ≈ (table), not dashed (chart) */
  marked: boolean
  /** It is about the members of a group */
  group: boolean
}>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { nameOf, listed, reasonText } = useCompletionTexts(() => history.games)

const uncertainText = computed(() => {
  if (shares === null) return null
  const values = { points: formatNumber(history.uncertain_points), reason: reasonText(shares) }
  return marked ? t('progress.notice.marked', values) : t('progress.notice.dashed', values)
})

/** More games are only counted */
const MOST_NAMES = 3

const details = computed(() => {
  const { games } = history
  const undated = games.filter((game) => game.undated_achievements > 0)
  const withoutTime = games.filter((game) => game.undated_unlocks > 0)
  const unlocks = withoutTime.reduce((sum, game) => sum + game.undated_unlocks, 0)
  const texts: string[] = []
  if (undated.length) {
    const key = undated.length <= MOST_NAMES ? 'progress.notice.releaseNamed' : 'progress.notice.release'
    const names = listed(undated.map((game) => nameOf(game.app_id)))
    const which = t(key, { count: formatNumber(undated.length), games: formatNumber(games.length), names }, games.length)
    texts.push(`${which} ${t('progress.notice.releaseRule')}`)
  }
  if (unlocks) {
    const inGames = t('progress.notice.games', { count: formatNumber(withoutTime.length) }, withoutTime.length)
    texts.push(t(group ? 'progress.notice.undatedOfMembers' : 'progress.notice.undated', { count: formatNumber(unlocks), games: inGames }, unlocks))
  }
  if (undated.length < games.length) texts.push(t('progress.notice.entered'))
  texts.push(t('progress.notice.removed'))
  return texts
})
</script>

<template>
  <div class="alert py-2 px-3 mb-3" :class="uncertainText ? 'alert-warning' : 'alert-info'">
    <div>
      <i class="bi me-1" :class="uncertainText ? 'bi-exclamation-triangle' : 'bi-info-circle'" aria-hidden="true"></i>
      <strong>{{ uncertainText ? t('progress.notice.uncertain') : t('progress.notice.estimated') }}</strong>
      <span v-if="!uncertainText" class="small ms-1">{{ t('progress.notice.small') }}</span>
    </div>
    <div v-if="uncertainText" class="small">
      <strong v-if="marked" class="me-1">≈</strong>
      <svg v-else width="30" height="8" class="me-1" aria-hidden="true">
        <line x1="0" x2="30" y1="4" y2="4" stroke="currentColor" stroke-width="2" stroke-dasharray="5 4" />
      </svg>
      {{ uncertainText }}
    </div>
    <details class="small mt-1">
      <summary>{{ t('progress.notice.details') }}</summary>
      <ul class="mt-1 mb-1 ps-3">
        <li v-for="text in details" :key="text">{{ text }}</li>
      </ul>
    </details>
  </div>
</template>
