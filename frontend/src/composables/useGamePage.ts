import { computed, watch, type Ref } from 'vue'

import { showsAchievements } from '@/accountVisibility'
import type { AccountInfo, GameAchievementSet, GameHead, GameOwner } from '@/api/types'
import type { Unlocker } from '@/components/AchievementOwners.vue'
import type { OwnerProgress } from '@/components/GameOwnersTable.vue'
import { useAnswer } from '@/composables/useAnswer'
import type { ChosenGroup } from '@/composables/useChosenGroup'
import { useQueryParams } from '@/composables/useQueryParams'
import { filteredApiPath } from '@/groupChoice'
import type { TogetherProgress } from '@/groupGames'
import { languageOf, useI18n } from '@/i18n'

// One shared empty list: a new [] per render would count as a changed prop and update the row
const NOBODY: Unlocker[] = []

/**
 * Whose achievements the page compares: no group is chosen; a group; or a group of two players who both started the
 * game, where every achievement is had by one, the other, both or nobody.
 */
export type CompareMode = 'none' | 'group' | 'pair'

/** Why the chosen account is not among the owners of the game */
export type NoOwnerReason = 'private' | 'notInGroup' | 'hidden' | 'notOwned'

/**
 * What the page of a game (GameView) shows: the game, its achievements, our players in it and the chosen one (?account=).
 * With a chosen group only its members are "our players" (T12).
 */
export function useGamePage(appId: Readonly<Ref<number>>, chosen: ChosenGroup) {
  const { locale } = useI18n()
  const params = useQueryParams()

  // --- The game: names and texts come in the chosen language ---

  const path = computed(() => `/api/games/${appId.value}`)
  const language = computed(() => `lang=${encodeURIComponent(languageOf(locale.value))}`)
  const { data: head, error: headError } = useAnswer<GameHead>(() => `${path.value}?${language.value}`)
  const { data: sets, error: setsError } = useAnswer<GameAchievementSet[]>(() => `${path.value}/achievements?${language.value}`)
  const ownersPath = computed(() => filteredApiPath(`${path.value}/accounts`, chosen.choice.value))
  const { data: owners, error: ownersError } = useAnswer<GameOwner[]>(ownersPath)
  watch(appId, () => {
    head.value = null
    sets.value = null
  })
  watch(ownersPath, () => (owners.value = null))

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
  const started = computed<GameOwner[]>(() => ownerProgress.value.filter((entry) => (entry.unlocked ?? 0) > 0).map((entry) => entry.owner))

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

  // --- The chosen group ---

  const countedMembers = computed(() => (chosen.group.value?.members ?? []).filter((member) => member.left_out === null))
  const compareMode = computed<CompareMode>(() => {
    if (chosen.choice.value === null) return 'none'
    return countedMembers.value.length === 2 && started.value.length === 2 ? 'pair' : 'group'
  })
  /** What its members reached together; null without a group, or if none of them started the game */
  const together = computed<TogetherProgress | null>(() => {
    const total = head.value?.achievements.total ?? 0
    if (compareMode.value === 'none' || started.value.length === 0 || total === 0) return null
    const unlocked = unlockers.value.size
    const best = Math.max(...ownerProgress.value.map((entry) => entry.unlocked ?? 0))
    return {
      unlocked,
      progress: { joint: unlocked / total, best: best / total },
      playtimeMinutes: started.value.reduce((sum, owner) => sum + owner.playtime_minutes, 0),
    }
  })
  /** Members who are in no row of the table: nobody is left out without a word */
  const membersWithout = computed(() => {
    const ids = new Set(started.value.map((owner) => owner.account_id))
    const ownerIds = new Set(owners.value?.map((owner) => owner.account_id))
    return {
      unlocks: countedMembers.value.filter(({ account_id: id }) => ownerIds.has(id) && !ids.has(id)),
      game: countedMembers.value.filter(({ account_id: id }) => !ownerIds.has(id)),
    }
  })

  // --- The chosen player ---

  const selectedId = computed(() => params.getPositive('account') ?? null)
  const selectedOwner = computed(() => (owners.value ?? []).find((owner) => owner.account_id === selectedId.value) ?? null)
  /** null: nobody chosen, or their unlocks are unknown */
  const selectedUnlocks = computed(() => selectedOwner.value?.unlocks ?? null)

  /** A chosen account that is not among the owners: its name comes from its profile */
  const other = useAnswer<AccountInfo>(() =>
    selectedId.value === null || owners.value === null || selectedOwner.value !== null ? null : `/api/accounts/${selectedId.value}`,
  )
  const otherAccount = computed(() => (other.data.value?.account_id === selectedId.value ? other.data.value : null))

  const noOwnerReason = computed<NoOwnerReason | null>(() => {
    const account = otherAccount.value
    if (account === null) return null
    if (account.visibility === 'profile_private') return 'private'
    if (chosen.choice.value === null) return 'notOwned'
    if (chosen.group.value === null) return null
    if (!chosen.includes(account.account_id)) return 'notInGroup'
    return showsAchievements(account) ? 'notOwned' : 'hidden'
  })

  // That the chosen account does not exist is said where its name would be, that the group does not exist by GroupBar
  const error = computed(
    () =>
      headError.value ??
      setsError.value ??
      (chosen.error.value === null ? ownersError.value : null) ??
      (other.notFound.value ? null : other.error.value),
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
    ownersPath,
    compareMode,
    together,
    membersWithout,
    selectedId,
    selectedOwner,
    selectedUnlocks,
    otherAccount,
    noOwnerReason,
    otherMissing: other.notFound,
  }
}
