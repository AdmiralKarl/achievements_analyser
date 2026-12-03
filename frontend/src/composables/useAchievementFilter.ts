import { computed, ref, watch, type Ref } from 'vue'

import type { GameAchievement, GameAchievementSet, GameHead, GameOwner, ListedAchievement } from '@/api/types'
import type { Unlocker } from '@/components/AchievementOwners.vue'
import type { CompareMode } from '@/composables/useGamePage'
import { useFuzzySearch } from '@/composables/useFuzzySearch'
import { useQueryParams } from '@/composables/useQueryParams'
import type { SortValue } from '@/composables/useSorting'
import { useUrlSorting } from '@/composables/useUrlSorting'
import { hasUnlocked } from '@/unlocks'

/**
 * "open": the chosen player lacks it. The others are about who of us has it, of those who started the game: nobody,
 * everyone, exactly one, or of two players only the one with this id.
 */
export type AchievementFilter = 'all' | 'open' | 'nobody' | 'everyone' | 'one' | `only-${number}`

export interface FilterOption {
  key: AchievementFilter
  /** Whom "only-7" is about; null for the others */
  name: string | null
  /** How many achievements pass it, whatever is searched; null without a group and for "open" */
  count: number | null
}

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
  started: Readonly<Ref<GameOwner[]>>
  compareMode: Readonly<Ref<CompareMode>>
  selectedUnlocks: Readonly<Ref<GameOwner['unlocks']>>
}

/** Filter, search and sorting of a game's achievements on its page. Filter and sorting are kept in the URL. */
export function useAchievementFilter(
  appId: Readonly<Ref<number>>,
  { head, sets, haveOf, everyoneHas, started, compareMode, selectedUnlocks }: FilteredPage,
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

  function passes(filterKey: AchievementFilter, apiName: string): boolean {
    switch (filterKey) {
      case 'all':
        return true
      case 'open':
        return !hasUnlocked(selectedUnlocks.value, apiName)
      case 'nobody':
        return haveOf(apiName).length === 0
      case 'everyone':
        return everyoneHas(apiName)
      case 'one':
        return haveOf(apiName).length === 1
      default: {
        const have = haveOf(apiName)
        return have.length === 1 && filterKey === `only-${have[0]?.owner.account_id}`
      }
    }
  }

  const filterOptions = computed<FilterOption[]>(() => {
    const plain = (key: AchievementFilter): FilterOption => ({ key, name: null, count: null })
    if (compareMode.value === 'none') return (['all', 'open', 'nobody', 'everyone'] as const).map(plain)
    const single =
      compareMode.value === 'pair'
        ? started.value.map<FilterOption>((owner) => ({ key: `only-${owner.account_id}`, name: owner.name, count: null }))
        : [plain('one')]
    const names = (sets.value ?? []).flatMap((set) => set.achievements.map((achievement) => achievement.api_name))
    const counted = [plain('all'), ...single, plain('everyone'), plain('nobody')].map((option) => ({
      ...option,
      count: names.filter((apiName) => passes(option.key, apiName)).length,
    }))
    return [...counted, plain('open')]
  })

  const filter = computed<AchievementFilter>({
    get: () => {
      const value = params.getChoice('filter', { choices: filterOptions.value.map((option) => option.key), fallback: 'all' })
      // Needs a chosen player with known unlocks
      return value === 'open' && selectedUnlocks.value === null ? 'all' : value
    },
    set: (value) => { params.set({ filter: value === 'all' ? undefined : value }) },
  })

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
  const filteredSets = computed<FilteredSet[]>(() => {
    const key = filter.value
    return items.value.map(({ set, items: all }) => ({
      set,
      matching: all.filter((item) => (hitSet.value === null || hitSet.value.has(item)) && passes(key, item.achievement.api_name)).sort(compare),
    }))
  })

  return { filter, filterOptions, search, searching, sorting, filteredSets }
}
