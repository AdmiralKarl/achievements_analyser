<script setup lang="ts">
/**
 * Page of one game (T7, PLAN_frontend/prototyp_T7_V2.html, variant A): head with key figures, our players in the
 * game, and every achievement by set with who of us has it.
 *
 * - Everything of the game comes at once (even 5000 achievements); filter, search and sorting happen here
 *   (CONVENTIONS.md §12). Rows are drawn step by step per set (100, then "100 more · all"); from 300 achievements on,
 *   every set but the first starts folded.
 * - ?account=<id> shows the page from one player's point of view: their achievements colored with date and a green
 *   edge, open ones grey, and the filter "open for X". A click on a player (table, panel) sets it.
 * - A click on an achievement's row (or its counter "k of n") opens a panel below it with who has it and who lacks
 *   it; only one is open at a time. T16 adds more to that panel later.
 * - Filter and sorting live in the URL as well (useQueryParams), so a link shows the same list.
 * - Only owners with fetched unlocks count (CONVENTIONS.md §12); "started" means at least one unlock.
 */
import { BAlert, BBadge, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, shallowRef, watch } from 'vue'
import { useRoute, type RouteLocationRaw } from 'vue-router'

import { ApiError, getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AccountDetail, GameAchievement, GameAchievementSet, GameHead, GameOwner, ListedAchievement } from '@/api/types'
import type { Unlocker } from '@/components/AchievementOwners.vue'
import AchievementSetCard from '@/components/AchievementSetCard.vue'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import GameAchievementItem from '@/components/GameAchievementItem.vue'
import GameImage from '@/components/GameImage.vue'
import GameOwnersTable, { type OwnerProgress } from '@/components/GameOwnersTable.vue'
import PageHeader from '@/components/PageHeader.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import StatCard from '@/components/StatCard.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import { useSorting, type SortValue } from '@/composables/useSorting'
import { languageOf, useI18n, type MessageKey } from '@/i18n'

/** Rows drawn per set at first and per "more" (PLAN.md T7) */
const STEP = 100
/** From this many achievements on, every set but the first starts folded */
const FOLD_FROM = 300

const { t, locale } = useI18n()
const route = useRoute()
const params = useQueryParams()
const { formatNumber, formatShare, formatSteamPercent, formatPlaytime } = useNumberFormat()
const { formatDate } = useDateFormat()

const appId = computed(() => Number(route.params.appId))

// --- Loading ---

/** api_name of the achievement whose panel is open */
const expanded = ref<string | null>(null)
/** Search in the achievements' names */
const query = ref('')

const head = shallowRef<GameHead | null>(null)
const sets = shallowRef<GameAchievementSet[] | null>(null)
const owners = shallowRef<GameOwner[] | null>(null)
const error = ref<string | null>(null)

/** Head and achievements carry texts in the chosen language, so a language switch loads them again */
async function loadTexts(id: number): Promise<void> {
  const language = languageOf(locale.value)
  const query = `?lang=${encodeURIComponent(language)}`
  try {
    const [newHead, newSets] = await Promise.all([
      getJson<GameHead>(`/api/games/${id}${query}`),
      getJson<GameAchievementSet[]>(`/api/games/${id}/achievements${query}`),
    ])
    // An older answer (other game, other language) arriving late must not replace the newer one
    if (id !== appId.value || languageOf(locale.value) !== language) return
    head.value = newHead
    sets.value = newSets
  } catch (caught) {
    error.value = errorMessage(caught)
  }
}

async function loadOwners(id: number): Promise<void> {
  try {
    const answer = await getJson<GameOwner[]>(`/api/games/${id}/accounts`)
    if (id === appId.value) owners.value = answer
  } catch (caught) {
    error.value = errorMessage(caught)
  }
}

watch(
  appId,
  (id) => {
    head.value = null
    sets.value = null
    owners.value = null
    error.value = null
    expanded.value = null
    query.value = ''
    void loadTexts(id)
    void loadOwners(id)
  },
  { immediate: true },
)
watch(locale, () => loadTexts(appId.value))

const gameName = computed(() => head.value?.name ?? t('player.unnamedGame', { appId: appId.value }))

// --- Our players ---

const ownerProgress = computed<OwnerProgress[]>(() =>
  (owners.value ?? []).map((owner) => {
    const times = owner.unlocks === null ? [] : Object.values(owner.unlocks).filter((at): at is string => at !== null)
    return {
      owner,
      unlocked: owner.unlocks === null ? null : Object.keys(owner.unlocks).length,
      // ISO 8601 in UTC sorts as text
      lastUnlockedAt: times.length ? times.reduce((latest, at) => (at > latest ? at : latest)) : null,
    }
  }),
)
/** Owners with at least one known unlock: the "n" of "k of n" */
const started = computed(() => ownerProgress.value.filter((entry) => (entry.unlocked ?? 0) > 0).map((entry) => entry.owner))

/** Per achievement: who of us has it (AchievementOwners sorts them) */
const unlockers = computed(() => {
  const result = new Map<string, Unlocker[]>()
  for (const owner of started.value) {
    for (const [apiName, at] of Object.entries(owner.unlocks ?? {})) {
      const list = result.get(apiName) ?? []
      list.push({ owner, at })
      result.set(apiName, list)
    }
  }
  return result
})
// One shared empty list: a new [] per render would count as a changed prop and update the row
const NOBODY: Unlocker[] = []
const haveOf = (apiName: string) => unlockers.value.get(apiName) ?? NOBODY

// --- The chosen player (?account=) ---

const selectedId = computed(() => params.getPositive('account') ?? null)
const selectedOwner = computed(() => (owners.value ?? []).find((owner) => owner.account_id === selectedId.value) ?? null)
/** null: nobody chosen, or their unlocks are unknown */
const selectedUnlocks = computed(() => selectedOwner.value?.unlocks ?? null)

/** A chosen account that does not own the game: its name comes from its profile */
const otherAccount = shallowRef<AccountDetail | null>(null)
const otherMissing = ref(false)
watch(
  [selectedId, owners],
  async ([id, list]) => {
    otherAccount.value = null
    otherMissing.value = false
    if (id === null || list === null || list.some((owner) => owner.account_id === id)) return
    try {
      const account = await getJson<AccountDetail>(`/api/accounts/${id}`)
      if (id === selectedId.value) otherAccount.value = account
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 404) otherMissing.value = true
      else error.value = errorMessage(caught)
    }
  },
  { immediate: true },
)

function accountLink(accountId: number): RouteLocationRaw {
  return { query: { ...route.query, account: String(accountId) } }
}

function showForEveryone(): void {
  params.set({ account: undefined, filter: filter.value === 'open' ? undefined : params.get('filter') })
}

// A new point of view: back to the top, where the hint says whose view it is
watch(selectedId, () => {
  expanded.value = null
  window.scrollTo({ top: 0 })
})

// --- Key figures ---

interface Figure {
  key: 'achievements' | 'average' | 'rarest' | 'owners' | 'ourAverage' | 'everyone'
  value: string
  sub: string | null
}

const figures = computed<Figure[]>(() => {
  const game = head.value
  if (!game) return []
  const { achievements } = game
  const total = achievements.total
  const shares = started.value.map((owner) => Object.keys(owner.unlocks ?? {}).length / total)
  const everyone = started.value.length ? allAchievements.value.filter((item) => haveOf(item.achievement.api_name).length === started.value.length).length : null
  const rarest = achievements.rarest
  return [
    {
      key: 'achievements',
      value: formatNumber(total),
      sub: achievements.archived
        ? t('gamePage.figures.achievements.archived', { count: formatNumber(achievements.archived) }, achievements.archived)
        : t('gamePage.figures.achievements.sets', { count: formatNumber(achievements.sets) }, achievements.sets),
    },
    {
      key: 'average',
      value: achievements.average_percent === null ? '–' : formatShare(achievements.average_percent / 100),
      sub: t('gamePage.figures.average.sub'),
    },
    {
      key: 'rarest',
      value: rarest ? formatSteamPercent(rarest.global_percent) : '–',
      sub: rarest
        ? rarest.achievement
          ? (rarest.achievement.name ?? rarest.achievement.api_name)
          : t('gamePage.figures.rarest.ties', { count: formatNumber(rarest.count) })
        : null,
    },
    {
      key: 'owners',
      value: owners.value === null ? '…' : formatNumber(owners.value.length),
      sub: owners.value === null ? null : t('gamePage.figures.owners.sub', { count: formatNumber(started.value.length) }),
    },
    {
      key: 'ourAverage',
      value: shares.length ? formatShare(shares.reduce((sum, share) => sum + share, 0) / shares.length) : '–',
      sub: t('gamePage.figures.ourAverage.sub'),
    },
    {
      key: 'everyone',
      value: everyone === null ? '–' : formatNumber(everyone),
      sub: t('gamePage.figures.everyone.sub'),
    },
  ]
})

const releaseLine = computed(() => {
  const game = head.value
  if (!game?.release_date) return null
  const date = formatDate(game.release_date)
  if (game.is_early_access) return t('gamePage.release.earlyAccess', { date })
  if (game.original_release_date) return t('gamePage.release.afterEarlyAccess', { date, start: formatDate(game.original_release_date) })
  return t('gamePage.release.released', { date })
})
const storeUrl = computed(() => `https://store.steampowered.com/app/${appId.value}/`)

// --- Achievements: items, filter, search, sorting ---

interface Item {
  /** Searched by Fuse.js */
  name: string | null
  achievement: GameAchievement
  /** What AchievementRow shows; the set is in the card's head, so the row has no badge */
  listed: ListedAchievement
  /** Position in Steam's order */
  index: number
}

const items = computed(() => {
  let index = 0
  return (sets.value ?? []).map((set) => ({
    set,
    items: set.achievements.map<Item>((achievement) => ({
      name: achievement.name,
      achievement,
      listed: {
        ...achievement,
        app_id: appId.value,
        game_name: head.value?.name ?? null,
        header_url: head.value?.header_url ?? null,
        achievement_set: null,
      },
      index: index++,
    })),
  }))
})
const allAchievements = computed(() => items.value.flatMap((entry) => entry.items))

const FILTERS = ['all', 'open', 'nobody', 'everyone'] as const
type Filter = (typeof FILTERS)[number]
/** "open" needs a chosen player with known unlocks; without one it falls back to all */
const filter = computed<Filter>(() => {
  const value = params.get('filter')
  if (value === 'open') return selectedUnlocks.value ? 'open' : 'all'
  return value === 'nobody' || value === 'everyone' ? value : 'all'
})
function setFilter(value: Filter): void {
  params.set({ filter: value === 'all' ? undefined : value })
}

function passes(item: Item): boolean {
  const have = haveOf(item.achievement.api_name).length
  switch (filter.value) {
    case 'all':
      return true
    case 'open':
      return !(item.achievement.api_name in (selectedUnlocks.value ?? {}))
    case 'nobody':
      return have === 0
    case 'everyone':
      return started.value.length > 0 && have === started.value.length
  }
}

const { hits } = useFuzzySearch(allAchievements, ['name'], query)
const hitSet = computed(() => (hits.value ? new Set(hits.value.map((hit) => hit.item)) : null))

const SORT_KEYS = ['steam', 'percent', 'name'] as const
type SortKey = (typeof SORT_KEYS)[number]
const sorting = useSorting<SortKey>({
  keys: SORT_KEYS,
  initialKey: 'steam',
  initialDirection: 1,
  // Steam's order and names from the start, the percentage most common first
  firstDirection: (key) => (key === 'percent' ? -1 : 1),
})
const DEFAULT_SORT = 'steam'
// The URL leads; the select and the direction button write to it
watch(
  () => params.get('sort'),
  (value) => {
    if (!sorting.setParam(value ?? DEFAULT_SORT)) sorting.setParam(DEFAULT_SORT)
  },
  { immediate: true },
)
watch(sorting.param, (value) => {
  if (value !== (params.get('sort') ?? DEFAULT_SORT)) params.set({ sort: value === DEFAULT_SORT ? undefined : value })
})

function sortValue(item: Item, key: SortKey): SortValue {
  switch (key) {
    case 'steam':
      return item.index
    case 'percent':
      return item.achievement.global_percent
    case 'name':
      return item.name ?? item.achievement.api_name
  }
}
const compare = sorting.comparator<Item>(sortValue, (a, b) => a.index - b.index)

// --- Sets: folded, step by step ---

/** The user's own clicks on a set's head; they win over the defaults until filter or search change */
const setChoice = ref(new Map<number, boolean>())
/** Rows to draw per set, beyond STEP */
const limits = ref(new Map<number, number>())
watch([filter, query, () => sorting.param.value, appId], () => {
  setChoice.value = new Map()
  limits.value = new Map()
})

const searching = computed(() => hitSet.value !== null)
const bigGame = computed(() => (head.value?.achievements.total ?? 0) >= FOLD_FROM)

const setViews = computed(() =>
  items.value
    .map(({ set, items: setItems }, position) => {
      const matching = setItems.filter((item) => (hitSet.value === null || hitSet.value.has(item)) && passes(item)).sort(compare)
      if (!matching.length && (filter.value !== 'all' || searching.value)) return null
      // While searching or filtering to a few rows, a folded set would hide what was asked for
      const openByDefault = !bigGame.value || position === 0 || searching.value || (filter.value !== 'all' && matching.length <= STEP)
      const open = setChoice.value.get(set.set_id) ?? openByDefault
      const limit = limits.value.get(set.set_id) ?? STEP
      const unlocks = selectedUnlocks.value
      const ofOurs = started.value
      return {
        set,
        open,
        matching: matching.length,
        rows: open ? matching.slice(0, limit) : [],
        player: unlocks && selectedOwner.value ? { name: selectedOwner.value.name, unlocked: set.achievements.filter((a) => a.api_name in unlocks).length } : null,
        complete: ofOurs.length
          ? { count: ofOurs.filter((owner) => set.achievements.every((a) => a.api_name in (owner.unlocks ?? {}))).length, of: ofOurs.length }
          : null,
      }
    })
    .filter((view) => view !== null),
)

function toggleSet(setId: number, open: boolean): void {
  setChoice.value = new Map(setChoice.value).set(setId, !open)
}
function showMore(setId: number, count: number): void {
  limits.value = new Map(limits.value).set(setId, (limits.value.get(setId) ?? STEP) + count)
}

// --- One row ---

function toggle(apiName: string): void {
  expanded.value = expanded.value === apiName ? null : apiName
}
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="head === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="head">
    <PageHeader :title="gameName">
      <template #image>
        <GameImage :name="gameName" :url="head.header_url" :width="276" />
      </template>
      <template #subtitle>
        <template v-if="releaseLine">{{ releaseLine }}</template>
        <BBadge v-if="head.is_early_access" variant="warning" class="ms-1">{{ t('gamePage.release.badge') }}</BBadge>
        <template v-if="releaseLine"> · </template>{{ t('gamePage.appId', { appId: head.app_id }) }}
      </template>
      <template #actions>
        <a :href="storeUrl" class="btn btn-sm btn-outline-secondary" target="_blank" rel="noopener noreferrer">
          <i class="bi bi-steam me-1" aria-hidden="true"></i>{{ t('gamePage.store') }}
        </a>
      </template>
    </PageHeader>

    <div class="row g-2 mb-3">
      <div v-for="figure in figures" :key="figure.key" class="col-6 col-md-4 col-xl-2">
        <StatCard :label="t(`gamePage.figures.${figure.key}.label`)" :value="figure.value" :info="t(`gamePage.figures.${figure.key}.info`)" :sub="figure.sub" />
      </div>
    </div>

    <div v-if="selectedId !== null && owners !== null" class="alert alert-info d-flex flex-wrap align-items-center gap-2 py-2" role="status">
      <template v-if="selectedOwner">
        <PlayerAvatar :name="selectedOwner.name" :url="selectedOwner.avatar_url" :size="32" />
        <div class="me-auto">
          <i18n-t :keypath="'gamePage.view.for' satisfies MessageKey" tag="span" scope="global">
            <template #name>
              <RouterLink :to="{ name: 'player-overview', params: { id: selectedOwner.account_id } }" class="fw-semibold">{{ selectedOwner.name }}</RouterLink>
            </template>
          </i18n-t>:
          <template v-if="selectedUnlocks">
            {{
              t('gamePage.view.progress', {
                unlocked: formatNumber(Object.keys(selectedUnlocks).length),
                total: formatNumber(head.achievements.total),
                time: formatPlaytime(selectedOwner.playtime_minutes),
              })
            }}
          </template>
          <template v-else>{{ t('gamePage.view.unknown') }}</template>
        </div>
      </template>
      <div v-else-if="otherAccount" class="me-auto">
        <PlayerAvatar :name="otherAccount.name" :url="otherAccount.avatar_url" :size="32" class="me-2" />
        <i18n-t :keypath="(otherAccount.is_public ? 'gamePage.view.notOwned' : 'gamePage.view.private') satisfies MessageKey" tag="span" scope="global">
          <template #name>
            <RouterLink :to="{ name: 'player-overview', params: { id: otherAccount.id } }" class="fw-semibold">{{ otherAccount.name }}</RouterLink>
          </template>
        </i18n-t>
      </div>
      <div v-else-if="otherMissing" class="me-auto">{{ t('gamePage.view.unknownAccount') }}</div>
      <div v-else class="me-auto"><BSpinner small :label="t('common.loading')" /></div>
      <button type="button" class="btn btn-sm btn-outline-secondary" @click="showForEveryone">
        <i class="bi bi-x-lg me-1" aria-hidden="true"></i>{{ t('gamePage.view.everyone') }}
      </button>
    </div>

    <h2 class="h5 mt-4 mb-2">
      {{ t('gamePage.players.title') }}
      <small v-if="owners" class="text-body-secondary fs-6">
        {{ t('gamePage.players.count', { owners: formatNumber(owners.length), started: formatNumber(started.length) }, owners.length) }}
      </small>
    </h2>
    <div v-if="owners === null" class="py-2"><BSpinner small :label="t('common.loading')" /></div>
    <p v-else-if="owners.length === 0" class="text-body-secondary">{{ t('gamePage.players.none') }}</p>
    <GameOwnersTable v-else :owners="ownerProgress" :total="head.achievements.total" :selected="selectedId" :account-link="accountLink" />

    <h2 class="h5 mt-4 mb-2">{{ t('gamePage.achievements.title') }}</h2>
    <p v-if="head.achievements.total === 0" class="text-body-secondary">{{ t('gamePage.achievements.none') }}</p>
    <div v-else-if="sets === null || owners === null" class="text-center py-4"><BSpinner :label="t('common.loading')" /></div>
    <template v-else>
      <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
        <div class="d-flex flex-wrap gap-1" role="group" :aria-label="t('gamePage.filters.label')">
          <button
            v-for="key in FILTERS"
            :key="key"
            type="button"
            class="btn btn-sm rounded-pill"
            :class="filter === key ? 'btn-primary' : 'btn-outline-secondary'"
            :aria-pressed="filter === key"
            :disabled="key === 'open' && !selectedUnlocks"
            :title="key === 'open' && !selectedUnlocks ? t('gamePage.filters.openHint') : undefined"
            @click="setFilter(key)"
          >
            {{ key === 'open' && selectedOwner ? t('gamePage.filters.openFor', { name: selectedOwner.name }) : t(`gamePage.filters.${key}`) }}
          </button>
        </div>
        <div class="search">
          <FuzzySearchInput v-model="query" :placeholder="t('gamePage.achievements.search')" />
        </div>
        <div class="d-flex align-items-center gap-1 ms-auto">
          <label for="achievements-sort" class="small text-body-secondary text-nowrap">{{ t('gamePage.sort.label') }}</label>
          <select
            id="achievements-sort"
            class="form-select form-select-sm w-auto"
            :value="sorting.key.value"
            @change="sorting.sortBy(($event.target as HTMLSelectElement).value as SortKey)"
          >
            <option v-for="key in SORT_KEYS" :key="key" :value="key">{{ t(`gamePage.sort.${key}`) }}</option>
          </select>
          <button
            type="button"
            class="btn btn-sm btn-outline-secondary"
            :title="t(sorting.direction.value === 1 ? 'playerGames.sort.ascending' : 'playerGames.sort.descending')"
            :aria-label="t(sorting.direction.value === 1 ? 'playerGames.sort.ascending' : 'playerGames.sort.descending')"
            @click="sorting.toggleDirection()"
          >
            <i class="bi" :class="sorting.direction.value === 1 ? 'bi-sort-up' : 'bi-sort-down'" aria-hidden="true"></i>
          </button>
        </div>
      </div>

      <div v-if="setViews.length === 0" class="card">
        <div class="card-body text-center text-body-secondary py-4">{{ t('gamePage.achievements.noMatch') }}</div>
      </div>
      <AchievementSetCard
        v-for="view in setViews"
        :key="view.set.set_id"
        :achievement-set="view.set"
        :open="view.open"
        :matching="view.matching"
        :shown="view.rows.length"
        :step="STEP"
        :player="view.player"
        :complete="view.complete"
        @toggle="toggleSet(view.set.set_id, view.open)"
        @more="showMore(view.set.set_id, STEP)"
        @all="showMore(view.set.set_id, view.matching)"
      >
        <GameAchievementItem
          v-for="item in view.rows"
          :key="item.achievement.api_name"
          :achievement="item.listed"
          :have="haveOf(item.achievement.api_name)"
          :started="started"
          :player="selectedUnlocks ? selectedOwner : null"
          :expanded="expanded === item.achievement.api_name"
          :account-link="accountLink"
          @toggle="toggle(item.achievement.api_name)"
        />
      </AchievementSetCard>
    </template>
  </template>
</template>

<style scoped>
.search {
  flex: 1 1 14rem;
  max-width: 22rem;
}
</style>
