<script setup lang="ts">
/** Filter, search and sorting above the achievements of a game (T7); the state is in useAchievementFilter. */
import { useId } from 'vue'

import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import { ACHIEVEMENT_FILTERS, ACHIEVEMENT_SORT_KEYS, type AchievementFilter, type AchievementSortKey } from '@/composables/useAchievementFilter'
import type { Sorting } from '@/composables/useSorting'
import { useI18n } from '@/i18n'

const { sorting, playerName, openDisabled } = defineProps<{
  sorting: Sorting<AchievementSortKey>
  /** The chosen player, named in the filter "open" */
  playerName: string | null
  /** Without a chosen player whose unlocks are known there is no "open" */
  openDisabled: boolean
}>()

const filter = defineModel<AchievementFilter>('filter', { required: true })
const search = defineModel<string>('search', { required: true })
const { t } = useI18n()
const sortId = useId()
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
    <div class="d-flex flex-wrap gap-1" role="group" :aria-label="t('gamePage.filters.label')">
      <button
        v-for="key in ACHIEVEMENT_FILTERS"
        :key="key"
        type="button"
        class="btn btn-sm rounded-pill"
        :class="filter === key ? 'btn-primary' : 'btn-outline-secondary'"
        :aria-pressed="filter === key"
        :disabled="key === 'open' && openDisabled"
        :title="key === 'open' && openDisabled ? t('gamePage.filters.openHint') : undefined"
        @click="filter = key"
      >
        {{ key === 'open' && playerName !== null ? t('gamePage.filters.openFor', { name: playerName }) : t(`gamePage.filters.${key}`) }}
      </button>
    </div>
    <div class="search">
      <FuzzySearchInput v-model="search" :placeholder="t('gamePage.achievements.search')" />
    </div>
    <div class="d-flex align-items-center gap-1 ms-auto">
      <label :for="sortId" class="small text-body-secondary text-nowrap">{{ t('gamePage.sort.label') }}</label>
      <select
        :id="sortId"
        class="form-select form-select-sm w-auto"
        :value="sorting.key.value"
        @change="sorting.sortBy(($event.target as HTMLSelectElement).value as AchievementSortKey)"
      >
        <option v-for="key in ACHIEVEMENT_SORT_KEYS" :key="key" :value="key">{{ t(`gamePage.sort.${key}`) }}</option>
      </select>
      <button
        type="button"
        class="btn btn-sm btn-outline-secondary"
        :title="t(sorting.direction.value === 1 ? 'playerGames.sort.ascending' : 'playerGames.sort.descending')"
        :aria-label="t(sorting.direction.value === 1 ? 'playerGames.sort.ascending' : 'playerGames.sort.descending')"
        @click="sorting.toggleDirection()"
      >
        <i class="bi" :class="sorting.direction.value === 1 ? 'bi-sort-up' : 'bi-sort-down'" aria-hidden="true"></i>
      </button>
    </div>
  </div>
</template>

<style scoped>
.search {
  flex: 1 1 14rem;
  max-width: 22rem;
}
</style>
