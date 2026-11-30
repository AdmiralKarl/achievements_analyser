<script setup lang="ts">
/**
 * Progress of one account in one game: a bar with "unlocked / total" and the share, green at 100 %.
 * Without known unlocks (CONVENTIONS.md §12) or without achievements a badge says why instead.
 * After an earlier fetch the bar stays, with a badge that the state may be outdated (hidden, schema_outdated).
 */
import { BBadge } from 'bootstrap-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { AccountGame } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'

const { game, compact = false } = defineProps<{
  /** A game of an account (T5), or an owner on the game page (T7) */
  game: Pick<AccountGame, 'achievements' | 'unlocked' | 'achievements_status'>
  /** Narrow places (tiles): share below the bar instead of next to it */
  compact?: boolean
}>()

const { t } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()

const share = computed(() => (game.unlocked === null || game.achievements === 0 ? null : game.unlocked / game.achievements))
const done = computed(() => share.value === 1)

/** Why the unlocks are unknown or possibly outdated; null if they are known and current */
const status = computed(() => {
  if (game.achievements === 0) return null
  if (game.achievements_status === 'fetched') return game.unlocked === null ? 'pending' : null
  return game.achievements_status
})
</script>

<template>
  <span v-if="game.achievements === 0" class="small text-body-secondary">{{ t('playerGames.status.noAchievements') }}</span>
  <div v-else>
    <div v-if="share !== null" class="d-flex align-items-center gap-2" :class="{ 'flex-wrap': compact }">
      <div
        class="progress flex-grow-1"
        :class="{ done, 'w-100': compact }"
        role="progressbar"
        :aria-valuenow="game.unlocked ?? 0"
        aria-valuemin="0"
        :aria-valuemax="game.achievements"
        :aria-label="t('playerGames.progressLabel')"
      >
        <div class="progress-bar" :style="{ width: `${share * 100}%` }"></div>
      </div>
      <span class="small num count">{{ formatNumber(game.unlocked ?? 0) }} / {{ formatNumber(game.achievements) }}</span>
      <span class="small num text-body-secondary percent">{{ formatShare(share) }}</span>
    </div>
    <BBadge v-if="status" :variant="status === 'schema_outdated' ? 'warning' : 'secondary'" :title="t(`playerGames.status.${status}Title`)">
      <i v-if="status === 'hidden'" class="bi bi-eye-slash me-1" aria-hidden="true"></i>{{ t(`playerGames.status.${status}`) }}
    </BBadge>
  </div>
</template>

<style scoped>
.progress {
  height: 6px;
  min-width: 5rem;
}

.progress-bar {
  background-color: var(--app-progress-color);
}

.done .progress-bar {
  background-color: var(--bs-success);
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.count {
  min-width: 5.5rem;
  text-align: right;
}

.percent {
  min-width: 3.5rem;
  text-align: right;
}
</style>
