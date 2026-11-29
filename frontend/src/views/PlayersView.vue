<script setup lang="ts">
/**
 * List of the tracked players: one row per account with its key figures. The whole list comes in one answer;
 * sorting and filtering happen here (CONVENTIONS.md §12). A click on a column head sorts, on a row opens the profile.
 * Private profiles have no figures and stay at the bottom whatever the sorting.
 * The search (FuzzySearchInput, typos allowed) looks in both names; while searching, the best hits come first.
 */
import { BAlert, BBadge, BSpinner, vBTooltip } from 'bootstrap-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AccountListEntry } from '@/api/types'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import HighlightedText from '@/components/HighlightedText.vue'
import PageHeader from '@/components/PageHeader.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useNumberFormat } from '@/composables/useNumberFormat'

const { t, locale } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()
const { formatRelative, formatDateTime } = useDateFormat()
const router = useRouter()

const accounts = ref<AccountListEntry[] | null>(null)
const error = ref<string | null>(null)
const query = ref('')
const { hits, hitOf } = useFuzzySearch(() => accounts.value ?? [], ['name', 'display_name'], query)

onMounted(async () => {
  try {
    accounts.value = await getJson<AccountListEntry[]>('/api/accounts')
  } catch (caught) {
    error.value = errorMessage(caught)
  }
})

type SortKey = 'name' | 'games_with_achievements' | 'unlocked_achievements' | 'average_completion' | 'perfect_games' | 'last_fetched_at'

interface Column {
  key: SortKey
  label: string
  numeric: boolean
}

const columns = computed<Column[]>(() => [
  { key: 'name', label: t('players.columns.player'), numeric: false },
  { key: 'games_with_achievements', label: t('players.columns.gamesWithAchievements'), numeric: true },
  { key: 'unlocked_achievements', label: t('players.columns.achievements'), numeric: true },
  { key: 'average_completion', label: t('players.columns.averageCompletion'), numeric: false },
  { key: 'perfect_games', label: t('players.columns.perfectGames'), numeric: true },
  { key: 'last_fetched_at', label: t('players.columns.lastFetched'), numeric: true },
])

const sortKey = ref<SortKey>('average_completion')
/** 1 ascending, -1 descending */
const sortDirection = ref<1 | -1>(-1)

function sortBy(key: SortKey): void {
  if (key === sortKey.value) {
    sortDirection.value = sortDirection.value === 1 ? -1 : 1
  } else {
    sortKey.value = key
    // Names A–Z; figures largest first; "last fetched" most recent first
    sortDirection.value = key === 'name' ? 1 : -1
  }
}

function ariaSort(key: SortKey): 'ascending' | 'descending' | 'none' {
  if (key !== sortKey.value) return 'none'
  return sortDirection.value === 1 ? 'ascending' : 'descending'
}

/**
 * Figures over the unlocks are unknown when no game with achievements counts yet (none fetched, e.g. all hidden):
 * "0 achievements" would claim more than we know (CONVENTIONS.md §12)
 */
function unlockFigure(account: AccountListEntry, value: number | null): number | null {
  const { games_with_achievements: games, not_counted_games: notCounted } = account
  return games !== null && notCounted !== null && games > 0 && notCounted === games ? null : value
}

/** null: unknown (private profile, nothing fetched, or no unlock yet), always sorted to the end */
function sortValue(account: AccountListEntry, key: SortKey): string | number | null {
  if (key === 'name') return account.name
  if (key === 'last_fetched_at') return Date.parse(account.last_fetched_at)
  if (key === 'games_with_achievements') return account[key]
  return unlockFigure(account, account[key])
}

const collator = computed(() => new Intl.Collator(locale.value, { sensitivity: 'base', numeric: true }))

function compare(a: AccountListEntry, b: AccountListEntry): number {
  if (a.is_public !== b.is_public) return a.is_public ? -1 : 1
  const x = sortValue(a, sortKey.value)
  const y = sortValue(b, sortKey.value)
  if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1
  const order = typeof x === 'string' && typeof y === 'string' ? collator.value.compare(x, y) : Number(x) - Number(y)
  // Equal values: by name, so the order does not jump
  return order * sortDirection.value || collator.value.compare(a.name, b.name)
}

const rows = computed(() => {
  // Searching: best hits first (Fuse.js keeps the order of the list for equal scores)
  if (hits.value) return hits.value.map((hit) => hit.item)
  return [...(accounts.value ?? [])].sort(compare)
})

/**
 * Steam shows the profile page, but no achievement of any game (game details private; the API answers 403).
 * is_public only covers the profile page (Steam's communityvisibilitystate). Until "private" also covers the game
 * details (TODO.md, Accounts), such accounts get a badge of their own.
 */
function hidesAchievements(account: AccountListEntry): boolean {
  const { games_with_achievements: games, hidden_games: hidden } = account
  return games !== null && games > 0 && hidden === games
}

const subtitle = computed(() => {
  if (!accounts.value) return null
  const privateCount = accounts.value.filter((account) => !account.is_public).length
  const hiddenCount = accounts.value.filter(hidesAchievements).length
  const parts = [
    t('players.subtitle', { count: formatNumber(accounts.value.length), private: formatNumber(privateCount) }, accounts.value.length),
    hiddenCount ? t('players.subtitleHidden', { count: formatNumber(hiddenCount) }, hiddenCount) : null,
  ]
  return parts.filter(Boolean).join(', ')
})

function openProfile(account: AccountListEntry, event: MouseEvent): void {
  // The name is a link itself; a click on it must not navigate twice
  if ((event.target as HTMLElement).closest('a')) return
  void router.push({ name: 'player-overview', params: { id: account.id } })
}

const percent = (value: number) => formatShare(value / 100)
const figure = (value: number | null) => (value === null ? '–' : formatNumber(value))
</script>

<template>
  <PageHeader :title="t('players.title')" :subtitle="subtitle">
    <template #actions>
      <FuzzySearchInput v-model="query" :placeholder="t('players.filter')" />
    </template>
  </PageHeader>

  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="accounts === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="accounts">
    <p v-if="accounts.length === 0" class="text-body-secondary">{{ t('players.empty') }}</p>
    <template v-else>
      <div class="table-responsive">
        <table class="table table-hover align-middle players mb-1">
          <thead>
            <tr>
              <th
                v-for="column in columns"
                :key="column.key"
                scope="col"
                :class="{ 'text-end': column.numeric, 'completion-column': column.key === 'average_completion' }"
                :aria-sort="ariaSort(column.key)"
              >
                <button type="button" class="sort-button" :title="t('players.sortBy', { column: column.label })" @click="sortBy(column.key)">
                  {{ column.label }}
                  <i
                    class="bi"
                    :class="column.key === sortKey ? (sortDirection === 1 ? 'bi-caret-up-fill' : 'bi-caret-down-fill') : 'bi-caret-down invisible'"
                    aria-hidden="true"
                  ></i>
                </button>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="account in rows" :key="account.id" class="player-row" @click="openProfile(account, $event)">
              <td>
                <div class="d-flex align-items-center gap-2">
                  <PlayerAvatar :name="account.name" :url="account.avatar_url" />
                  <div>
                    <RouterLink :to="{ name: 'player-overview', params: { id: account.id } }" class="fw-semibold text-decoration-none">
                      <HighlightedText :text="account.name" :ranges="hitOf.get(account)?.matches.name" />
                    </RouterLink>
                    <BBadge v-if="!account.is_public" variant="secondary" class="ms-1">{{ t('players.private') }}</BBadge>
                    <BBadge v-else-if="hidesAchievements(account)" variant="secondary" class="ms-1" :title="t('players.hiddenTitle')">
                      {{ t('players.hidden') }}
                    </BBadge>
                    <div class="small text-body-secondary">
                      <HighlightedText :text="account.display_name" :ranges="hitOf.get(account)?.matches.display_name" />
                    </div>
                  </div>
                </div>
              </td>
              <td class="text-end num">{{ figure(account.games_with_achievements) }}</td>
              <td class="text-end num">{{ figure(unlockFigure(account, account.unlocked_achievements)) }}</td>
              <td>
                <div v-if="account.average_completion !== null" class="d-flex align-items-center gap-2">
                  <span class="num completion-value">{{ percent(account.average_completion) }}</span>
                  <div class="progress flex-grow-1" role="presentation">
                    <div class="progress-bar" :style="{ width: `${account.average_completion}%` }"></div>
                  </div>
                </div>
                <span v-else class="text-body-secondary">–</span>
              </td>
              <td class="text-end num">{{ figure(unlockFigure(account, account.perfect_games)) }}</td>
              <td class="text-end small text-body-secondary text-nowrap">
                <i
                  v-if="account.not_counted_games"
                  v-b-tooltip="t('players.notCounted', { count: formatNumber(account.not_counted_games) }, account.not_counted_games)"
                  class="bi bi-exclamation-triangle text-warning me-1"
                  role="img"
                  tabindex="0"
                  :aria-label="t('players.notCounted', { count: formatNumber(account.not_counted_games) }, account.not_counted_games)"
                ></i>
                <span :title="formatDateTime(account.last_fetched_at)">{{ formatRelative(account.last_fetched_at) }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="rows.length === 0" class="text-body-secondary">{{ t('players.noMatch') }}</p>
      <p class="small text-body-secondary">{{ t('players.hint') }}</p>
    </template>
  </template>
</template>

<style scoped>
.player-row {
  cursor: pointer;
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

.num {
  font-variant-numeric: tabular-nums;
}

.completion-column {
  min-width: 11rem;
}

.completion-value {
  min-width: 3.5rem;
}

.progress {
  height: 6px;
}

.progress-bar {
  background-color: var(--app-progress-color);
}
</style>
