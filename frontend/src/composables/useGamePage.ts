import { computed, watch, type Ref } from 'vue'

import type { AccountDetail, GameAchievementSet, GameHead, GameOwner } from '@/api/types'
import type { Unlocker } from '@/components/AchievementOwners.vue'
import type { OwnerProgress } from '@/components/GameOwnersTable.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useQueryParams } from '@/composables/useQueryParams'
import { languageOf, useI18n } from '@/i18n'

// One shared empty list: a new [] per render would count as a changed prop and update the row
const NOBODY: Unlocker[] = []

/** What the page of a game (GameView) shows: the game, its achievements, our players in it and the chosen one (?account=) */
export function useGamePage(appId: Readonly<Ref<number>>) {
  const { locale } = useI18n()
  const params = useQueryParams()

  // --- The game: names and texts come in the chosen language ---

  const path = computed(() => `/api/games/${appId.value}`)
  const language = computed(() => `lang=${encodeURIComponent(languageOf(locale.value))}`)
  const { data: head, error: headError } = useAnswer<GameHead>(() => `${path.value}?${language.value}`)
  const { data: sets, error: setsError } = useAnswer<GameAchievementSet[]>(() => `${path.value}/achievements?${language.value}`)
  const { data: owners, error: ownersError } = useAnswer<GameOwner[]>(() => `${path.value}/accounts`)
  watch(appId, () => {
    head.value = null
    sets.value = null
    owners.value = null
  })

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
  /** Who of us has an achievement (AchievementOwners sorts them) */
  const haveOf = (apiName: string): Unlocker[] => unlockers.value.get(apiName) ?? NOBODY
  /** Whether everyone who started the game has it */
  const everyoneHas = (apiName: string): boolean => started.value.length > 0 && haveOf(apiName).length === started.value.length

  // --- The chosen player ---

  const selectedId = computed(() => params.getPositive('account') ?? null)
  const selectedOwner = computed(() => (owners.value ?? []).find((owner) => owner.account_id === selectedId.value) ?? null)
  /** null: nobody chosen, or their unlocks are unknown */
  const selectedUnlocks = computed(() => selectedOwner.value?.unlocks ?? null)

  /** A chosen account that does not own the game: its name comes from its profile */
  const other = useAnswer<AccountDetail>(() =>
    selectedId.value === null || owners.value === null || selectedOwner.value !== null ? null : `/api/accounts/${selectedId.value}`,
  )
  const otherAccount = computed(() => (other.data.value?.account_id === selectedId.value ? other.data.value : null))

  // That the chosen account does not exist is said where its name would be
  const error = computed(
    () => headError.value ?? setsError.value ?? ownersError.value ?? (other.notFound.value ? null : other.error.value),
  )

  return {
    head,
    sets,
    owners,
    error,
    ownerProgress,
    started,
    haveOf,
    everyoneHas,
    selectedId,
    selectedOwner,
    selectedUnlocks,
    otherAccount,
    otherMissing: other.notFound,
  }
}
