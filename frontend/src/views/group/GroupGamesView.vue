<script setup lang="ts">
/**
 * Sub-page "Games" of a group (T12, variant A of PLAN_frontend/prototyp_T12.html): every game with achievements that at
 * least two members own, with one column per member and what they reached together. The whole list comes in one answer;
 * search, filter and sorting happen here (CONVENTIONS.md §12) and live in the URL.
 * On a phone the table scrolls sideways, the names of the games stay.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, useId } from 'vue'
import { useRouter, type RouteLocationRaw } from 'vue-router'

import type { GroupGame, GroupMember } from '@/api/types'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import GameImage from '@/components/GameImage.vue'
import GameName from '@/components/GameName.vue'
import JointProgressBar from '@/components/JointProgressBar.vue'
import JointProgressLegend from '@/components/JointProgressLegend.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import SortSelect from '@/components/SortSelect.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useGroupPage } from '@/composables/useGroupPage'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import type { SortValue } from '@/composables/useSorting'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { useUrlSorting } from '@/composables/useUrlSorting'
import { groupApiPath } from '@/groupChoice'
import { jointProgress } from '@/groupGames'
import { languageOf, useI18n } from '@/i18n'

/** With more members than this, their names do not fit above the columns; the pictures have them as tooltips */
const MAX_NAMED_COLUMNS = 6

const { t, locale } = useI18n()
const { formatNumber, formatShare, formatRoundedShare } = useNumberFormat()
const router = useRouter()
const params = useQueryParams()
const { choice, countedMembers, isPair } = useGroupPage()
const ownedByAllId = useId()

const { data: games, error } = useAnswer<GroupGame[]>(() => groupApiPath(choice.value, 'games', { lang: languageOf(locale.value) }))

const onlyOwnedByAll = computed({
  get: () => params.get('all') === '1',
  set: (value) => { params.set({ all: value ? '1' : undefined }) },
})

const query = useUrlSearch()
const { hits, hitOf } = useFuzzySearch(() => games.value ?? [], ['name', 'name_english'], query)

// --- Sorting ---

const SORT_KEYS = ['joint', 'gain', 'owners', 'name'] as const
type SortKey = (typeof SORT_KEYS)[number]
const sorting = useUrlSorting<SortKey>({
  keys: SORT_KEYS,
  initialKey: 'joint',
  initialDirection: -1,
  // Names A–Z, everything else largest first
  firstDirection: (key) => (key === 'name' ? 1 : -1),
})
const sortOptions = computed(() => SORT_KEYS.map((key) => ({ key, label: t(`group.games.sort.${key}`) })))

const displayName = (game: GroupGame) => game.name ?? game.name_english ?? t('player.unnamedGame', { appId: game.app_id })

/** null: unknown, always sorted to the end */
function sortValue(game: GroupGame, key: SortKey): SortValue {
  if (key === 'name') return displayName(game)
  if (key === 'owners') return game.members.length
  const progress = jointProgress(game)
  if (progress === null) return null
  return key === 'joint' ? progress.joint : progress.joint - progress.best
}

const compare = sorting.comparator<GroupGame>(sortValue, (a, b) => sorting.collator.value.compare(displayName(a), displayName(b)))

// --- The table ---

const shown = computed(() => {
  const test = (game: GroupGame) => !onlyOwnedByAll.value || game.members.length === countedMembers.value.length
  // Searching: best hits first, as in the other lists
  if (hits.value) return hits.value.map((hit) => hit.item).filter(test)
  return (games.value ?? []).filter(test).sort(compare)
})
/** Hits the switch hides */
const hitsElsewhere = computed(() => (hits.value ? hits.value.length - shown.value.length : 0))

interface Cell {
  accountId: number
  text: string
  title: string
  /** How strong its color is, 0 to 1; null without a known progress */
  share: number | null
}

function cellOf({ account_id: accountId, name }: GroupMember, game: GroupGame): Cell {
  const owner = game.members.find((member) => member.account_id === accountId)
  if (!owner) return { accountId, text: '', title: t('group.games.cell.notOwned', { name }), share: null }
  if (owner.unlocked === null) return { accountId, text: '?', title: t('group.games.cell.unknown', { name }), share: null }
  const share = owner.unlocked / game.achievements
  const title = t(
    'group.games.cell.progress',
    { name, unlocked: formatNumber(owner.unlocked), count: formatNumber(game.achievements), share: formatShare(share) },
    game.achievements,
  )
  return { accountId, text: formatRoundedShare(share), title, share }
}

const rows = computed(() =>
  shown.value.map((game) => ({ game, progress: jointProgress(game), cells: countedMembers.value.map((member) => cellOf(member, game)) })),
)

const countLine = computed(() => {
  const count = shown.value.length
  return query.value.trim()
    ? t('playerGames.hits', { count: formatNumber(count), query: query.value.trim() }, count)
    : t('playerGames.count', { count: formatNumber(count) }, count)
})

const gameLink = (game: GroupGame): RouteLocationRaw => ({ name: 'game', params: { appId: game.app_id }, query: { ...choice.value } })

function openGame(game: GroupGame, event: MouseEvent): void {
  // The name is a link itself; a click on it must not navigate twice
  if ((event.target as HTMLElement).closest('a')) return
  void router.push(gameLink(game))
}
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="games === null && error === null" class="text-center py-4">
    <BSpinner :label="t('common.loading')" />
  </div>

  <p v-if="games?.length === 0" class="text-body-secondary">{{ t(isPair ? 'group.games.emptyPair' : 'group.games.empty') }}</p>
  <template v-else-if="games">
    <div class="d-flex flex-wrap align-items-center column-gap-3 row-gap-2 mb-2">
      <div class="search">
        <FuzzySearchInput v-model="query" :placeholder="t('playerGames.search')" />
      </div>
      <!-- Of two players both own every game listed here -->
      <div v-if="!isPair" class="form-check form-switch mb-0">
        <input :id="ownedByAllId" v-model="onlyOwnedByAll" type="checkbox" role="switch" class="form-check-input" />
        <label :for="ownedByAllId" class="form-check-label small">{{ t('group.games.ownedByAll') }}</label>
      </div>
      <SortSelect :sorting="sorting" :options="sortOptions" class="ms-sm-auto" />
    </div>
    <div class="d-flex flex-wrap justify-content-between column-gap-3 mb-2">
      <span class="small text-body-secondary" aria-live="polite">
        {{ countLine }}
        <template v-if="hitsElsewhere > 0">
          ·
          <a href="#" @click.prevent="onlyOwnedByAll = false">{{ t('playerGames.elsewhere', { count: formatNumber(hitsElsewhere) }, hitsElsewhere) }}</a>
        </template>
        <template v-if="query.trim() && rows.length > 1"> · {{ t('playerGames.bestFirst') }}</template>
      </span>
      <JointProgressLegend />
    </div>

    <div v-if="rows.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-4">{{ t('playerGames.noMatch') }}</div>
    </div>
    <div v-else class="table-responsive">
      <table class="matrix">
        <thead>
          <tr>
            <th scope="col" class="name">{{ t('group.games.game') }}</th>
            <th scope="col" class="together">{{ t('group.games.together') }}</th>
            <th v-for="member in countedMembers" :key="member.account_id" scope="col" class="text-center">
              <PlayerAvatar :name="member.name" :url="member.avatar_url" />
              <div v-if="countedMembers.length <= MAX_NAMED_COLUMNS" class="member-name fw-normal text-truncate mx-auto" :title="member.name">
                {{ member.name }}
              </div>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="{ game, progress, cells } in rows" :key="game.app_id" class="game-row" @click="openGame(game, $event)">
            <th scope="row" class="name">
              <RouterLink :to="gameLink(game)" class="d-flex align-items-center gap-2 text-decoration-none text-reset">
                <span class="d-none d-sm-block"><GameImage :name="displayName(game)" :url="game.header_url" :width="64" /></span>
                <span class="small"><GameName :game="game" :hit="hitOf.get(game)" /></span>
              </RouterLink>
            </th>
            <td class="together">
              <template v-if="progress">
                <div class="small num">{{ formatShare(progress.joint) }}</div>
                <JointProgressBar :progress="progress" />
              </template>
              <span v-else class="small text-body-secondary">{{ t('group.games.unknown') }}</span>
            </td>
            <td
              v-for="cell in cells"
              :key="cell.accountId"
              class="cell num"
              :class="{ known: cell.share !== null }"
              :style="{ '--share': cell.share ?? 0 }"
              :title="cell.title"
            >
              {{ cell.text }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="small text-body-secondary mt-2">{{ t('group.games.hint') }}</p>
  </template>
</template>

<style scoped>
.search {
  flex: 1 1 14rem;
  max-width: 22rem;
}

.matrix {
  width: 100%;
  border-collapse: separate;
  border-spacing: 2px;
}

.matrix th,
.matrix td {
  padding: 0.3rem;
}

.matrix thead th {
  font-size: 0.8rem;
  font-weight: 600;
  vertical-align: bottom;
}

/* Stays when the table scrolls sideways */
.matrix .name {
  position: sticky;
  left: 0;
  z-index: 1;
  min-width: 8rem;
  background-color: var(--bs-body-bg);
}

.matrix .together {
  min-width: 8rem;
}

.member-name {
  max-width: 4.5rem;
}

.matrix .cell {
  width: 3.2rem;
  min-width: 3.2rem;
  font-size: 0.78rem;
  text-align: center;
  color: var(--bs-secondary-color);
  border-radius: 4px;
}

.matrix .known {
  color: var(--bs-emphasis-color);
  background-color: color-mix(in srgb, var(--bs-secondary-bg), var(--app-progress-color) calc(var(--share) * 70%));
}

.game-row {
  cursor: pointer;
}

.game-row:hover .name {
  text-decoration: underline;
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

@media (min-width: 576px) {
  .matrix .name {
    min-width: 13rem;
  }
}
</style>
