<script setup lang="ts">
/**
 * "Search" (T13, variant A of PLAN_frontend/prototyp_T13.html): achievements of all games by name, in the chosen language
 * and in English, and by description. The server searches, also with typing errors, and sends pages, best hits first; the
 * rules are in AchievementSearchRepository.
 *
 * - It searches from three characters on, a moment after the last key. Before that the page says what is searched.
 * - Settings live in the URL: q, app_id, descriptions=0 (default: also in descriptions), page.
 * - A hit in the English name shows that name below the one in the chosen language. What was typed is marked; a word
 *   that is only similar is not. A hidden description is searched too, but stays covered.
 * - A chosen group or comparison (useChosenGroup) does not change the hits, only whom "k of n" and the panel count.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, useId, watch } from 'vue'

import { nameRanges, searchText } from '@/achievementSearch'
import type { AchievementSearchPage, GameNames } from '@/api/types'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import GamePicker from '@/components/GamePicker.vue'
import HighlightedText from '@/components/HighlightedText.vue'
import ListedAchievementItem from '@/components/ListedAchievementItem.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useChosenGroup } from '@/composables/useChosenGroup'
import { useDebounced } from '@/composables/useDebounced'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { achievementKey, useOpenRow } from '@/composables/useOpenRow'
import { usePagedList } from '@/composables/usePagedList'
import { useQueryParams } from '@/composables/useQueryParams'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { languageOf, useI18n } from '@/i18n'

/** Milliseconds */
const TYPING_PAUSE = 300

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const params = useQueryParams()
const { choice } = useChosenGroup()
const switchId = useId()

// --- Settings from the URL ---

const typed = useUrlSearch()
/** null: too short */
const wanted = computed(() => searchText(typed.value))
const searched = useDebounced(() => wanted.value, TYPING_PAUSE)

const appId = computed({
  get: () => params.getPositive('app_id') ?? null,
  set: (id) => { setFilters({ app_id: id === null ? undefined : String(id) }) },
})
const inDescriptions = computed({
  get: () => params.get('descriptions') !== '0',
  set: (on) => { setFilters({ descriptions: on ? undefined : '0' }) },
})

const { data: games, error: gamesError } = useAnswer<GameNames[]>(() => `/api/games?lang=${encodeURIComponent(languageOf(locale.value))}`)

// --- The hits ---

const { result, loading, error, url, page, pageCount, pageText, setFilters } = usePagedList<AchievementSearchPage>(() => {
  if (wanted.value === null || searched.value === null) return null
  const query: Record<string, string> = { q: searched.value, ...choice.value }
  if (inDescriptions.value) query.descriptions = '1'
  if (appId.value !== null) query.app_id = String(appId.value)
  return { path: '/api/achievements/search', query }
})
// The next search must not begin with the hits of the last one
watch(wanted, (text) => {
  if (text === null) result.value = null
})
const outdated = computed(() => loading.value || searched.value !== wanted.value)

const { isOpen, toggleRow } = useOpenRow(url)

const summary = computed(() => {
  if (!result.value || result.value.total === 0) return null
  const { total, games: gameCount } = result.value
  const parts = [
    t('achievementSearch.count', {
      achievements: t('achievementSearch.achievements', { count: formatNumber(total) }, total),
      games: t('achievementSearch.games', { count: formatNumber(gameCount) }, gameCount),
    }),
  ]
  if (total > 1) parts.push(t('playerGames.bestFirst'))
  if (pageText.value !== null) parts.push(pageText.value)
  return parts.join(' · ')
})

const shownError = computed(() => error.value ?? gamesError.value)
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-3 mb-2">
    <div class="search">
      <FuzzySearchInput v-model="typed" :placeholder="t('achievementSearch.placeholder')" />
    </div>
    <GamePicker v-model="appId" :games="games ?? []" :placeholder="t('openList.gameFilter')" />
    <div class="form-check form-switch mb-0">
      <input :id="switchId" v-model="inDescriptions" class="form-check-input" type="checkbox" />
      <label class="form-check-label small" :for="switchId">{{ t('achievementSearch.inDescriptions') }}</label>
    </div>
  </div>

  <BAlert :model-value="shownError !== null" variant="danger">{{ shownError }}</BAlert>

  <div v-if="wanted === null" class="card">
    <div class="card-body text-center text-body-secondary py-4">
      <i class="bi bi-search fs-3" aria-hidden="true"></i>
      <div>{{ t('achievementSearch.tooShort') }}</div>
    </div>
  </div>
  <div v-else-if="result === null && error === null" class="text-center py-4">
    <BSpinner :label="t('common.loading')" />
  </div>
  <template v-else-if="result">
    <p v-if="summary" class="small text-body-secondary mb-2" aria-live="polite">{{ summary }}</p>
    <div v-if="result.total === 0" class="card" :class="{ 'opacity-50': outdated }">
      <div class="card-body text-center text-body-secondary py-4">
        <i class="bi bi-search fs-3" aria-hidden="true"></i>
        <div>{{ t('achievementSearch.noMatch') }}</div>
      </div>
    </div>
    <div v-else class="d-flex flex-column gap-1" :class="{ 'opacity-50': outdated }">
      <ListedAchievementItem
        v-for="item in result.items"
        :key="achievementKey(item)"
        :achievement="item"
        :have="item.have"
        :owners="item.owners"
        :marked="searched ?? ''"
        :mark-description="inDescriptions"
        :expanded="isOpen(achievementKey(item))"
        @toggle="toggleRow(achievementKey(item))"
      >
        <template #below-name>
          <div v-if="item.found_in === 'name_english' && item.name_english !== null" class="small text-body-secondary" lang="en">
            <HighlightedText :text="item.name_english" :ranges="nameRanges(item.name_english, searched ?? '')" />
          </div>
        </template>
      </ListedAchievementItem>
    </div>
    <PaginationBar v-model="page" :page-count="pageCount" class="mt-3" />
  </template>
</template>

<style scoped>
.search {
  flex: 1 1 16rem;
  max-width: 24rem;
}
</style>
