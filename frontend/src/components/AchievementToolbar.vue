<script setup lang="ts">
/**
 * Filter, search and sorting above the achievements of a game (T7); the state is in useAchievementFilter. With a chosen
 * group the filter asks who of its members has an achievement, with the number of achievements for each answer (T12).
 */
import { useId } from 'vue'

import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import { ACHIEVEMENT_SORT_KEYS, type AchievementFilter, type AchievementSortKey, type FilterOption } from '@/composables/useAchievementFilter'
import type { CompareMode } from '@/composables/useGamePage'
import { useNumberFormat } from '@/composables/useNumberFormat'
import type { Sorting } from '@/composables/useSorting'
import { useI18n } from '@/i18n'

const { sorting, options, compareMode, playerName, openDisabled } = defineProps<{
  sorting: Sorting<AchievementSortKey>
  options: readonly FilterOption[]
  compareMode: CompareMode
  /** The chosen player, named in the filter "open" */
  playerName: string | null
  /** Without a chosen player whose unlocks are known there is no "open" */
  openDisabled: boolean
}>()

const filter = defineModel<AchievementFilter>('filter', { required: true })
const search = defineModel<string>('search', { required: true })
const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const sortId = useId()

function labelOf({ key, name }: FilterOption): string {
  if (name !== null) return t('gamePage.filters.onlyOf', { name })
  if (key === 'open') return playerName === null ? t('gamePage.filters.open') : t('gamePage.filters.openFor', { name: playerName })
  if (key === 'everyone' && compareMode === 'pair') return t('gamePage.filters.group.both')
  if (compareMode === 'none') return t(key === 'nobody' || key === 'everyone' ? `gamePage.filters.${key}` : 'gamePage.filters.all')
  return t(key === 'nobody' || key === 'everyone' || key === 'one' ? `gamePage.filters.group.${key}` : 'gamePage.filters.group.all')
}
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
    <div class="d-flex flex-wrap align-items-center gap-1" role="group" :aria-label="t('gamePage.filters.label')">
      <span v-if="compareMode !== 'none'" class="small text-body-secondary me-1" :title="t('gamePage.filters.group.info')">
        {{ t('gamePage.filters.group.label') }}
      </span>
      <button
        v-for="option in options"
        :key="option.key"
        type="button"
        class="btn btn-sm rounded-pill"
        :class="filter === option.key ? 'btn-primary' : 'btn-outline-secondary'"
        :aria-pressed="filter === option.key"
        :disabled="option.key === 'open' && openDisabled"
        :title="option.key === 'open' && openDisabled ? t('gamePage.filters.openHint') : undefined"
        @click="filter = option.key"
      >
        {{ labelOf(option) }}
        <span v-if="option.count !== null" class="badge text-bg-secondary fw-normal ms-1">{{ formatNumber(option.count) }}</span>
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
