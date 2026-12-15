<script setup lang="ts">
/**
 * The open achievements of one account as a flat list, most common (by Steam's percentage) first (T6,
 * PLAN_frontend/prototyp_T6_V2.html). Used by the profile's sub-page and by "What am I missing?".
 *
 * - An account can have over 10,000 open achievements, so the server pages (50 per page, PaginationBar).
 * - Settings live in the URL: games=all (default: started games only), per_game=1|3|5 (default: all), app_id, page.
 * - The limit per game simply leaves rows out; the line above the list says how many are shown. While a game is
 *   filtered, the limit does not apply: the user asked for that game. (A "+N more from X" row below a game's last
 *   row was tried and dropped on 2026-11-30: it cluttered the list, and whoever sets a limit expects rows to go.)
 * - The game filter searches the account's games (GET /api/accounts/<id>/games, which also gives the counts of the
 *   switch and of all open achievements) and sends the picked app id to the server.
 * - Only games with fetched unlocks count (CONVENTIONS.md §12); a hint names the games left out.
 * - Each row has the counter "k of n" and opens the panel "who of us has it" (ListedAchievementItem); only one at a time.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, watch } from 'vue'

import type { AccountGame, OpenAchievementPage } from '@/api/types'
import GamePicker from '@/components/GamePicker.vue'
import ListedAchievementItem from '@/components/ListedAchievementItem.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { achievementKey, useOpenRow } from '@/composables/useOpenRow'
import { usePagedList } from '@/composables/usePagedList'
import type { ProfileGames } from '@/composables/usePlayerProfile'
import { useQueryParams } from '@/composables/useQueryParams'
import { languageOf, useI18n } from '@/i18n'

const { accountId, profileGames = null } = defineProps<{
  accountId: number
  /** In a profile its games, loaded once there; elsewhere ("What am I missing?") the list loads them itself */
  profileGames?: ProfileGames | null
}>()

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const params = useQueryParams()

const PER_GAME_CHOICES = ['1', '3', '5', 'all'] as const

// --- Settings from the URL ---

const allGames = computed(() => params.get('games') === 'all')
const appId = computed(() => params.getPositive('app_id') ?? null)
const perGame = computed(() => {
  const value = params.get('per_game')
  return value === '1' || value === '3' || value === '5' ? Number(value) : null
})
/** The limit the server applies: none while a game is filtered */
const activePerGame = computed(() => (appId.value === null ? perGame.value : null))

function setGames(all: boolean): void {
  setFilters({ games: all ? 'all' : undefined })
}

function setPerGame(value: string): void {
  setFilters({ per_game: value === 'all' ? undefined : value })
}

function setAppId(value: number | null): void {
  setFilters({ app_id: value === null ? undefined : String(value) })
}

// --- The account's games: game filter and counts ---

const ownGames = useAnswer<AccountGame[]>(() =>
  profileGames === null ? `/api/accounts/${accountId}/games?lang=${encodeURIComponent(languageOf(locale.value))}` : null,
)
const games = computed(() => (profileGames ?? ownGames).data.value)
const gamesError = computed(() => (profileGames ?? ownGames).error.value)
const known = (game: AccountGame) => game.achievements > 0 && game.unlocked !== null
const openIn = (game: AccountGame) => game.achievements - (game.unlocked ?? 0)
const isStarted = (game: AccountGame) => (game.unlocked ?? 0) > 0
/** Games with fetched unlocks and something open; the started ones are what the switch counts by default */
const openGames = computed(() => (games.value ?? []).filter((game) => known(game) && openIn(game) > 0))
const scopeGames = computed(() => openGames.value.filter((game) => allGames.value || isStarted(game)))
const startedCount = computed(() => openGames.value.filter(isStarted).length)
/** All open achievements in the shown games, without the limit per game */
const openCount = computed(() =>
  scopeGames.value.filter((game) => appId.value === null || game.app_id === appId.value).reduce((sum, game) => sum + openIn(game), 0),
)

// --- The page from the server ---

const { result, loading, error, url, page, pageCount, pageText, setFilters } = usePagedList<OpenAchievementPage>(() => {
  const query: Record<string, string> = {}
  if (allGames.value) query.games = 'all'
  if (perGame.value !== null) query.per_game = String(perGame.value)
  if (appId.value !== null) query.app_id = String(appId.value)
  return { path: `/api/accounts/${accountId}/stats/achievements/open`, query }
})

const { isOpen, toggleRow } = useOpenRow(url)
// Another account: nothing of the last one stays
watch(
  () => accountId,
  () => {
    ownGames.data.value = null
    result.value = null
  },
)

const summary = computed(() => {
  if (!result.value || games.value === null) return null
  const count = t('openList.count', { count: formatNumber(openCount.value) }, openCount.value)
  const limited = activePerGame.value !== null && result.value.total < openCount.value
  const shown = limited ? t('openList.shown', { count: formatNumber(result.value.total), perGame: activePerGame.value }) : ''
  const parts = [count + shown, t('openList.order')]
  if (pageText.value !== null) parts.push(pageText.value)
  return parts.join(' · ')
})

const pickerGames = computed(() => scopeGames.value.map((game) => ({ app_id: game.app_id, name: game.name, name_english: game.name_english })))
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-3 mb-2">
    <div class="btn-group btn-group-sm" role="group" :aria-label="t('openList.scope.label')">
      <button type="button" class="btn" :class="allGames ? 'btn-outline-secondary' : 'btn-primary'" :aria-pressed="!allGames" @click="setGames(false)">
        {{ t('openList.scope.started') }}
        <span v-if="games" class="badge text-bg-secondary ms-1">{{ formatNumber(startedCount) }}</span>
      </button>
      <button type="button" class="btn" :class="allGames ? 'btn-primary' : 'btn-outline-secondary'" :aria-pressed="allGames" @click="setGames(true)">
        {{ t('openList.scope.all') }}
        <span v-if="games" class="badge text-bg-secondary ms-1">{{ formatNumber(openGames.length) }}</span>
      </button>
    </div>
    <GamePicker :model-value="appId" :games="pickerGames" :placeholder="t('openList.gameFilter')" @update:model-value="setAppId" />
    <label class="small d-flex align-items-center gap-1 mb-0" :class="{ 'text-body-secondary': appId !== null }">
      {{ t('openList.perGame') }}
      <select
        class="form-select form-select-sm w-auto"
        :value="perGame === null ? 'all' : String(perGame)"
        :disabled="appId !== null"
        :title="appId !== null ? t('openList.perGameOff') : undefined"
        @change="setPerGame(($event.target as HTMLSelectElement).value)"
      >
        <option v-for="choice in PER_GAME_CHOICES" :key="choice" :value="choice">{{ choice === 'all' ? t('openList.all') : choice }}</option>
      </select>
    </label>
  </div>

  <p v-if="summary" class="small text-body-secondary mb-2" aria-live="polite">{{ summary }}</p>

  <BAlert v-if="result?.not_counted_games" :model-value="true" variant="secondary" class="py-2 small">
    <i class="bi bi-info-circle me-1" aria-hidden="true"></i>
    {{ t('openList.notCounted', { count: formatNumber(result.not_counted_games) }, result.not_counted_games) }}
  </BAlert>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <BAlert :model-value="gamesError !== null" variant="danger">{{ gamesError }}</BAlert>

  <div v-if="result === null && error === null" class="text-center py-4">
    <BSpinner :label="t('common.loading')" />
  </div>
  <template v-else-if="result">
    <div v-if="result.items.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-4">
        <i class="bi bi-check2-circle fs-3" aria-hidden="true"></i>
        <div>{{ t('openList.empty') }}</div>
      </div>
    </div>
    <div v-else class="d-flex flex-column gap-1" :class="{ 'opacity-50': loading }">
      <ListedAchievementItem
        v-for="item in result.items"
        :key="achievementKey(item)"
        :achievement="item"
        :have="item.have"
        :owners="item.owners"
        :for-account="accountId"
        :expanded="isOpen(achievementKey(item))"
        @toggle="toggleRow(achievementKey(item))"
      />
    </div>
    <div class="mt-3">
      <PaginationBar v-model="page" :page-count="pageCount" />
    </div>
  </template>
</template>
