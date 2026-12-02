<script setup lang="ts">
/**
 * Profile of a player account in the style of SteamDB (PLAN_frontend/PLAN.md): head with picture, names and links,
 * the four most important key figures (useProfileTiles; the others are on the sub-page "Overview"), and a sidebar
 * with the sub-pages (nested routes below /players/:id).
 * Only games with fetched unlocks count (CONVENTIONS.md §12); a hint names the games left out or possibly outdated.
 * A private profile shows its head, but no figures.
 */
import { BAlert, BBadge, BButton, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { ApiError, getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AccountDetail, AccountOverview } from '@/api/types'
import PageHeader from '@/components/PageHeader.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'
import StatCard from '@/components/StatCard.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { providePlayerProfile } from '@/composables/usePlayerProfile'
import { useProfileTiles } from '@/composables/useProfileTiles'
import { languageOf } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatRelative } = useDateFormat()
const route = useRoute()

const STEAM_PROFILE_URL = 'https://steamcommunity.com/profiles/'

const accountId = computed(() => String(route.params.id))
const account = ref<AccountDetail | null>(null)
const overview = ref<AccountOverview | null>(null)
const error = ref<string | null>(null)
const notFound = ref(false)

const failed = computed(() => error.value !== null)
providePlayerProfile({ account, overview, failed })

async function loadAccount(id: string): Promise<void> {
  account.value = null
  error.value = null
  notFound.value = false
  try {
    const answer = await getJson<AccountDetail>(`/api/accounts/${encodeURIComponent(id)}`)
    if (id === accountId.value) account.value = answer
  } catch (caught) {
    notFound.value = caught instanceof ApiError && caught.status === 404
    error.value = errorMessage(caught)
  }
}

/** Names of the rarest achievement come in the chosen language, so a language switch loads the overview again */
async function loadOverview(id: string): Promise<void> {
  const language = languageOf(locale.value)
  try {
    const answer = await getJson<AccountOverview>(`/api/accounts/${encodeURIComponent(id)}/stats/overview?lang=${encodeURIComponent(language)}`)
    // An older answer (other account, other language) arriving late must not replace the newer one
    if (id === accountId.value && languageOf(locale.value) === language) overview.value = answer
  } catch (caught) {
    // A 404 is shown once, by loadAccount
    if (!(caught instanceof ApiError && caught.status === 404)) error.value = errorMessage(caught)
  }
}

// The same view is reused when going from one profile to another
watch(
  accountId,
  (id) => {
    overview.value = null
    void loadAccount(id)
    void loadOverview(id)
  },
  { immediate: true },
)
watch(locale, () => loadOverview(accountId.value))

const meta = computed(() => {
  const data = account.value
  if (!data) return null
  const fetched = t('player.lastFetched', { when: formatRelative(data.last_fetched_at) })
  if (!data.games) return `${t('player.private')} · ${fetched}`
  const games = t(
    'player.games',
    { total: formatNumber(data.games.total), withAchievements: formatNumber(data.games.with_achievements) },
    data.games.total,
  )
  return `${games} · ${fetched}`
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

const isPrivate = computed(() => account.value !== null && !account.value.is_public)
/** All achievements hidden by Steam (game details private), see PlayersView */
const hidesAchievements = computed(() => {
  const games = overview.value?.games
  return games ? games.with_achievements > 0 && games.by_status.hidden === games.with_achievements : false
})

const { head: headTiles } = useProfileTiles(account, overview)

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'overview', label: t('player.nav.overview'), icon: 'bi-grid', to: { name: 'player-overview', params: { id: accountId.value } } },
  {
    key: 'games',
    label: t('player.nav.games'),
    icon: 'bi-controller',
    to: { name: 'player-games', params: { id: accountId.value } },
    count: account.value?.games?.total ?? null,
  },
  { key: 'open', label: t('player.nav.open'), icon: 'bi-list-check', to: { name: 'player-open', params: { id: accountId.value } } },
  { key: 'rarest', label: t('player.nav.rarest'), icon: 'bi-gem', to: { name: 'player-rarest', params: { id: accountId.value } } },
  { key: 'activity', label: t('player.nav.activity'), icon: 'bi-calendar3', to: { name: 'player-activity', params: { id: accountId.value } } },
  { key: 'compare', label: t('player.nav.compare'), icon: 'bi-arrow-left-right', plan: 'T11' },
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
        <BBadge v-if="isPrivate" variant="secondary" class="ms-1">{{ t('players.private') }}</BBadge>
        <BBadge v-else-if="hidesAchievements" variant="secondary" class="ms-1" :title="t('players.hiddenTitle')">
          {{ t('players.hidden') }}
        </BBadge>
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
        <!-- Comes with T11; a disabled button gets no tooltip, so the wrapper carries the title -->
        <span :title="t('sidebar.comingWith', { plan: 'T11' })">
          <BButton size="sm" variant="outline-secondary" disabled>
            <i class="bi bi-arrow-left-right me-1" aria-hidden="true"></i>{{ t('player.compare') }}
            <BBadge variant="secondary" class="ms-1">{{ t('comingSoon.badge') }}</BBadge>
          </BButton>
        </span>
      </template>
    </PageHeader>

    <BAlert v-if="isPrivate" :model-value="true" variant="secondary" class="py-2 small">
      <i class="bi bi-lock me-1" aria-hidden="true"></i>{{ t('player.privateHint') }}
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
  </template>
</template>
