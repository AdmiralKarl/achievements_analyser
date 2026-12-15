<script setup lang="ts">
/**
 * "Recently unlocked" (T10, PLAN_frontend/prototyp_T10.html): what all our public players unlocked, latest first
 * (UnlockFeed), or only those of a chosen group (useChosenGroup). ?player= shows only one of them. The line above the
 * list says how old the data is: a player's latest unlocks are only here after the next sync.
 */
import { BAlert } from 'bootstrap-vue-next'
import { max } from 'd3'
import { computed } from 'vue'

import { showsAchievements } from '@/accountVisibility'
import type { AccountInfo, GameNames } from '@/api/types'
import PlayerFilter from '@/components/PlayerFilter.vue'
import UnlockFeed from '@/components/UnlockFeed.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useChosenGroup } from '@/composables/useChosenGroup'
import { useDateFormat } from '@/composables/useDateFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import { languageOf, useI18n } from '@/i18n'

const { t, locale } = useI18n()
const { formatRelative } = useDateFormat()
const params = useQueryParams()
const { choice, includes } = useChosenGroup()

const player = computed<number | null>({
  get: () => params.getPositive('player') ?? null,
  set: (id) => params.set({ player: id === null ? undefined : String(id), page: undefined }),
})
const scope = computed((): Record<string, string> => ({ ...(player.value === null ? {} : { player: String(player.value) }), ...choice.value }))

const { data: accounts, error: accountsError } = useAnswer<AccountInfo[]>('/api/accounts')
const { data: games, error: gamesError } = useAnswer<GameNames[]>(() => `/api/games?lang=${encodeURIComponent(languageOf(locale.value))}`)
const shownError = computed(() => accountsError.value ?? gamesError.value)

const shownAccounts = computed(() => (accounts.value ?? []).filter((account) => showsAchievements(account) && includes(account.account_id)))
const lastFetched = computed(() => {
  const counted = shownAccounts.value.filter((account) => player.value === null || account.account_id === player.value)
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
