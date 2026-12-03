import { computed, ref, watch, type Ref } from 'vue'

import type { GameAchievement, GameAchievementSet, GameHead, GameOwner, ListedAchievement } from '@/api/types'
import type { Unlocker } from '@/components/AchievementOwners.vue'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useQueryParams } from '@/composables/useQueryParams'
import type { SortValue } from '@/composables/useSorting'
import { useUrlSorting } from '@/composables/useUrlSorting'
import { hasUnlocked } from '@/unlocks'

/** "open": the chosen player lacks it; "nobody" and "everyone" of those who started the game */
export const ACHIEVEMENT_FILTERS = ['all', 'open', 'nobody', 'everyone'] as const
export type AchievementFilter = (typeof ACHIEVEMENT_FILTERS)[number]

export const ACHIEVEMENT_SORT_KEYS = ['steam', 'percent', 'name'] as const
export type AchievementSortKey = (typeof ACHIEVEMENT_SORT_KEYS)[number]

interface Item {
  /** Searched by Fuse.js */
  name: string | null
  achievement: GameAchievement
  /** What AchievementRow shows; the set is in the card's head, so the row has no badge */
  listed: ListedAchievement
  /** Position in Steam's order */
  index: number
}

export interface FilteredSet {
  set: GameAchievementSet
  /** Its achievements that pass filter and search, sorted */
  matching: Item[]
}

/** What the filter needs to know of the page (useGamePage) */
interface FilteredPage {
  head: Readonly<Ref<GameHead | null>>
  sets: Readonly<Ref<GameAchievementSet[] | null>>
  haveOf: (apiName: string) => Unlocker[]
  everyoneHas: (apiName: string) => boolean
  selectedUnlocks: Readonly<Ref<GameOwner['unlocks']>>
}

/** Filter, search and sorting of a game's achievements on its page. Filter and sorting are kept in the URL. */
export function useAchievementFilter(
  appId: Readonly<Ref<number>>,
  { head, sets, haveOf, everyoneHas, selectedUnlocks }: FilteredPage,
) {
  const params = useQueryParams()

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

  // --- Filter ---

  const filter = computed<AchievementFilter>({
    get: () => {
      const value = params.getChoice('filter', { choices: ACHIEVEMENT_FILTERS, fallback: 'all' })
      // Needs a chosen player with known unlocks
      return value === 'open' && selectedUnlocks.value === null ? 'all' : value
    },
    set: (value) => { params.set({ filter: value === 'all' ? undefined : value }) },
  })

  function passes({ achievement: { api_name: apiName } }: Item): boolean {
    switch (filter.value) {
      case 'all':
        return true
      case 'open':
        return !hasUnlocked(selectedUnlocks.value, apiName)
      case 'nobody':
        return haveOf(apiName).length === 0
      case 'everyone':
        return everyoneHas(apiName)
    }
  }

  // --- Search in the names ---

  const search = ref('')
  watch(appId, () => (search.value = ''))
  const { hits } = useFuzzySearch(() => items.value.flatMap((entry) => entry.items), ['name'], search)
  const hitSet = computed(() => (hits.value ? new Set(hits.value.map((hit) => hit.item)) : null))
  const searching = computed(() => hitSet.value !== null)

  // --- Sorting ---

  const sorting = useUrlSorting<AchievementSortKey>({
    keys: ACHIEVEMENT_SORT_KEYS,
    initialKey: 'steam',
    initialDirection: 1,
    // Steam's order and names from the start, the percentage most common first
    firstDirection: (key) => (key === 'percent' ? -1 : 1),
  })

  function sortValue(item: Item, key: AchievementSortKey): SortValue {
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

  /** All sets in Steam's order, also those without a matching achievement */
  const filteredSets = computed<FilteredSet[]>(() =>
    items.value.map(({ set, items: all }) => ({
      set,
      matching: all.filter((item) => (hitSet.value === null || hitSet.value.has(item)) && passes(item)).sort(compare),
    })),
  )

  return { filter, search, searching, sorting, filteredSets }
}
