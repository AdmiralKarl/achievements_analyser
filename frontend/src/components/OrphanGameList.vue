<script setup lang="ts">
/**
 * The orphans of "Dead data": stored games that no account showing its games owns, in the views of "All games"
 * (GameList). Search, sorting and pages happen here and live in the URL. The hidden owners by name only for admin.
 */
import { computed, useTemplateRef } from 'vue'
import { RouterLink } from 'vue-router'

import type { HiddenData, OrphanGame } from '@/api/types'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import GameCountLine from '@/components/GameCountLine.vue'
import GameList from '@/components/GameList.vue'
import GameViewSwitch from '@/components/GameViewSwitch.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import SortableHeader from '@/components/SortableHeader.vue'
import SortSelect from '@/components/SortSelect.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useGameLink } from '@/composables/useGameLink'
import { useGameName } from '@/composables/useGameName'
import { useNumberFormat } from '@/composables/useNumberFormat'
import type { SortValue } from '@/composables/useSorting'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { useBrowserPages } from '@/composables/useUrlPage'
import { useUrlSearch } from '@/composables/useUrlSearch'
import { useUrlSorting } from '@/composables/useUrlSorting'
import { GAME_LIST_VIEWS } from '@/gameList'
import { useI18n } from '@/i18n'
import { ownersOf } from '@/orphanGames'

const { orphans, accounts } = defineProps<{
  orphans: readonly OrphanGame[]
  /** For the names of the hidden owners */
  accounts: readonly HiddenData[]
}>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatRelative, formatDateTime } = useDateFormat()
const gameLink = useGameLink()
const displayName = useGameName()

const query = useUrlSearch()
const { hits, hitOf } = useFuzzySearch(() => orphans, ['name', 'name_english'], query)

const SORT_KEYS = ['name', 'achievements', 'fetched', 'owners'] as const
type SortKey = (typeof SORT_KEYS)[number]
const sorting = useUrlSorting<SortKey>({
  keys: SORT_KEYS,
  // Games without any owner first: nobody would miss them
  initialKey: 'owners',
  initialDirection: 1,
  // Names A–Z, the longest unfetched first, the fewest owners first, the most achievements first
  firstDirection: (key) => (key === 'achievements' ? -1 : 1),
})
const sortOptions = computed(() => SORT_KEYS.map((key) => ({ key, label: t(`queue.hidden.orphans.sort.${key}`) })))

function sortValue(game: OrphanGame, key: SortKey): SortValue {
  switch (key) {
    case 'name':
      return displayName(game)
    case 'achievements':
      return game.achievements
    case 'fetched':
      return game.fetched_at
    case 'owners':
      return game.hidden_owners
  }
}
const compare = sorting.comparator<OrphanGame>(sortValue, (a, b) => sorting.collator.value.compare(displayName(a), displayName(b)))

// Searching: best hits first, as in the other lists
const rows = computed(() => hits.value?.map((hit) => hit.item) ?? [...orphans].sort(compare))

const top = useTemplateRef<HTMLElement>('top')
const { page, pageCount, pageRows, pageText } = useBrowserPages(rows, top)
const view = useStoredChoice('orphan-games-view', GAME_LIST_VIEWS, 'table')

const ownersText = (game: OrphanGame) =>
  game.hidden_owners === 0 ? t('queue.hidden.orphans.noOwner') : t('queue.hidden.orphans.owners', { count: formatNumber(game.hidden_owners) }, game.hidden_owners)
const summaryText = (game: OrphanGame) =>
  [t('games.all.achievements', { count: formatNumber(game.achievements) }, game.achievements), ownersText(game), formatRelative(game.fetched_at)].join(' · ')
</script>

<template>
  <div ref="top" class="list">
    <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
      <div class="search">
        <FuzzySearchInput v-model="query" :placeholder="t('playerGames.search')" />
      </div>
      <div class="d-flex flex-wrap align-items-center gap-2 ms-auto">
        <SortSelect :sorting="sorting" :options="sortOptions" />
        <GameViewSwitch v-model="view" />
      </div>
    </div>

    <GameCountLine :count="rows.length" :query="query" :hidden="0" class="d-block mb-2">
      <template v-if="pageText"> · {{ pageText }}</template>
    </GameCountLine>

    <GameList :games="pageRows" :view="view" :link-to="(game) => gameLink(game.app_id)" :hit-of="hitOf">
      <template #head>
        <SortableHeader
          v-for="key in SORT_KEYS"
          :key="key"
          :sorting="sorting"
          :column="key"
          :label="t(`queue.hidden.orphans.sort.${key}`)"
          :class="[`${key}-column`, { 'text-end': key === 'achievements' || key === 'owners' }]"
        />
      </template>
      <template #cells="{ game }">
        <td class="text-end small num">{{ game.achievements ? formatNumber(game.achievements) : '–' }}</td>
        <td class="small" :title="formatDateTime(game.fetched_at)">{{ formatRelative(game.fetched_at) }}</td>
        <td class="text-end small">
          <span :class="{ 'text-body-secondary': game.hidden_owners === 0 }">{{ game.hidden_owners === 0 ? t('queue.hidden.orphans.noOwner') : formatNumber(game.hidden_owners) }}</span>
          <div v-if="ownersOf(game, accounts)?.length" class="text-body-secondary">
            <template v-for="(owner, index) in ownersOf(game, accounts)" :key="owner.account_id">
              <template v-if="index > 0">, </template>
              <RouterLink :to="{ name: 'player-overview', params: { id: owner.account_id } }">{{ owner.name }}</RouterLink>
            </template>
          </div>
        </td>
      </template>
      <template #row="{ game }">
        <div class="small text-body-secondary">{{ summaryText(game) }}</div>
      </template>
      <template #tile="{ game }">
        <div class="small text-body-secondary">{{ summaryText(game) }}</div>
      </template>
    </GameList>
    <PaginationBar v-model="page" :page-count="pageCount" class="mt-3" />
  </div>
</template>

<style scoped>
/* Below the navbar when another page scrolls here */
.list {
  scroll-margin-top: 5rem;
}

.search {
  flex: 1 1 16rem;
  max-width: 24rem;
}

.name-column {
  min-width: 11rem;
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
</style>
