<script setup lang="ts">
/**
 * One set of a game's achievements on the game page (T7), collapsible. The head names the set (the default set as
 * "main game", a DLC with the badge "DLC", a category of the game with a neutral badge, as AchievementRow in T6), how
 * many achievements it shows, the chosen player's progress in it and how many of us have all of them.
 * The rows come through the default slot. Large lists are drawn step by step: below the rows the card offers
 * "show N more · show all" while `shown` < `matching`.
 */
import { BBadge } from 'bootstrap-vue-next'
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'

import type { GameAchievementSet } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'

const {
  achievementSet,
  open,
  matching,
  shown,
  step,
  player = null,
  complete = null,
} = defineProps<{
  achievementSet: GameAchievementSet
  open: boolean
  /** Achievements of the set that pass the filter and the search */
  matching: number
  /** Rows drawn */
  shown: number
  /** How many "more" adds */
  step: number
  /** The chosen player's unlocks in the set; null without one (or unknown) */
  player?: { name: string; unlocked: number } | null
  /** How many of our players who started the game have the whole set; null if nobody started it */
  complete?: { count: number; of: number } | null
}>()

const emit = defineEmits<{ toggle: []; more: []; all: [] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const bodyId = useId()

const total = computed(() => achievementSet.achievements.length)
const isDefault = computed(() => achievementSet.set_id === 0 || !achievementSet.name)
</script>

<template>
  <section class="set-card p-2 mb-2">
    <button type="button" class="set-head d-flex flex-wrap align-items-center gap-2 w-100" :aria-expanded="open" :aria-controls="bodyId" @click="emit('toggle')">
      <i class="bi" :class="open ? 'bi-chevron-down' : 'bi-chevron-right'" aria-hidden="true"></i>
      <span class="fw-semibold me-auto">
        <template v-if="achievementSet.dlc_app_id !== null">
          <BBadge variant="info" class="me-1">{{ t('gamePage.sets.dlc') }}</BBadge>{{ achievementSet.name || t('achievementRow.dlcUnnamed') }}
        </template>
        <template v-else-if="isDefault">{{ t('gamePage.sets.main') }}</template>
        <BBadge v-else variant="secondary" class="set-name">{{ achievementSet.name }}</BBadge>
      </span>
      <span class="small text-body-secondary">
        <template v-if="matching !== total">{{ t('gamePage.sets.matching', { count: formatNumber(matching), total: formatNumber(total) }) }}</template>
        <template v-else>{{ t('gamePage.sets.achievements', { count: formatNumber(total) }, total) }}</template>
      </span>
      <span v-if="player" class="small num">{{ player.name }}: {{ formatNumber(player.unlocked) }} / {{ formatNumber(total) }}</span>
      <span v-if="complete" class="small text-body-secondary">
        {{ t('gamePage.sets.complete', { count: formatNumber(complete.count), of: formatNumber(complete.of) }) }}
      </span>
    </button>
    <div v-if="open" :id="bodyId" class="mt-2">
      <div class="d-flex flex-column gap-1">
        <slot />
      </div>
      <p v-if="shown < matching" class="small mt-2 mb-0">
        <a href="#" @click.prevent="emit('more')">{{ t('gamePage.sets.more', { count: formatNumber(Math.min(step, matching - shown)) }) }}</a>
        ·
        <a href="#" @click.prevent="emit('all')">{{ t('gamePage.sets.all', { count: formatNumber(matching) }) }}</a>
        <span class="text-body-secondary ms-1">
          {{ t('gamePage.sets.shown', { shown: formatNumber(shown), count: formatNumber(matching) }) }}
        </span>
      </p>
    </div>
  </section>
</template>

<style scoped>
.set-card {
  background-color: var(--bs-tertiary-bg);
  border: 1px solid var(--bs-border-color);
  border-radius: var(--bs-border-radius);
}

.set-head {
  all: unset;
  box-sizing: border-box;
  cursor: pointer;
  user-select: none;
}

.set-head:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}

.set-name {
  font-weight: normal;
  font-size: 0.85em;
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
</style>
