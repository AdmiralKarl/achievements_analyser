<script setup lang="ts">
/**
 * Profile of a player account in the style of SteamDB: head with picture, names and links,
 * the four most important key figures (useProfileTiles; the others are on the sub-page "Overview"), and a sidebar
 * with the sub-pages (nested routes below /players/:id).
 * Only games with fetched unlocks count (docs/conventions.md §12); a hint names the games left out or possibly outdated.
 * A private profile shows its head, but no figures.
 * "Compare with …" asks for the other players and opens the comparison, the page of a group that is not stored.
 */
import { BAlert, BButton, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { showsAchievements, shownToAdminOnly } from '@/accountVisibility'
import type { AccountInfo, AccountOverview } from '@/api/types'
import AccountVisibilityBadge from '@/components/AccountVisibilityBadge.vue'
import GroupDialog from '@/components/GroupDialog.vue'
import PageHeader from '@/components/PageHeader.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'
import StatCard from '@/components/StatCard.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { providePlayerProfile, useProfileGames } from '@/composables/usePlayerProfile'
import { useProfileTiles } from '@/composables/useProfileTiles'
import { choiceOfMembers, groupRoute } from '@/groupChoice'
import { languageOf, useI18n } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatRelative } = useDateFormat()
const route = useRoute()
const router = useRouter()

const STEAM_PROFILE_URL = 'https://steamcommunity.com/profiles/'

const accountId = computed(() => String(route.params.id))
const path = computed(() => `/api/accounts/${encodeURIComponent(accountId.value)}`)
const { data: account, error: accountError, notFound } = useAnswer<AccountInfo>(path)
// The achievements it names come in the chosen language
const {
  data: overview,
  error: overviewError,
  notFound: overviewNotFound,
} = useAnswer<AccountOverview>(() => `${path.value}/stats/overview?lang=${encodeURIComponent(languageOf(locale.value))}`)

// For the sub-pages "Games", "Open achievements", "Rarity" and "Activity"; none of them loads it again
const games = useProfileGames(() => path.value)

// The same view is reused when going from one profile to another
watch(accountId, () => {
  account.value = null
  overview.value = null
})

// An unknown account makes both fail, but one message is enough
const error = computed(() => accountError.value ?? (overviewNotFound.value ? null : overviewError.value))
const failed = computed(() => error.value !== null)
providePlayerProfile({ account, overview, failed, games })

const meta = computed(() => {
  const data = account.value
  if (!data) return null
  const fetched = t('player.lastFetched', { when: formatRelative(data.last_fetched_at) })
  if (!data.data_shown) return `${t('player.notShown')} · ${fetched}`
  const games = overview.value?.games
  // Still loading
  if (!games) return fetched
  const { total, with_achievements: withAchievements } = games
  return `${t('player.games', { total: formatNumber(total), withAchievements: formatNumber(withAchievements) }, total)} · ${fetched}`
})

/** The §12 hint: games with achievements whose unlocks are unknown or may be outdated */
const dataHint = computed(() => {
  const games = overview.value?.games
  if (!games) return null
  const { pending, hidden, schema_outdated: outdated } = games.by_status
  if (pending + hidden + outdated === 0) return null
  const parts = [
    pending && t('player.hint.pending', { count: formatNumber(pending) }, pending),
    hidden && t('player.hint.hidden', { count: formatNumber(hidden) }, hidden),
    outdated && t('player.hint.outdated', { count: formatNumber(outdated) }, outdated),
  ].filter((part): part is string => Boolean(part))
  const list = new Intl.ListFormat(locale.value, { type: 'conjunction' }).format(parts)
  const lastKnown = pending + hidden + outdated - games.not_counted
  return [
    t('player.hint.intro', { total: formatNumber(games.with_achievements), parts: list }, games.with_achievements),
    games.not_counted > 0 ? t('player.hint.notCounted', { count: formatNumber(games.not_counted) }, games.not_counted) : null,
    lastKnown > 0 ? t('player.hint.lastKnown', { count: formatNumber(lastKnown) }, lastKnown) : null,
  ]
    .filter(Boolean)
    .join(' ')
})

const notShown = computed(() => account.value !== null && !account.value.data_shown)

const compareOpen = ref(false)
function showComparison(accountIds: number[]): void {
  void router.push(groupRoute(choiceOfMembers(accountIds)))
}

const { head: headTiles } = useProfileTiles(account, overview)

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'overview', label: t('player.nav.overview'), icon: 'bi-grid', to: { name: 'player-overview', params: { id: accountId.value } } },
  {
    key: 'games',
    label: t('player.nav.games'),
    icon: 'bi-controller',
    to: { name: 'player-games', params: { id: accountId.value } },
    count: overview.value?.games?.total ?? null,
  },
  { key: 'open', label: t('player.nav.open'), icon: 'bi-list-check', to: { name: 'player-open', params: { id: accountId.value } } },
  { key: 'rarest', label: t('player.nav.rarest'), icon: 'bi-gem', to: { name: 'player-rarest', params: { id: accountId.value } } },
  { key: 'activity', label: t('player.nav.activity'), icon: 'bi-calendar3', to: { name: 'player-activity', params: { id: accountId.value } } },
  { key: 'progress', label: t('player.nav.progress'), icon: 'bi-graph-up', to: { name: 'player-progress', params: { id: accountId.value } } },
  { key: 'groups', label: t('player.nav.groups'), icon: 'bi-people', to: { name: 'player-groups', params: { id: accountId.value } } },
])
</script>

<template>
  <nav :aria-label="t('player.breadcrumb')" class="small mb-2">
    <ol class="breadcrumb mb-0">
      <li class="breadcrumb-item"><RouterLink :to="{ name: 'players' }">{{ t('players.title') }}</RouterLink></li>
      <li v-if="account" class="breadcrumb-item active" aria-current="page">{{ account.name }}</li>
    </ol>
  </nav>

  <BAlert :model-value="error !== null" variant="danger">
    {{ error }}
    <RouterLink v-if="notFound" :to="{ name: 'players' }" class="alert-link ms-1">{{ t('player.backToList') }}</RouterLink>
  </BAlert>
  <div v-if="account === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="account">
    <PageHeader :title="account.name" :subtitle="meta">
      <template #image>
        <PlayerAvatar :name="account.name" :url="account.avatar_url" :size="80" />
      </template>
      <template #title-extra>
        {{ t('player.steamName', { name: account.display_name }) }}
        <AccountVisibilityBadge :account="account" class="ms-1" />
      </template>
      <template #actions>
        <BButton
          v-if="account.platform === 'steam'"
          :href="`${STEAM_PROFILE_URL}${encodeURIComponent(account.external_id)}`"
          target="_blank"
          rel="noopener noreferrer"
          size="sm"
          variant="outline-info"
        >
          <i class="bi bi-steam me-1" aria-hidden="true"></i>{{ t('player.steamProfile') }}
        </BButton>
        <!-- A disabled button gets no tooltip, so the wrapper carries the title -->
        <span :title="showsAchievements(account) ? undefined : t('player.compareUnavailable', { name: account.name })">
          <BButton size="sm" variant="outline-info" :disabled="!showsAchievements(account)" @click="compareOpen = true">
            <i class="bi bi-arrow-left-right me-1" aria-hidden="true"></i>{{ t('player.compare') }}
          </BButton>
        </span>
      </template>
    </PageHeader>

    <BAlert v-if="shownToAdminOnly(account)" :model-value="true" variant="info" class="py-2 small">
      <i class="bi bi-shield-lock me-1" aria-hidden="true"></i>{{ t('player.adminOnly') }}
    </BAlert>
    <BAlert v-if="notShown" :model-value="true" variant="secondary" class="py-2 small">
      <i class="bi bi-lock me-1" aria-hidden="true"></i>{{ t('player.notShownHint') }}
    </BAlert>
    <BAlert v-else-if="dataHint" :model-value="true" variant="warning" class="py-2 small">
      <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ dataHint }}
    </BAlert>

    <div class="row g-2 mb-4">
      <div v-for="tile in headTiles" :key="tile.key" class="col-6 col-lg-3">
        <StatCard :label="t(`player.tiles.${tile.key}.label`)" :value="tile.value" :info="tile.info" :sub="tile.sub" />
      </div>
    </div>

    <SidebarLayout :items="sidebarItems" :label="t('player.nav.label')">
      <RouterView />
    </SidebarLayout>

    <GroupDialog v-model="compareOpen" mode="compare" :members="[account.account_id]" @compared="showComparison" />
  </template>
</template>
