<script setup lang="ts">
/**
 * Player accounts with their key figures, one row each. A click on a column head sorts, on a row opens the profile.
 * Private profiles have no figures and stay at the bottom whatever the sorting. With a `query` (typos allowed) only
 * the hits in both names show, the best first.
 */
import { vBTooltip } from 'bootstrap-vue-next'
import { computed } from 'vue'
import { useRouter } from 'vue-router'

import { showsAchievements } from '@/accountVisibility'
import type { AccountInfo, AccountFigures } from '@/api/types'
import AccountVisibilityBadge from '@/components/AccountVisibilityBadge.vue'
import HighlightedText from '@/components/HighlightedText.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import SortableHeader from '@/components/SortableHeader.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useSorting, type SortValue } from '@/composables/useSorting'
import { useI18n } from '@/i18n'

const { accounts, progress, query = '' } = defineProps<{
  accounts: readonly AccountInfo[]
  /** The figures of the public accounts, in any order */
  progress: readonly AccountFigures[]
  query?: string
}>()

const { t } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()
const { formatRelative, formatDateTime } = useDateFormat()
const router = useRouter()
const { hits, hitOf } = useFuzzySearch(() => accounts, ['name', 'display_name'], () => query)

const SORT_KEYS = ['name', 'games_with_achievements', 'unlocked_achievements', 'average_completion', 'perfect_games', 'last_fetched_at'] as const
type SortKey = (typeof SORT_KEYS)[number]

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

const sorting = useSorting<SortKey>({
  keys: SORT_KEYS,
  initialKey: 'average_completion',
  initialDirection: -1,
  // Names A–Z; figures largest first; "last fetched" most recent first
  firstDirection: (key) => (key === 'name' ? 1 : -1),
})

const progressOf = computed(() => new Map(progress.map((figures) => [figures.account_id, figures])))

/**
 * null: unknown. Figures over the unlocks are also unknown when no game with achievements counts yet (none fetched,
 * e.g. all hidden): "0 achievements" would claim more than we know (docs/conventions.md §12)
 */
function figureOf(account: AccountInfo, key: Exclude<keyof AccountFigures, 'account_id'>): number | null {
  const figures = progressOf.value.get(account.account_id)
  if (!figures) return null
  const { games_with_achievements: games, not_counted_games: notCounted } = figures
  const overUnlocks = key !== 'games_with_achievements' && key !== 'not_counted_games'
  return overUnlocks && games > 0 && notCounted === games ? null : figures[key]
}

/** null (unknown, or no unlock yet) is always sorted to the end */
function sortValue(account: AccountInfo, key: SortKey): SortValue {
  if (key === 'name') return account.name
  if (key === 'last_fetched_at') return Date.parse(account.last_fetched_at)
  return figureOf(account, key)
}

const compareSorted = sorting.comparator<AccountInfo>(sortValue, (a, b) => sorting.collator.value.compare(a.name, b.name))

/** Accounts that are not public stay at the bottom whatever the sorting */
function compare(a: AccountInfo, b: AccountInfo): number {
  if (showsAchievements(a) !== showsAchievements(b)) return showsAchievements(a) ? -1 : 1
  return compareSorted(a, b)
}

const rows = computed(() => {
  // Searching: best hits first (Fuse.js keeps the order of the list for equal scores)
  const shown = hits.value?.map((hit) => hit.item) ?? [...accounts].sort(compare)
  return shown.map((account) => ({
    account,
    games: figureOf(account, 'games_with_achievements'),
    unlocked: figureOf(account, 'unlocked_achievements'),
    completion: figureOf(account, 'average_completion'),
    perfect: figureOf(account, 'perfect_games'),
    notCounted: figureOf(account, 'not_counted_games') ?? 0,
  }))
})

function openProfile(account: AccountInfo, event: MouseEvent): void {
  // The name is a link itself; a click on it must not navigate twice
  if ((event.target as HTMLElement).closest('a')) return
  void router.push({ name: 'player-overview', params: { id: account.account_id } })
}

const percent = (value: number) => formatShare(value / 100)
const figure = (value: number | null) => (value === null ? '–' : formatNumber(value))
const notCountedText = (count: number) => t('players.notCounted', { count: formatNumber(count) }, count)
</script>

<template>
  <div class="table-responsive">
    <table class="table table-hover align-middle players mb-1">
      <thead>
        <tr>
          <SortableHeader
            v-for="column in columns"
            :key="column.key"
            :sorting="sorting"
            :column="column.key"
            :label="column.label"
            :class="{ 'text-end': column.numeric, 'completion-column': column.key === 'average_completion' }"
          />
        </tr>
      </thead>
      <tbody>
        <tr v-for="{ account, ...row } in rows" :key="account.account_id" class="player-row" @click="openProfile(account, $event)">
          <td>
            <div class="d-flex align-items-center gap-2">
              <PlayerAvatar :name="account.name" :url="account.avatar_url" />
              <div>
                <RouterLink :to="{ name: 'player-overview', params: { id: account.account_id } }" class="fw-semibold text-decoration-none">
                  <HighlightedText :text="account.name" :ranges="hitOf.get(account)?.matches.name" />
                </RouterLink>
                <AccountVisibilityBadge :account="account" class="ms-1" />
                <div class="small text-body-secondary">
                  <HighlightedText :text="account.display_name" :ranges="hitOf.get(account)?.matches.display_name" />
                </div>
              </div>
            </div>
          </td>
          <td class="text-end num">{{ figure(row.games) }}</td>
          <td class="text-end num">{{ figure(row.unlocked) }}</td>
          <td>
            <div v-if="row.completion !== null" class="d-flex align-items-center gap-2">
              <span class="num completion-value">{{ percent(row.completion) }}</span>
              <div class="progress flex-grow-1" role="presentation">
                <div class="progress-bar" :style="{ width: `${row.completion}%` }"></div>
              </div>
            </div>
            <span v-else class="text-body-secondary">–</span>
          </td>
          <td class="text-end num">{{ figure(row.perfect) }}</td>
          <td class="text-end small text-body-secondary text-nowrap">
            <i
              v-if="row.notCounted > 0"
              v-b-tooltip="notCountedText(row.notCounted)"
              class="bi bi-exclamation-triangle text-warning me-1"
              role="img"
              tabindex="0"
              :aria-label="notCountedText(row.notCounted)"
            ></i>
            <span :title="formatDateTime(account.last_fetched_at)">{{ formatRelative(account.last_fetched_at) }}</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <p v-if="rows.length === 0" class="text-body-secondary">{{ t('players.noMatch') }}</p>
</template>

<style scoped>
.player-row {
  cursor: pointer;
}

.num {
  font-variant-numeric: tabular-nums;
}

.completion-column {
  min-width: 11rem;
}

.completion-value {
  min-width: 4.5rem;
}

.progress {
  height: 6px;
}

.progress-bar {
  background-color: var(--app-progress-color);
}
</style>
