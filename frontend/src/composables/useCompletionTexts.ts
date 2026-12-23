import { computed } from 'vue'

import type { Day } from '@/activityCalendar'
import type { CompletionGame } from '@/api/types'
import { reasonOf, type GameChange, type GameShare } from '@/completionHistory'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

/** Why a completion may be off and what changed it, in words. `games` are those of the answer (CompletionHistory). */
export function useCompletionTexts(games: () => readonly CompletionGame[]) {
  const { t, locale } = useI18n()
  const { formatNumber } = useNumberFormat()

  const byId = computed(() => new Map(games().map((game) => [game.app_id, game])))
  const nameOf = (appId: number): string => byId.value.get(appId)?.name ?? t('player.unnamedGame', { appId })
  const listed = (names: readonly string[]): string => new Intl.ListFormat(locale.value, { type: 'conjunction' }).format(names)

  /** "vor allem wegen Portal 2 und Fez"; `shares`: the largest first, at least one */
  function reasonText(shares: readonly GameShare[]): string {
    const reason = reasonOf(shares)
    if (reason === null) return ''
    return t(`progress.reason.${reason.kind}`, { games: listed(reason.appIds.map(nameOf)), count: formatNumber(reason.games) }, reason.games)
  }

  /** "Portal 2: 3 freigeschaltet", one text per kind of change */
  function changeTexts({ appId, started, unlocked, undated, added }: GameChange, day: Day): string[] {
    const game = nameOf(appId)
    const texts: string[] = []
    if (started) texts.push(t('progress.change.started', { game }))
    if (added) {
      const sources = (byId.value.get(appId)?.added ?? []).filter((entry) => entry.day === day).map(({ name }) => name)
      const key = sources.length ? 'progress.change.addedWith' : 'progress.change.added'
      texts.push(t(key, { game, count: formatNumber(added), source: listed(sources) }, added))
    }
    if (unlocked) {
      const key = undated === 0 ? 'unlocked' : undated === unlocked ? 'unlockedUndated' : 'unlockedPartlyUndated'
      texts.push(t(`progress.change.${key}`, { game, count: formatNumber(unlocked), undated: formatNumber(undated) }))
    }
    return texts
  }

  return { nameOf, listed, reasonText, changeTexts }
}
