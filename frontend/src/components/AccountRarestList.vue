<script setup lang="ts">
/**
 * The unlocked achievements of one account, the rarest (by Steam's percentage) first (T9,
 * PLAN_frontend/prototyp_T9_V2.html). The counterpart of OpenAchievementList, with the same rules:
 * - The server pages (50 per page, PaginationBar). Settings live in the URL: per_game=1|3|5 (default: all), app_id,
 *   hide_dlc=1, page.
 * - While a game is filtered, the limit per game does not apply.
 * - Only games with fetched unlocks count (CONVENTIONS.md §12); a hint names the games left out.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, ref } from 'vue'

import type { AccountRarestPage } from '@/api/types'
import GamePicker from '@/components/GamePicker.vue'
import ListedAchievementItem from '@/components/ListedAchievementItem.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import type { ProfileGames } from '@/composables/usePlayerProfile'
import { achievementKey, useOpenRow } from '@/composables/useOpenRow'
import { usePagedList } from '@/composables/usePagedList'
import { useQueryParams } from '@/composables/useQueryParams'
import { useI18n } from '@/i18n'

const { accountId, profileGames } = defineProps<{
  accountId: number
  /** The account's games, loaded once by the profile page */
  profileGames: ProfileGames
}>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatDate } = useDateFormat()
const params = useQueryParams()

const PER_GAME = { choices: ['1', '3', '5', 'all'], fallback: 'all' } as const

/** For another page: not to the top of the window, the histogram is above the list */
const top = ref<HTMLElement | null>(null)

// --- Settings from the URL ---

const perGame = computed(() => params.getChoice('per_game', PER_GAME))
const hideDlc = computed(() => params.get('hide_dlc') === '1')
const appId = computed<number | null>({
  get: () => params.getPositive('app_id') ?? null,
  set: (id) => setFilters({ app_id: id === null ? undefined : String(id) }),
})
/** The limit the server applies: none while a game is filtered */
const activePerGame = computed(() => (appId.value === null ? perGame.value : 'all'))

function setPerGame(value: string): void {
  setFilters({ per_game: value === PER_GAME.fallback ? undefined : value })
}
function setHideDlc(on: boolean): void {
  setFilters({ hide_dlc: on ? '1' : undefined })
}

// --- Answers of the server ---

const { result, loading, error, url, page, pageCount, pageText, setFilters } = usePagedList<AccountRarestPage>(() => {
  const query: Record<string, string> = { per_game: perGame.value }
  if (appId.value !== null) query.app_id = String(appId.value)
  if (hideDlc.value) query.hide_dlc = '1'
  return { path: `/api/accounts/${accountId}/stats/achievements/rarest`, query }
}, top)

const games = computed(() => profileGames.data.value)
const gamesError = computed(() => profileGames.error.value)
const pickerGames = computed(() => (games.value ?? []).filter((game) => (game.unlocked ?? 0) > 0))
const shownError = computed(() => error.value ?? gamesError.value)

// --- Rows ---

const { isOpen, toggleRow } = useOpenRow(url)

const summary = computed(() => {
  if (!result.value) return null
  const count = t('rarest.count', { count: formatNumber(result.value.total) }, result.value.total)
  const limited = activePerGame.value === 'all' ? '' : t('rarest.perGame', { perGame: activePerGame.value })
  const parts = [count + limited, t('rarest.order')]
  if (pageText.value !== null) parts.push(pageText.value)
  return parts.join(' · ')
})
</script>

<template>
  <div ref="top" class="list">
    <div class="d-flex flex-wrap align-items-center gap-3 mb-2">
      <GamePicker v-model="appId" :games="pickerGames" :placeholder="t('openList.gameFilter')" />
      <label class="small d-flex align-items-center gap-1 mb-0" :class="{ 'text-body-secondary': appId !== null }">
        {{ t('openList.perGame') }}
        <select
          class="form-select form-select-sm w-auto"
          :value="perGame"
          :disabled="appId !== null"
          :title="appId !== null ? t('openList.perGameOff') : undefined"
          @change="setPerGame(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="value in PER_GAME.choices" :key="value" :value="value">{{ value === 'all' ? t('openList.all') : value }}</option>
        </select>
      </label>
      <div class="form-check form-switch mb-0">
        <input id="rarest-dlc" class="form-check-input" type="checkbox" :checked="hideDlc" @change="setHideDlc(($event.target as HTMLInputElement).checked)" />
        <label class="form-check-label small" for="rarest-dlc">{{ t('missed.hideDlc') }}</label>
      </div>
    </div>

    <p v-if="summary" class="small text-body-secondary mb-2" aria-live="polite">{{ summary }}</p>

    <BAlert v-if="result?.not_counted_games" :model-value="true" variant="secondary" class="py-2 small">
      <i class="bi bi-info-circle me-1" aria-hidden="true"></i>
      {{ t('openList.notCounted', { count: formatNumber(result.not_counted_games) }, result.not_counted_games) }}
    </BAlert>
    <BAlert :model-value="shownError !== null" variant="danger">{{ shownError }}</BAlert>

    <div v-if="result === null && error === null" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>
    <template v-else-if="result">
      <div v-if="result.items.length === 0" class="card">
        <div class="card-body text-center text-body-secondary py-4">{{ t('missed.empty') }}</div>
      </div>
      <div v-else class="d-flex flex-column gap-1" :class="{ 'opacity-50': loading }">
        <ListedAchievementItem
          v-for="item in result.items"
          :key="achievementKey(item)"
          :achievement="item"
          :have="item.have"
          :owners="item.owners"
          :for-account="accountId"
          :unlocked="null"
          :show-bar="false"
          :expanded="isOpen(achievementKey(item))"
          @toggle="toggleRow(achievementKey(item))"
        >
          <template #sub>
            <div class="small mt-1">
              <i class="bi bi-unlock text-success me-1" aria-hidden="true"></i>
              {{ item.unlocked_at === null ? t('whoHasIt.unknownDate') : formatDate(item.unlocked_at) }}
            </div>
          </template>
        </ListedAchievementItem>
      </div>
      <div class="mt-3">
        <PaginationBar v-model="page" :page-count="pageCount" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.list {
  scroll-margin-top: 5rem;
}
</style>
