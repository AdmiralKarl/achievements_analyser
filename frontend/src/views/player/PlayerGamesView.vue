<script setup lang="ts">
/**
 * Sub-page "Games" of a profile (T5, PLAN_frontend/prototyp_T5.html): every owned game with the account's progress.
 * The whole list comes in one answer; search (Fuse.js), status filter and sorting happen here (CONVENTIONS.md §12).
 *
 * - Three views, chosen with icon buttons above the list and remembered in the browser: table, rows like Steam with a
 *   large header image (default), tiles. Every view sorts with a select next to them, so it does not vanish in one;
 *   the table also by its column heads (both set the same sorting).
 * - While searching, the best hits come first; a link shows hits hidden by the status filter.
 * - Games without achievements only show in their own filter (and "All").
 * - Only games with known unlocks count towards the figures (CONVENTIONS.md §12).
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, shallowRef, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter, type RouteLocationRaw } from 'vue-router'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AccountGame } from '@/api/types'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import GameImage from '@/components/GameImage.vue'
import GameName from '@/components/GameName.vue'
import GameProgress from '@/components/GameProgress.vue'
import StatCard from '@/components/StatCard.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { usePlayerProfile } from '@/composables/usePlayerProfile'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { languageOf } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber, formatShare, formatPlaytime } = useNumberFormat()
const { formatDate, formatDateTime } = useDateFormat()
const route = useRoute()
const router = useRouter()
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
const known = (game: AccountGame) => hasAchievements(game) && game.unlocked !== null

const FILTERS = {
  withAchievements: hasAchievements,
  started: (game: AccountGame) => known(game) && game.unlocked! > 0 && game.unlocked! < game.achievements,
  notStarted: (game: AccountGame) => known(game) && game.unlocked === 0,
  perfect: (game: AccountGame) => known(game) && game.unlocked === game.achievements,
  // Unknown or possibly outdated (CONVENTIONS.md §12); the outdated ones also count in the filters above
  missing: (game: AccountGame) => hasAchievements(game) && (game.unlocked === null || game.achievements_status !== 'fetched'),
  withoutAchievements: (game: AccountGame) => !hasAchievements(game),
  all: () => true,
} satisfies Record<string, (game: AccountGame) => boolean>
type FilterKey = keyof typeof FILTERS
const FILTER_KEYS = Object.keys(FILTERS) as FilterKey[]

const filter = ref<FilterKey>('withAchievements')
const filterCounts = computed(() =>
  Object.fromEntries(FILTER_KEYS.map((key) => [key, (games.value ?? []).filter(FILTERS[key]).length])) as Record<FilterKey, number>,
)

// --- Search ---

const query = ref('')
const { hits, hitOf } = useFuzzySearch(() => games.value ?? [], ['name', 'name_english'], query)

// --- Sorting ---

const SORT_KEYS = ['name', 'progress', 'unlocked', 'playtime', 'lastUnlocked'] as const
type SortKey = (typeof SORT_KEYS)[number]
const sortKey = ref<SortKey>('lastUnlocked')
/** 1 ascending, -1 descending */
const sortDirection = ref<1 | -1>(-1)

function sortBy(key: SortKey): void {
  if (key === sortKey.value) {
    sortDirection.value = sortDirection.value === 1 ? -1 : 1
  } else {
    sortKey.value = key
    // Names A–Z, everything else largest or most recent first
    sortDirection.value = key === 'name' ? 1 : -1
  }
}

function ariaSort(key: SortKey): 'ascending' | 'descending' | 'none' {
  if (key !== sortKey.value) return 'none'
  return sortDirection.value === 1 ? 'ascending' : 'descending'
}

const displayName = (game: AccountGame) => game.name ?? game.name_english ?? t('player.unnamedGame', { appId: game.app_id })

/** null: unknown or not applicable, always sorted to the end */
function sortValue(game: AccountGame, key: SortKey): string | number | null {
  switch (key) {
    case 'name':
      return displayName(game)
    case 'progress':
      return known(game) ? game.unlocked! / game.achievements : null
    case 'unlocked':
      return known(game) ? game.unlocked : null
    case 'playtime':
      return game.playtime_minutes
    case 'lastUnlocked':
      return game.last_unlocked_at === null ? null : Date.parse(game.last_unlocked_at)
  }
}

const collator = computed(() => new Intl.Collator(locale.value, { sensitivity: 'base', numeric: true }))

function compare(a: AccountGame, b: AccountGame): number {
  const x = sortValue(a, sortKey.value)
  const y = sortValue(b, sortKey.value)
  if (x === null || y === null) {
    if (x !== y) return x === null ? 1 : -1
    return collator.value.compare(displayName(a), displayName(b))
  }
  const order = typeof x === 'string' && typeof y === 'string' ? collator.value.compare(x, y) : Number(x) - Number(y)
  // Equal values: by name, so the order does not jump
  return order * sortDirection.value || collator.value.compare(displayName(a), displayName(b))
}

// --- The list ---

const rows = computed(() => {
  const test = FILTERS[filter.value]
  // Searching: best hits first (decided at the prototype), the sorting applies again once the field is empty
  if (hits.value) return hits.value.map((hit) => hit.item).filter(test)
  return (games.value ?? []).filter(test).sort(compare)
})
/** Hits the status filter hides */
const hitsElsewhere = computed(() => (hits.value ? hits.value.length - rows.value.length : 0))

const VIEWS = ['table', 'rows', 'tiles'] as const
const VIEW_ICONS: Record<(typeof VIEWS)[number], string> = { table: 'bi-table', rows: 'bi-view-list', tiles: 'bi-grid-3x2-gap-fill' }
const view = useStoredChoice('player-games-view', VIEWS, 'rows')

function gameLink(game: AccountGame): RouteLocationRaw {
  return { name: 'game', params: { appId: game.app_id }, query: { account: accountId.value } }
}

function openGame(game: AccountGame, event: MouseEvent): void {
  // The name is a link itself; a click on it must not navigate twice
  if ((event.target as HTMLElement).closest('a')) return
  void router.push(gameLink(game))
}

// --- Key figures over the games with known unlocks (CONVENTIONS.md §12) ---

const figures = computed(() => {
  const counted = (games.value ?? []).filter(known)
  const shares = counted.map((game) => game.unlocked! / game.achievements)
  const startedShares = shares.filter((share) => share > 0)
  const mean = (values: number[]) => (values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null)
  const unlocked = counted.reduce((sum, game) => sum + game.unlocked!, 0)
  const total = counted.reduce((sum, game) => sum + game.achievements, 0)
  const share = (value: number | null) => (value === null ? '–' : formatShare(value))
  return [
    {
      key: 'averageSteam',
      value: share(mean(startedShares)),
      info: t('playerGames.figures.averageSteam.info'),
      // Nothing known (e.g. all hidden): "over 0 games" would only add noise to the dash
      sub: startedShares.length ? t('playerGames.figures.averageSteam.sub', { count: formatNumber(startedShares.length) }, startedShares.length) : null,
    },
    {
      key: 'averageAll',
      value: share(mean(shares)),
      info: t('playerGames.figures.averageAll.info'),
      sub: shares.length ? t('playerGames.figures.averageAll.sub', { count: formatNumber(shares.length) }, shares.length) : null,
    },
    {
      key: 'achievements',
      value: total ? `${formatNumber(unlocked)} / ${formatNumber(total)}` : '–',
      info: t('playerGames.figures.achievements.info'),
      sub: total ? t('playerGames.figures.achievements.sub', { share: formatShare(unlocked / total) }) : null,
    },
  ]
})

const hitLine = computed(() => {
  const count = rows.value.length
  return query.value.trim()
    ? t('playerGames.hits', { count: formatNumber(count), query: query.value.trim() }, count)
    : t('playerGames.count', { count: formatNumber(count) }, count)
})

const lastUnlockedText = (game: AccountGame) =>
  game.last_unlocked_at ? t('playerGames.lastUnlockedOn', { date: formatDate(game.last_unlocked_at) }) : null
</script>

<template>
  <p v-if="account && !account.is_public" class="text-body-secondary">{{ t('playerGames.private') }}</p>
  <template v-else>
    <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
    <div v-if="games === null && error === null" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>

    <template v-if="games">
      <p v-if="games.length === 0" class="text-body-secondary">{{ t('playerGames.empty') }}</p>
      <template v-else>
        <div class="row g-2 mb-3">
          <div v-for="figure in figures" :key="figure.key" class="col-sm-6 col-lg-4">
            <StatCard :label="t(`playerGames.figures.${figure.key}.label`)" :value="figure.value" :info="figure.info" :sub="figure.sub" />
          </div>
        </div>

        <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
          <div class="search">
            <FuzzySearchInput v-model="query" :placeholder="t('playerGames.search')" />
          </div>
          <div class="d-flex align-items-center gap-2 ms-auto">
            <div class="d-flex align-items-center gap-1">
              <label for="games-sort" class="small text-body-secondary text-nowrap">{{ t('playerGames.sort.label') }}</label>
              <select
                id="games-sort"
                class="form-select form-select-sm w-auto"
                :value="sortKey"
                @change="sortBy(($event.target as HTMLSelectElement).value as SortKey)"
              >
                <option v-for="key in SORT_KEYS" :key="key" :value="key">{{ t(`playerGames.sort.${key}`) }}</option>
              </select>
              <button
                type="button"
                class="btn btn-sm btn-outline-secondary"
                :title="t(sortDirection === 1 ? 'playerGames.sort.ascending' : 'playerGames.sort.descending')"
                :aria-label="t(sortDirection === 1 ? 'playerGames.sort.ascending' : 'playerGames.sort.descending')"
                @click="sortDirection = sortDirection === 1 ? -1 : 1"
              >
                <i class="bi" :class="sortDirection === 1 ? 'bi-sort-up' : 'bi-sort-down'" aria-hidden="true"></i>
              </button>
            </div>
            <div class="btn-group btn-group-sm view-switch" role="group" :aria-label="t('playerGames.view.label')">
              <button
                v-for="choice in VIEWS"
                :key="choice"
                type="button"
                class="btn"
                :class="view === choice ? 'btn-primary' : 'btn-outline-secondary'"
                :title="t(`playerGames.view.${choice}`)"
                :aria-label="t(`playerGames.view.${choice}`)"
                :aria-pressed="view === choice"
                @click="view = choice"
              >
                <i class="bi" :class="VIEW_ICONS[choice]" aria-hidden="true"></i>
              </button>
            </div>
          </div>
        </div>

        <div class="d-flex flex-wrap gap-1 mb-2" role="group" :aria-label="t('playerGames.filters.label')">
          <button
            v-for="key in FILTER_KEYS"
            :key="key"
            type="button"
            class="btn btn-sm rounded-pill filter"
            :class="filter === key ? 'btn-primary' : 'btn-outline-secondary'"
            :aria-pressed="filter === key"
            @click="filter = key"
          >
            {{ t(`playerGames.filters.${key}`) }}
            <span class="badge text-bg-secondary ms-1">{{ formatNumber(filterCounts[key]) }}</span>
          </button>
        </div>

        <p class="small text-body-secondary mb-2" aria-live="polite">
          {{ hitLine }}
          <template v-if="hitsElsewhere > 0">
            ·
            <a href="#" @click.prevent="filter = 'all'">
              {{ t('playerGames.elsewhere', { count: formatNumber(hitsElsewhere) }, hitsElsewhere) }}
            </a>
          </template>
          <template v-if="query.trim() && rows.length > 1"> · {{ t('playerGames.bestFirst') }}</template>
        </p>

        <div v-if="rows.length === 0" class="card">
          <div class="card-body text-center text-body-secondary py-4">
            <i class="bi bi-search fs-3" aria-hidden="true"></i>
            <div>{{ t('playerGames.noMatch') }}</div>
          </div>
        </div>

        <!-- A: table, sorted by its column heads (as PlayersView) -->
        <div v-else-if="view === 'table'" class="table-responsive">
          <table class="table table-hover align-middle mb-0 games-table">
            <thead>
              <tr>
                <th scope="col"><span class="visually-hidden">{{ t('playerGames.columns.image') }}</span></th>
                <th v-for="key in ['name', 'progress', 'playtime', 'lastUnlocked'] as const" :key="key" scope="col" :aria-sort="ariaSort(key)"
                  :class="{ 'text-end': key === 'playtime' || key === 'lastUnlocked', [`${key}-column`]: key === 'name' || key === 'progress' }">
                  <button type="button" class="sort-button" :title="t('players.sortBy', { column: t(`playerGames.sort.${key}`) })" @click="sortBy(key)">
                    {{ t(`playerGames.sort.${key}`) }}
                    <i
                      class="bi"
                      :class="key === sortKey ? (sortDirection === 1 ? 'bi-caret-up-fill' : 'bi-caret-down-fill') : 'bi-caret-down invisible'"
                      aria-hidden="true"
                    ></i>
                  </button>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="game in rows" :key="game.app_id" class="game-row" @click="openGame(game, $event)">
                <td class="image-cell"><GameImage :name="displayName(game)" :url="game.header_url" :width="92" /></td>
                <td>
                  <RouterLink :to="gameLink(game)" class="text-decoration-none text-reset">
                    <GameName :game="game" :hit="hitOf.get(game)" />
                  </RouterLink>
                </td>
                <td><GameProgress :game="game" /></td>
                <td class="text-end small num">{{ formatPlaytime(game.playtime_minutes) }}</td>
                <td class="text-end small num">
                  <span v-if="game.last_unlocked_at" :title="formatDateTime(game.last_unlocked_at)">{{ formatDate(game.last_unlocked_at) }}</span>
                  <span v-else class="text-body-secondary">–</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- B: rows like Steam with a large header image (default) -->
        <ul v-else-if="view === 'rows'" class="list-unstyled d-flex flex-column gap-2 mb-0">
          <li v-for="game in rows" :key="game.app_id">
            <RouterLink :to="gameLink(game)" class="game-card steam-row d-flex flex-wrap align-items-center gap-3 p-2">
              <GameImage :name="displayName(game)" :url="game.header_url" :width="184" />
              <div class="flex-grow-1 row-body">
                <GameName :game="game" :hit="hitOf.get(game)" />
                <div class="small text-body-secondary mb-1">
                  {{ t('playerGames.played', { time: formatPlaytime(game.playtime_minutes) }) }}
                  <template v-if="lastUnlockedText(game)"> · {{ lastUnlockedText(game) }}</template>
                </div>
                <GameProgress :game="game" />
              </div>
            </RouterLink>
          </li>
        </ul>

        <!-- C: tiles -->
        <ul v-else class="row g-3 list-unstyled mb-0">
          <li v-for="game in rows" :key="game.app_id" class="col-sm-6 col-md-4 col-xl-3">
            <RouterLink :to="gameLink(game)" class="game-card card h-100">
              <GameImage :name="displayName(game)" :url="game.header_url" class="card-img-top" />
              <div class="card-body p-2">
                <GameName :game="game" :hit="hitOf.get(game)" />
                <div class="small text-body-secondary mb-1">{{ formatPlaytime(game.playtime_minutes) }}</div>
                <GameProgress :game="game" compact />
              </div>
            </RouterLink>
          </li>
        </ul>
      </template>
    </template>
  </template>
</template>

<style scoped>
.search {
  flex: 1 1 16rem;
  max-width: 24rem;
}

.filter .badge {
  font-weight: normal;
}

.view-switch .btn {
  min-width: 2.25rem;
}

.games-table .game-row {
  cursor: pointer;
}

.image-cell {
  width: 108px;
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

.sort-button {
  all: unset;
  cursor: pointer;
  white-space: nowrap;
}

.sort-button:hover,
.sort-button:focus-visible {
  color: var(--bs-link-color);
}

.sort-button:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}

.game-card {
  color: inherit;
  text-decoration: none;
  border: 1px solid var(--bs-border-color);
}

.game-card:hover,
.game-card:focus-visible {
  border-color: var(--bs-link-color);
}

.steam-row {
  background-color: var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius);
}

.row-body {
  min-width: 14rem;
}
</style>
