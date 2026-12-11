<script setup lang="ts">
/**
 * Sub-page "Games" of a profile (T5, PLAN_frontend/prototyp_T5.html): every owned game with the account's progress.
 * The whole list comes in one answer; search (Fuse.js), status filter and sorting happen here (CONVENTIONS.md §12).
 *
 * - Three views, chosen with icon buttons above the list and remembered in the browser: table, rows like Steam with a
 *   large header image (default), tiles (GameList). Every view sorts with a select next to them, so it does not vanish in one;
 *   the table also by its column heads (both set the same sorting).
 * - While searching, the best hits come first; a link shows hits hidden by the status filter.
 * - Games without achievements only show in their own filter (and "All").
 * - Filter, search and sorting live in the URL (useQueryParams), so "back" from a game leads to the same list.
 * - The key figures over all games are in the profile's head (useProfileTiles), computed by the server; this page
 *   repeated them until 2026-12-02.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, shallowRef, ref, watch } from 'vue'
import { useRoute, type RouteLocationRaw } from 'vue-router'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AccountGame } from '@/api/types'
import FilterPills from '@/components/FilterPills.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import GameCountLine from '@/components/GameCountLine.vue'
import GameList from '@/components/GameList.vue'
import GameProgress from '@/components/GameProgress.vue'
import GameViewSwitch from '@/components/GameViewSwitch.vue'
import SortableHeader from '@/components/SortableHeader.vue'
import SortSelect from '@/components/SortSelect.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useGameName } from '@/composables/useGameName'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { usePlayerProfile } from '@/composables/usePlayerProfile'
import { useQueryParams } from '@/composables/useQueryParams'
import type { SortValue } from '@/composables/useSorting'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { useUrlSorting } from '@/composables/useUrlSorting'
import { GAME_LIST_VIEWS } from '@/gameList'
import { languageOf, useI18n } from '@/i18n'

const { t, locale } = useI18n()
const { formatPlaytime } = useNumberFormat()
const { formatDate, formatDateTime } = useDateFormat()
const route = useRoute()
const params = useQueryParams()
const { account } = usePlayerProfile()

const accountId = computed(() => String(route.params.id))
const games = shallowRef<AccountGame[] | null>(null)
const error = ref<string | null>(null)

/** Names come in the chosen language, so a language switch loads the list again */
async function load(id: string): Promise<void> {
  const language = languageOf(locale.value)
  error.value = null
  try {
    const answer = await getJson<AccountGame[]>(`/api/accounts/${encodeURIComponent(id)}/games?lang=${encodeURIComponent(language)}`)
    // An older answer (other account, other language) arriving late must not replace the newer one
    if (id === accountId.value && languageOf(locale.value) === language) games.value = answer
  } catch (caught) {
    error.value = errorMessage(caught)
  }
}

watch(
  accountId,
  (id) => {
    games.value = null
    void load(id)
  },
  { immediate: true },
)
watch(locale, () => load(accountId.value))

// --- Status filter ---

const hasAchievements = (game: AccountGame) => game.achievements > 0
const known = (game: AccountGame): game is AccountGame & { unlocked: number } => hasAchievements(game) && game.unlocked !== null

const FILTERS = {
  withAchievements: hasAchievements,
  started: (game: AccountGame) => known(game) && game.unlocked > 0 && game.unlocked < game.achievements,
  notStarted: (game: AccountGame) => known(game) && game.unlocked === 0,
  perfect: (game: AccountGame) => known(game) && game.unlocked === game.achievements,
  // Unknown or possibly outdated (CONVENTIONS.md §12); the outdated ones also count in the filters above
  missing: (game: AccountGame) => hasAchievements(game) && (game.unlocked === null || game.achievements_status !== 'fetched'),
  withoutAchievements: (game: AccountGame) => !hasAchievements(game),
  all: () => true,
} satisfies Record<string, (game: AccountGame) => boolean>
type FilterKey = keyof typeof FILTERS
const FILTER_KEYS = Object.keys(FILTERS) as FilterKey[]

const DEFAULT_FILTER: FilterKey = 'withAchievements'
const filter = computed({
  get: () => params.getChoice('filter', { choices: FILTER_KEYS, fallback: DEFAULT_FILTER }),
  set: (value) => { params.set({ filter: value === DEFAULT_FILTER ? undefined : value }) },
})
const filterOptions = computed(() =>
  FILTER_KEYS.map((key) => ({ key, label: t(`playerGames.filters.${key}`), count: (games.value ?? []).filter(FILTERS[key]).length })),
)

// --- Search ---

const query = useUrlSearch()
const { hits, hitOf } = useFuzzySearch(() => games.value ?? [], ['name', 'name_english'], query)

// --- Sorting ---

const SORT_KEYS = ['name', 'progress', 'unlocked', 'playtime', 'lastUnlocked'] as const
type SortKey = (typeof SORT_KEYS)[number]
const sorting = useUrlSorting<SortKey>({
  keys: SORT_KEYS,
  initialKey: 'lastUnlocked',
  initialDirection: -1,
  // Names A–Z, everything else largest or most recent first
  firstDirection: (key) => (key === 'name' ? 1 : -1),
})
const sortOptions = computed(() => SORT_KEYS.map((key) => ({ key, label: t(`playerGames.sort.${key}`) })))

const displayName = useGameName()

/** null: unknown or not applicable, always sorted to the end */
function sortValue(game: AccountGame, key: SortKey): SortValue {
  switch (key) {
    case 'name':
      return displayName(game)
    case 'progress':
      return known(game) ? game.unlocked / game.achievements : null
    case 'unlocked':
      return known(game) ? game.unlocked : null
    case 'playtime':
      return game.playtime_minutes
    case 'lastUnlocked':
      return game.last_unlocked_at === null ? null : Date.parse(game.last_unlocked_at)
  }
}

const compare = sorting.comparator<AccountGame>(sortValue, (a, b) => sorting.collator.value.compare(displayName(a), displayName(b)))

// --- The list ---

const rows = computed(() => {
  const test = FILTERS[filter.value]
  // Searching: best hits first (decided at the prototype), the sorting applies again once the field is empty
  if (hits.value) return hits.value.map((hit) => hit.item).filter(test)
  return (games.value ?? []).filter(test).sort(compare)
})
/** Hits the status filter hides */
const hitsElsewhere = computed(() => (hits.value ? hits.value.length - rows.value.length : 0))

const view = useStoredChoice('player-games-view', GAME_LIST_VIEWS, 'rows')

function gameLink(game: AccountGame): RouteLocationRaw {
  return { name: 'game', params: { appId: game.app_id }, query: { account: accountId.value } }
}

const lastUnlockedText = (game: AccountGame) =>
  game.last_unlocked_at ? t('playerGames.lastUnlockedOn', { date: formatDate(game.last_unlocked_at) }) : null
</script>

<template>
  <p v-if="account && !account.data_shown" class="text-body-secondary">{{ t('playerGames.notShown') }}</p>
  <template v-else>
    <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
    <div v-if="games === null && error === null" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>

    <template v-if="games">
      <p v-if="games.length === 0" class="text-body-secondary">{{ t('playerGames.empty') }}</p>
      <template v-else>
        <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
          <div class="search">
            <FuzzySearchInput v-model="query" :placeholder="t('playerGames.search')" />
          </div>
          <div class="d-flex align-items-center gap-2 ms-auto">
            <SortSelect :sorting="sorting" :options="sortOptions" />
            <GameViewSwitch v-model="view" />
          </div>
        </div>

        <FilterPills v-model="filter" :options="filterOptions" :label="t('playerGames.filters.label')" class="mb-2" />

        <GameCountLine :count="rows.length" :query="query" :hidden="hitsElsewhere" class="d-block mb-2" @show-all="filter = 'all'" />

        <GameList :games="rows" :view="view" :link-to="gameLink" :hit-of="hitOf">
          <template #head>
            <SortableHeader
              v-for="key in ['name', 'progress', 'playtime', 'lastUnlocked'] as const"
              :key="key"
              :sorting="sorting"
              :column="key"
              :label="t(`playerGames.sort.${key}`)"
              :class="{ 'text-end': key === 'playtime' || key === 'lastUnlocked', [`${key}-column`]: key === 'name' || key === 'progress' }"
            />
          </template>
          <template #cells="{ game }">
            <td><GameProgress :game="game" /></td>
            <td class="text-end small num">{{ formatPlaytime(game.playtime_minutes) }}</td>
            <td class="text-end small num">
              <span v-if="game.last_unlocked_at" :title="formatDateTime(game.last_unlocked_at)">{{ formatDate(game.last_unlocked_at) }}</span>
              <span v-else class="text-body-secondary">–</span>
            </td>
          </template>
          <template #row="{ game }">
            <div class="small text-body-secondary mb-1">
              {{ t('playerGames.played', { time: formatPlaytime(game.playtime_minutes) }) }}
              <template v-if="lastUnlockedText(game)"> · {{ lastUnlockedText(game) }}</template>
            </div>
            <GameProgress :game="game" />
          </template>
          <template #tile="{ game }">
            <div class="small text-body-secondary mb-1">{{ formatPlaytime(game.playtime_minutes) }}</div>
            <GameProgress :game="game" compact />
          </template>
        </GameList>
      </template>
    </template>
  </template>
</template>

<style scoped>
.search {
  flex: 1 1 16rem;
  max-width: 24rem;
}

.name-column {
  min-width: 14rem;
}

.progress-column {
  min-width: 15rem;
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
</style>
