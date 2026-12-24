<script setup lang="ts">
/**
 * Every game in the database with its last import, oldest first. The server pages and searches; search, filter
 * and page live in the URL. A game can be fetched again; that runs before every account sync. All of them together
 * take their turn among the account syncs.
 */
import { BAlert, BButton } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import { importGame } from '@/api/queue'
import type { ActiveSyncs, QueueGame, QueueGamePage, QueueSync } from '@/api/types'
import AllGamesImportDialog from '@/components/AllGamesImportDialog.vue'
import AutoRefreshBar from '@/components/AutoRefreshBar.vue'
import ErrorAlert from '@/components/ErrorAlert.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useAutoRefresh } from '@/composables/useAutoRefresh'
import { useDateFormat } from '@/composables/useDateFormat'
import { useDebounced } from '@/composables/useDebounced'
import { usePagedList } from '@/composables/usePagedList'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { isMessageKey, useI18n } from '@/i18n'
import { GAME_SEARCH_MIN, gameSearchText } from '@/queueGames'
import { syncProgress } from '@/queueSync'

/** Milliseconds */
const TYPING_PAUSE = 300

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatRelative, formatDateTime } = useDateFormat()
const params = useQueryParams()

const typed = useUrlSearch()
const wanted = computed(() => gameSearchText(typed.value))
const searched = useDebounced(() => wanted.value, TYPING_PAUSE)
const FILTERS = ['all', 'achievements', 'missing_dates', 'doubtful_dates', 'problems'] as const
const filter = computed({
  get: () => FILTERS.find((name) => params.get(name) === '1') ?? 'all',
  set: (name) => setFilters(Object.fromEntries(FILTERS.map((other) => [other, other === name && name !== 'all' ? '1' : undefined]))),
})

const { result, loading, error, page, pageCount, pageText, setFilters } = usePagedList<QueueGamePage>(() => {
  const query: Record<string, string> = {}
  if (searched.value !== null) query.q = searched.value
  if (filter.value !== 'all') query[filter.value] = '1'
  return { path: '/api/admin/queue/games', query }
})
const filterCounts = computed(() =>
  result.value === null
    ? null
    : {
        all: result.value.all_games,
        achievements: result.value.with_achievements,
        missing_dates: result.value.with_missing_dates,
        doubtful_dates: result.value.with_doubtful_dates,
        problems: result.value.with_problems,
      },
)
const outdated = computed(() => loading.value || searched.value !== wanted.value)

// Only the state of the game syncs refreshes itself: the list would jump under the pointer
const active = useAnswer<ActiveSyncs>('/api/admin/queue/syncs/active')
const auto = useAutoRefresh(active.reload)
const loadedAt = ref<string | null>(null)
watch(active.data, () => (loadedAt.value = new Date().toISOString()))
const syncs = computed(() => (active.data.value ? [...active.data.value.running, ...active.data.value.waiting] : []))
const syncOf = computed(() => new Map<number, QueueSync>(syncs.value.flatMap((sync) => (sync.app_id === null ? [] : [[sync.app_id, sync]]))))
const allGamesSync = computed(() => syncs.value.find((sync) => sync.kind === 'all_games'))

const DATES_LOOK = {
  open: { button: 'btn-outline-secondary', icon: 'bi-calendar-event' },
  complete: { button: 'btn-outline-success', icon: 'bi-check-circle-fill' },
  doubtful: { button: 'btn-warning', icon: 'bi-exclamation-triangle-fill' },
}
function datesLook(game: QueueGame) {
  if (game.doubtful_dates) return DATES_LOOK.doubtful
  return game.entered_dates === game.achievements ? DATES_LOOK.complete : DATES_LOOK.open
}
function datesText(game: QueueGame): string {
  const entered = t('queue.games.enteredDates', { count: formatNumber(game.entered_dates ?? 0), total: formatNumber(game.achievements ?? 0) })
  const doubtful = game.doubtful_dates ?? 0
  return doubtful === 0 ? entered : `${entered}. ${t('availableSince.unlockedEarlier', { count: formatNumber(doubtful) }, doubtful)}`
}

const doneMessage = ref<string | null>(null)
const actionError = ref<string | null>(null)
const busy = ref(false)
const nameOf = (game: QueueGame) => game.name ?? t('queue.app', { appId: game.app_id })
async function refetch(game: QueueGame): Promise<void> {
  if (busy.value) return
  busy.value = true
  doneMessage.value = actionError.value = null
  try {
    const queued = await importGame(game.app_id)
    doneMessage.value = t(queued.sent ? 'queue.syncs.queued' : 'queue.syncs.queuedLater', { name: nameOf(game) })
    active.reload()
  } catch (caught) {
    actionError.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}

const allGamesOpen = ref(false)
function allGamesQueued(message: string): void {
  actionError.value = null
  doneMessage.value = message
  active.reload()
}

function problemText(problem: NonNullable<QueueGame['problem']>): string {
  // A reason the frontend does not know yet (newer backend) stays as it is
  const key = `queue.games.skip.${problem.reason}`
  const reason = problem.kind === 'skipped' && isMessageKey(key) ? t(key) : problem.reason
  return problem.detail ? `${reason} (${problem.detail})` : reason
}

const summary = computed(() => {
  if (!result.value) return null
  const parts = [t('queue.games.hits', { count: formatNumber(result.value.total) }, result.value.total)]
  if (pageText.value !== null) parts.push(pageText.value)
  return parts.join(' · ')
})
</script>

<template>
  <BAlert :model-value="doneMessage !== null" variant="success" dismissible class="py-2" role="status" @update:model-value="doneMessage = null">
    <i class="bi bi-check-circle me-1" aria-hidden="true"></i>{{ doneMessage }}
  </BAlert>
  <BAlert :model-value="actionError !== null" variant="danger" dismissible class="py-2" @update:model-value="actionError = null">
    {{ actionError }}
  </BAlert>
  <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
    <div class="search"><FuzzySearchInput v-model="typed" :placeholder="t('queue.games.search', { min: GAME_SEARCH_MIN })" /></div>
    <div class="btn-group btn-group-sm flex-wrap" role="group" :aria-label="t('queue.games.filter')">
      <BButton v-for="name in FILTERS" :key="name" :variant="filter === name ? 'primary' : 'outline-secondary'" :aria-pressed="filter === name" @click="filter = name">
        {{ t(`queue.games.filters.${name}`) }} <span v-if="filterCounts" class="num opacity-75">{{ formatNumber(filterCounts[name]) }}</span>
      </BButton>
    </div>
    <span v-if="summary" class="ms-auto small text-body-secondary" aria-live="polite">{{ summary }}</span>
  </div>
  <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
    <span v-if="allGamesSync" class="small text-body-secondary">
      <i :class="['bi me-1', allGamesSync.status === 'running' ? 'bi-arrow-repeat' : 'bi-hourglass']" aria-hidden="true"></i>
      {{ allGamesSync.status === 'running' ? t('queue.allGames.running', { percent: formatNumber(syncProgress(allGamesSync)) }) : t('queue.allGames.waiting') }}
    </span>
    <BButton v-else size="sm" variant="outline-primary" :disabled="active.data.value === null" @click="allGamesOpen = true">
      <i class="bi bi-cloud-download me-1" aria-hidden="true"></i>{{ t('queue.allGames.button') }}
    </BButton>
  </div>
  <AutoRefreshBar :on="auto.on.value" :loaded-at="loadedAt" @toggle="auto.toggle" />
  <ErrorAlert :message="error" />
  <ErrorAlert :message="active.error.value" :retry="active.reload" :busy="active.loading.value" />

  <template v-if="result">
    <div v-if="result.items.length === 0" class="card" :class="{ 'opacity-50': outdated }">
      <div class="card-body text-center text-body-secondary py-3">{{ t('queue.games.none') }}</div>
    </div>
    <div v-else class="table-responsive" :class="{ 'opacity-50': outdated }">
      <table class="table table-sm align-middle">
        <thead>
          <tr>
            <th scope="col">{{ t('queue.games.columns.game') }}</th>
            <th scope="col" class="d-none d-sm-table-cell text-end">{{ t('queue.games.columns.achievements') }}</th>
            <th scope="col">{{ t('queue.games.columns.fetched') }}</th>
            <th scope="col" class="d-none d-md-table-cell">{{ t('queue.games.columns.problem') }}</th>
            <th scope="col"><span class="visually-hidden">{{ t('queue.syncs.columns.actions') }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="game in result.items" :key="game.app_id" :class="{ 'table-warning': game.problem?.kind === 'failed' }">
            <td>
              <div class="fw-semibold">{{ nameOf(game) }}</div>
              <div class="small text-body-secondary num">{{ game.app_id }}</div>
              <div v-if="game.problem" :class="['d-md-none small', game.problem.kind === 'failed' ? 'text-warning-emphasis' : 'text-body-secondary']">
                {{ problemText(game.problem) }}
              </div>
            </td>
            <td class="small num text-end d-none d-sm-table-cell">{{ game.achievements === null ? '–' : formatNumber(game.achievements) }}</td>
            <td class="small" :title="game.fetched_at ? formatDateTime(game.fetched_at) : undefined">
              {{ game.fetched_at ? formatRelative(game.fetched_at) : t('queue.games.never') }}
            </td>
            <td class="small d-none d-md-table-cell">
              <span v-if="game.problem?.kind === 'failed'" class="text-warning-emphasis">
                <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ problemText(game.problem) }}
              </span>
              <span v-else-if="game.problem" class="text-body-secondary">
                <i class="bi bi-slash-circle me-1" aria-hidden="true"></i>{{ problemText(game.problem) }}
              </span>
            </td>
            <td class="text-end text-nowrap">
              <div class="d-inline-flex flex-column flex-md-row align-items-end align-items-md-center gap-1">
                <!-- An app without a name was never stored, although its achievements are counted -->
                <RouterLink
                  v-if="game.name !== null && game.achievements"
                  :to="{ name: 'queue-available-since', params: { appId: game.app_id } }"
                  :class="['btn btn-sm', datesLook(game).button]"
                  :aria-label="`${t('availableSince.title')}: ${datesText(game)}`"
                  :title="datesText(game)"
                >
                  <i :class="['bi me-1', datesLook(game).icon]" aria-hidden="true"></i>
                  <!-- Too long for a phone -->
                  <span class="d-none d-sm-inline">{{ t('availableSince.title') }}{{ ' ' }}</span>
                  <span class="num">{{ formatNumber(game.entered_dates ?? 0) }}/{{ formatNumber(game.achievements) }}</span>
                </RouterLink>
                <span v-if="syncOf.get(game.app_id)?.status === 'running'" class="small text-info-emphasis">
                  <i class="bi bi-arrow-repeat me-1" aria-hidden="true"></i>{{ t('queue.games.running') }}
                </span>
                <span v-else-if="syncOf.get(game.app_id)" class="small text-body-secondary">
                  <i class="bi bi-hourglass me-1" aria-hidden="true"></i>{{ t('queue.players.waiting') }}
                </span>
                <BButton v-else size="sm" variant="outline-primary" :disabled="busy" @click="refetch(game)">
                  <i class="bi bi-cloud-download me-1" aria-hidden="true"></i>{{ t('queue.syncs.importGameAgain') }}
                </BButton>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <PaginationBar v-model="page" :page-count="pageCount" class="mt-3" />
    <p class="small text-body-secondary mt-2">{{ t('queue.games.hint') }}</p>
  </template>
  <p v-else-if="loading" class="text-body-secondary">{{ t('common.loading') }}</p>

  <AllGamesImportDialog v-model="allGamesOpen" @done="allGamesQueued" />
</template>

<style scoped>
.search {
  flex: 1 1 14rem;
  max-width: 22rem;
}
</style>
