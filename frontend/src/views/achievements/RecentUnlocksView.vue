<script setup lang="ts">
/**
 * "Recently unlocked" (T10, PLAN_frontend/prototyp_T10.html): what all our public players unlocked, latest first
 * (UnlockFeed). ?player= shows only one of them. The line above the list says how old the data is: a player's latest
 * unlocks are only here after the next sync.
 */
import { BAlert } from 'bootstrap-vue-next'
import { max } from 'd3'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { AccountListEntry, GamePercentageSummary } from '@/api/types'
import PlayerFilter from '@/components/PlayerFilter.vue'
import UnlockFeed from '@/components/UnlockFeed.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import { languageOf } from '@/i18n'

const { t, locale } = useI18n()
const { formatRelative } = useDateFormat()
const params = useQueryParams()

const player = computed<number | null>({
  get: () => params.getPositive('player') ?? null,
  set: (id) => params.set({ player: id === null ? undefined : String(id), page: undefined }),
})
const scope = computed((): Record<string, string> => (player.value === null ? {} : { player: String(player.value) }))

const { data: accounts, error: accountsError } = useAnswer<AccountListEntry[]>('/api/accounts')
const { data: games, error: gamesError } = useAnswer<GamePercentageSummary[]>(
  () => `/api/stats/games/global-percentage-summary?lang=${encodeURIComponent(languageOf(locale.value))}`,
)
const shownError = computed(() => accountsError.value ?? gamesError.value)

/** Private profiles and those hiding every achievement are never in here (server side, CONVENTIONS.md §12) */
const shownAccounts = computed(() =>
  (accounts.value ?? []).filter((account) => account.is_public && account.games_with_achievements !== account.hidden_games),
)
const lastFetched = computed(() => {
  const counted = shownAccounts.value.filter((account) => player.value === null || account.id === player.value)
  const latest = max(counted, (account) => account.last_fetched_at)
  return latest === undefined ? null : t('player.lastFetched', { when: formatRelative(latest) })
})
</script>

<template>
  <BAlert :model-value="shownError !== null" variant="danger">{{ shownError }}</BAlert>
  <UnlockFeed endpoint="/api/stats/unlocks/recent" :scope="scope" :games="games ?? []" :info="lastFetched">
    <template #filters>
      <PlayerFilter v-model="player" :accounts="shownAccounts" :label="t('feed.onlyOf')" class="mb-2" />
    </template>
  </UnlockFeed>
</template>
