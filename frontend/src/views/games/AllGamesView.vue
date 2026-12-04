<script setup lang="ts">
/**
 * "All games" (T13, variant A of PLAN_frontend/prototyp_T13.html): key figures and every game in the database, also
 * those without achievements. The whole list comes in one answer; search (Fuse.js, also by the English name), filters,
 * sorting and pages happen here (CONVENTIONS.md §12) and live in the URL.
 *
 * - The three views of the list are those of a profile's games (GameList), remembered for this page on its own.
 * - The numbers at the filters count the hits of the search, each filter with the other one applied.
 * - While searching, the best hits come first; a link shows hits hidden by the filters, another one searches for
 *   achievements with the same text.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, useId, useTemplateRef } from 'vue'

import { searchText } from '@/achievementSearch'
import type { AppType, GameSummary, StatsOverview } from '@/api/types'
import AverageRate from '@/components/AverageRate.vue'
import FilterPills from '@/components/FilterPills.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import GameCountLine from '@/components/GameCountLine.vue'
import GameList from '@/components/GameList.vue'
import GameViewSwitch from '@/components/GameViewSwitch.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import SortableHeader from '@/components/SortableHeader.vue'
import SortSelect from '@/components/SortSelect.vue'
import StatCard from '@/components/StatCard.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useGameLink } from '@/composables/useGameLink'
import { useGameName } from '@/composables/useGameName'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import type { SortValue } from '@/composables/useSorting'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { useBrowserPages } from '@/composables/useUrlPage'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { useUrlSorting } from '@/composables/useUrlSorting'
import { GAME_LIST_VIEWS } from '@/gameList'
import { languageOf, useI18n } from '@/i18n'
import { RARE_BELOW } from '@/rarity'

const { t, locale } = useI18n()
const { formatNumber, formatSteamPercent } = useNumberFormat()
const params = useQueryParams()
const gameLink = useGameLink()
const displayName = useGameName()
const typeId = useId()

// --- Key figures ---

const { data: overview, error: overviewError } = useAnswer<StatsOverview>('/api/stats/overview')

const figures = computed(() => {
  if (!overview.value) return []
  const { games: all, achievements } = overview.value
  return [
    { label: t('games.figures.total'), value: all.total },
    { label: t('games.figures.withAchievements'), value: all.with_achievements },
    { label: t('games.figures.achievements'), value: achievements.total },
    { label: t('games.figures.rare', { limit: formatSteamPercent(RARE_BELOW) }), value: achievements.rare },
  ]
})

// --- Search and filters ---

const { data: games, error: gamesError } = useAnswer<GameSummary[]>(() => `/api/stats/games/summary?lang=${encodeURIComponent(languageOf(locale.value))}`)

const query = useUrlSearch()
const { hits, hitOf } = useFuzzySearch(() => games.value ?? [], ['name', 'name_english'], query)
/** Every game, or while searching the hits, best first */
const found = computed(() => hits.value?.map((hit) => hit.item) ?? games.value ?? [])

const FILTERS = {
  all: () => true,
  withAchievements: (game: GameSummary) => game.achievements > 0,
  withoutAchievements: (game: GameSummary) => game.achievements === 0,
} satisfies Record<string, (game: GameSummary) => boolean>
type FilterKey = keyof typeof FILTERS
const FILTER_KEYS = Object.keys(FILTERS) as FilterKey[]

const filter = computed({
  get: () => params.getChoice('filter', { choices: FILTER_KEYS, fallback: 'all' }),
  set: (value) => { params.set({ filter: value === 'all' ? undefined : value, page: undefined }) },
})

const TYPES: readonly AppType[] = ['game', 'demo', 'mod', 'software', 'beta']
/** '' for every type */
const type = computed<AppType | ''>({
  get: () => params.getChoice<AppType | ''>('type', { choices: TYPES, fallback: '' }),
  set: (value) => { params.set({ type: value || undefined, page: undefined }) },
})

const hasType = (game: GameSummary) => type.value === '' || game.app_type === type.value
const ofType = computed(() => found.value.filter(hasType))
const ofFilter = computed(() => found.value.filter(FILTERS[filter.value]))

const filterOptions = computed(() =>
  FILTER_KEYS.map((key) => ({ key, label: t(`games.all.filters.${key}`), count: ofType.value.filter(FILTERS[key]).length })),
)
const typeOptions = computed(() => [
  { key: '', label: t('games.all.anyType'), count: ofFilter.value.length },
  ...TYPES.map((key) => ({ key, label: t(`appType.${key}`), count: ofFilter.value.filter((game) => game.app_type === key).length })),
])

function showAll(): void {
  params.set({ filter: undefined, type: undefined, page: undefined })
}

/** null while the text is too short for the search for achievements */
const achievementQuery = computed(() => searchText(query.value))

// --- Sorting ---

const SORT_KEYS = ['name', 'achievements', 'players', 'average', 'rarest', 'mostCommon'] as const
type SortKey = (typeof SORT_KEYS)[number]
const sorting = useUrlSorting<SortKey>({
  keys: SORT_KEYS,
  initialKey: 'players',
  initialDirection: -1,
  // Names A–Z, the rarest achievement first, everything else largest first
  firstDirection: (key) => (key === 'name' || key === 'rarest' ? 1 : -1),
})
const sortOptions = computed(() => SORT_KEYS.map((key) => ({ key, label: t(`games.all.sort.${key}`) })))

/** null: no achievements, always sorted to the end */
function sortValue(game: GameSummary, key: SortKey): SortValue {
  switch (key) {
    case 'name':
      return displayName(game)
    case 'achievements':
      return game.achievements
    case 'players':
      return game.owners
    case 'average':
      return game.percentages?.average ?? null
    case 'rarest':
      return game.percentages?.rarest.global_percent ?? null
    case 'mostCommon':
      return game.percentages?.most_common.global_percent ?? null
  }
}

const compare = sorting.comparator<GameSummary>(sortValue, (a, b) => sorting.collator.value.compare(displayName(a), displayName(b)))

// --- The list ---

const rows = computed(() => {
  const shown = ofType.value.filter(FILTERS[filter.value])
  // Searching: best hits first, as in the other lists
  return hits.value ? shown : shown.sort(compare)
})
/** Hits the filters hide */
const hitsElsewhere = computed(() => (hits.value ? hits.value.length - rows.value.length : 0))

const top = useTemplateRef<HTMLElement>('top')
const { page, pageCount, pageRows, pageText } = useBrowserPages(rows, top)
const view = useStoredChoice('all-games-view', GAME_LIST_VIEWS, 'table')

const summaryText = (game: GameSummary) =>
  [
    game.achievements ? t('games.all.achievements', { count: formatNumber(game.achievements) }, game.achievements) : t('games.all.noAchievements'),
    t('games.all.players', { count: formatNumber(game.owners) }, game.owners),
  ].join(' · ')
</script>

<template>
  <BAlert :model-value="overviewError !== null" variant="danger">{{ overviewError }}</BAlert>
  <div v-if="overview" class="row g-3 mb-4">
    <div v-for="figure in figures" :key="figure.label" class="col-6 col-xl-3">
      <StatCard :label="figure.label" :value="formatNumber(figure.value)" />
    </div>
  </div>

  <BAlert :model-value="gamesError !== null" variant="danger">{{ gamesError }}</BAlert>
  <div v-if="games === null && gamesError === null" class="text-center py-4">
    <BSpinner :label="t('common.loading')" />
  </div>

  <p v-if="games?.length === 0" class="text-body-secondary">{{ t('games.all.empty') }}</p>
  <div v-else-if="games" ref="top" class="list">
    <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
      <div class="search">
        <FuzzySearchInput v-model="query" :placeholder="t('playerGames.search')" />
      </div>
      <div class="d-flex flex-wrap align-items-center gap-2 ms-auto">
        <SortSelect :sorting="sorting" :options="sortOptions" />
        <GameViewSwitch v-model="view" />
      </div>
    </div>

    <div class="d-flex flex-wrap align-items-center column-gap-3 row-gap-2 mb-2">
      <FilterPills v-model="filter" :options="filterOptions" :label="t('games.all.filters.label')" />
      <div class="d-flex align-items-center gap-1">
        <label :for="typeId" class="small text-body-secondary">{{ t('games.all.type') }}</label>
        <select :id="typeId" v-model="type" class="form-select form-select-sm w-auto">
          <option v-for="option in typeOptions" :key="option.key" :value="option.key">{{ option.label }} ({{ formatNumber(option.count) }})</option>
        </select>
      </div>
    </div>

    <GameCountLine :count="rows.length" :query="query" :hidden="hitsElsewhere" class="d-block mb-2" @show-all="showAll">
      <template v-if="pageText"> · {{ pageText }}</template>
      <!-- The empty list has the link below its text -->
      <template v-if="achievementQuery !== null && rows.length > 0">
        ·
        <RouterLink :to="{ name: 'achievements-search', query: { q: achievementQuery } }">{{ t('games.all.searchAchievements', { query: achievementQuery }) }}</RouterLink>
      </template>
    </GameCountLine>

    <GameList :games="pageRows" :view="view" :link-to="(game) => gameLink(game.app_id)" :hit-of="hitOf">
      <template #no-match>
        <RouterLink v-if="achievementQuery !== null" :to="{ name: 'achievements-search', query: { q: achievementQuery } }">
          {{ t('games.all.searchAchievements', { query: achievementQuery }) }}
        </RouterLink>
      </template>
      <template #name-extra="{ game }">
        <span v-if="game.app_type !== 'game'" class="badge text-bg-secondary fw-normal ms-1">{{ t(`appType.${game.app_type}`) }}</span>
      </template>
      <template #head>
        <SortableHeader
          v-for="key in SORT_KEYS"
          :key="key"
          :sorting="sorting"
          :column="key"
          :label="t(`games.all.sort.${key}`)"
          :class="[`${key}-column`, { 'text-end': key === 'achievements' || key === 'players' }]"
        />
      </template>
      <template #cells="{ game }">
        <td class="text-end small num">{{ game.achievements ? formatNumber(game.achievements) : '–' }}</td>
        <td class="text-end small num">{{ formatNumber(game.owners) }}</td>
        <td><AverageRate :value="game.percentages?.average ?? null" /></td>
        <td v-for="key in ['rarest', 'most_common'] as const" :key="key" class="achievement">
          <template v-if="game.percentages">
            <div class="small num">{{ formatSteamPercent(game.percentages[key].global_percent) }}</div>
            <div class="small text-body-secondary text-truncate" :title="game.percentages[key].name ?? game.percentages[key].api_name">
              {{ game.percentages[key].name ?? game.percentages[key].api_name }}
            </div>
          </template>
          <span v-else class="text-body-secondary">–</span>
        </td>
      </template>
      <template #row="{ game }">
        <div class="small text-body-secondary mb-1">
          {{ summaryText(game) }}
          <template v-if="game.percentages"> · {{ t('games.all.rarest', { percent: formatSteamPercent(game.percentages.rarest.global_percent) }) }}</template>
        </div>
        <AverageRate v-if="game.percentages" :value="game.percentages.average" />
      </template>
      <template #tile="{ game }">
        <div class="small text-body-secondary mb-1">{{ summaryText(game) }}</div>
        <AverageRate v-if="game.percentages" :value="game.percentages.average" />
      </template>
    </GameList>
    <PaginationBar v-model="page" :page-count="pageCount" class="mt-3" />
  </div>
</template>

<style scoped>
/* Below the navbar when another page scrolls here */
.list {
  scroll-margin-top: 5rem;
}

.search {
  flex: 1 1 16rem;
  max-width: 24rem;
}

.name-column {
  min-width: 11rem;
}

.average-column {
  min-width: 8.5rem;
}

.achievement {
  min-width: 7rem;
  max-width: 8.5rem;
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
</style>
