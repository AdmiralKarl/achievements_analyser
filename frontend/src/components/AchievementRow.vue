<script setup lang="ts">
/**
 * One achievement in a flat list (T6, PLAN_frontend/prototyp_T6_V2.html): the game's header large on the left (on a
 * phone the game's name below the description instead), the grey icon, name, description and Steam's percentage.
 *
 * - A hidden achievement keeps its description covered until clicked, as on Steam.
 * - A set with a DLC gets the badge "DLC: name"; any other named set (a category such as "Coop") a neutral badge
 *   with its name. The default set gets none.
 * - Slots: `extra` between text and percentage (e.g. avatars), `sub` below the description (e.g. who lacks it).
 * - The bookmark button stays disabled until the watchlist (T8).
 */
import { BBadge } from 'bootstrap-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { ListedAchievement } from '@/api/types'
import AchievementIcon from '@/components/AchievementIcon.vue'
import GameImage from '@/components/GameImage.vue'
import { useNumberFormat } from '@/composables/useNumberFormat'

const { achievement, rank = null } = defineProps<{
  achievement: ListedAchievement
  /** Place in a top list; null shows none */
  rank?: number | null
}>()

const { t } = useI18n()
const { formatShare, formatNumber } = useNumberFormat()

const revealed = ref(false)
const covered = computed(() => achievement.hidden && !revealed.value)

const gameName = computed(() => achievement.game_name ?? t('player.unnamedGame', { appId: achievement.app_id }))
const name = computed(() => achievement.name ?? achievement.api_name)
const percent = computed(() => formatShare(achievement.global_percent / 100))
const gameLink = computed(() => ({ name: 'game', params: { appId: achievement.app_id } }))

const setBadge = computed(() => {
  const set = achievement.achievement_set
  if (!set) return null
  if (set.dlc_app_id !== null) return { dlc: true, text: t('achievementRow.dlc', { name: set.name || t('achievementRow.dlcUnnamed') }) }
  return set.name ? { dlc: false, text: set.name } : null
})
</script>

<template>
  <div class="achievement-row d-flex align-items-center gap-3 p-2">
    <span v-if="rank !== null" class="rank num">{{ formatNumber(rank) }}</span>
    <RouterLink :to="gameLink" class="d-none d-md-block flex-shrink-0" :title="gameName">
      <GameImage :name="gameName" :url="achievement.header_url" :width="120" />
    </RouterLink>
    <AchievementIcon :name="name" :url="achievement.icon_url" :gray-url="achievement.icon_gray_url" :unlocked="false" :size="48" />
    <div class="flex-grow-1 text">
      <div class="fw-semibold">
        {{ name }}
        <BBadge v-if="achievement.hidden" variant="secondary" class="ms-1 align-text-top">
          <i class="bi bi-eye-slash me-1" aria-hidden="true"></i>{{ t('achievementRow.hidden') }}
        </BBadge>
        <BBadge v-if="setBadge" :variant="setBadge.dlc ? 'info' : 'secondary'" class="ms-1 align-text-top set-badge">{{ setBadge.text }}</BBadge>
      </div>
      <button v-if="covered" type="button" class="covered small" @click="revealed = true">
        <i class="bi bi-eye-slash me-1" aria-hidden="true"></i>{{ t('achievementRow.reveal') }}
      </button>
      <div v-else-if="achievement.description" class="small text-body-secondary">{{ achievement.description }}</div>
      <div class="small text-body-secondary d-md-none">
        <RouterLink :to="gameLink" class="text-reset">{{ gameName }}</RouterLink>
      </div>
      <slot name="sub" />
    </div>
    <slot name="extra" />
    <div class="percent-column">
      <div class="d-flex justify-content-between small">
        <span class="num fw-semibold">{{ percent }}</span>
        <span class="text-body-secondary d-none d-sm-inline">{{ t('achievementRow.atSteam') }}</span>
      </div>
      <div class="progress" role="progressbar" :aria-label="t('achievementRow.percentLabel', { percent })">
        <div class="progress-bar" :style="{ width: `${achievement.global_percent}%` }"></div>
      </div>
    </div>
    <!-- Comes with T8; a disabled button gets no tooltip, so the wrapper carries the title -->
    <span :title="t('sidebar.comingWith', { plan: 'T8' })" class="d-none d-sm-inline">
      <button type="button" class="btn btn-sm btn-outline-secondary" disabled :aria-label="t('achievementRow.bookmark')">
        <i class="bi bi-bookmark-plus" aria-hidden="true"></i>
      </button>
    </span>
  </div>
</template>

<style scoped>
.achievement-row {
  background-color: var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius);
}

.rank {
  width: 2.2rem;
  flex-shrink: 0;
  text-align: right;
  color: var(--bs-secondary-color);
}

.text {
  min-width: 0;
}

.covered {
  all: unset;
  cursor: pointer;
  font-style: italic;
  color: var(--bs-secondary-color);
}

.covered:hover,
.covered:focus-visible {
  color: var(--bs-link-color);
}

.covered:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}

.set-badge {
  font-weight: normal;
}

.percent-column {
  width: 9rem;
  flex-shrink: 0;
}

.progress {
  height: 6px;
}

.progress-bar {
  background-color: var(--app-progress-color);
}

.num {
  font-variant-numeric: tabular-nums;
}

@media (max-width: 575.98px) {
  .percent-column {
    width: 5.5rem;
  }
}
</style>
