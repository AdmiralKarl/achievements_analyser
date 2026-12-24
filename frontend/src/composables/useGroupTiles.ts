import { computed } from 'vue'

import type { UnlockedAchievementName } from '@/api/types'
import { useDateFormat } from '@/composables/useDateFormat'
import { useGameName } from '@/composables/useGameName'
import type { GroupPageData } from '@/composables/useGroupPage'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

/** One key figure of a group */
export interface GroupTile {
  key: 'games' | 'sharedGames' | 'unlocked' | 'share' | 'averageCompletion' | 'lastUnlock' | 'perfect' | 'rarest' | 'averageAll'
  label: string
  value: string
  info: string
  sub: string | null
  /** The one `sub` names */
  achievement: UnlockedAchievementName | null
}

const DASH = '–'
/** More are only counted */
const MOST_NAMES = 2

/**
 * The key figures of a group in two rows, as in a profile (useProfileTiles) and with the same names where they measure
 * the same: `head` for every sub-page, `more` for the sub-page "Overview". Only the games of the group count.
 * Both are null while loading, or if fewer than two members count.
 */
export function useGroupTiles({ figures, countedMembers, isPair }: Pick<GroupPageData, 'figures' | 'countedMembers' | 'isPair'>) {
  const { t } = useI18n()
  const { formatNumber, formatShare, formatSteamPercent } = useNumberFormat()
  const { formatRelative } = useDateFormat()
  const gameName = useGameName()

  const percent = (value: number | null) => (value === null ? DASH : formatShare(value / 100))

  function who(accountIds: readonly number[]): string {
    if (accountIds.length > MOST_NAMES) return t('group.tiles.rarest.members', { count: formatNumber(accountIds.length) })
    const names = new Map(countedMembers.value.map((member) => [member.account_id, member.name]))
    return accountIds.flatMap((accountId) => names.get(accountId) ?? []).join(', ')
  }

  const line = (...parts: string[]): string => parts.filter(Boolean).join(' · ')
  const unlockLine = (accountIds: readonly number[], achievement: UnlockedAchievementName): string =>
    line(
      who(accountIds),
      achievement.name ?? achievement.api_name,
      gameName({ app_id: achievement.app_id, name: achievement.game_name, name_english: null }),
    )

  const head = computed<GroupTile[] | null>(() => {
    const data = figures.value
    if (!data?.games) return null
    const { games, achievements, completion } = data
    const gamesKey = isPair.value ? 'sharedGames' : 'games'
    return [
      {
        key: gamesKey,
        label: t(`group.tiles.${gamesKey}.label`),
        value: formatNumber(games.total),
        info: t(`group.tiles.${gamesKey}.info`),
        sub: t(`group.tiles.${gamesKey}.sub`),
        achievement: null,
      },
      {
        key: 'unlocked',
        label: t('group.tiles.unlocked.label'),
        value: formatNumber(achievements.unlocked),
        info: t('group.tiles.unlocked.info'),
        sub: t('group.tiles.unlocked.sub', { count: formatNumber(achievements.total) }, achievements.total),
        achievement: null,
      },
      {
        key: 'share',
        label: t('player.tiles.share.label'),
        value: achievements.total ? formatShare(achievements.unlocked / achievements.total) : DASH,
        info: t('group.tiles.share.info'),
        sub: t('group.tiles.share.sub'),
        achievement: null,
      },
      {
        key: 'averageCompletion',
        label: t('player.tiles.averageCompletion.label'),
        value: percent(completion.average),
        info: t('group.tiles.averageCompletion.info'),
        sub: t('player.tiles.averageCompletion.sub', { count: formatNumber(completion.started_games) }, completion.started_games),
        achievement: null,
      },
    ]
  })

  const more = computed<GroupTile[] | null>(() => {
    const data = figures.value
    if (!data?.games) return null
    const { games, completion, perfect_games: perfect, not_counted_games: notCounted, rarest, last_unlock: last } = data
    const counted = games.total - notCounted
    // Several unlocks in the same second: the rarest is named, the others counted
    const others = last && last.count > 1 ? ` ${t('player.tiles.lastUnlock.more', { count: formatNumber(last.count - 1) })}` : ''
    return [
      {
        key: 'lastUnlock',
        label: t('player.tiles.lastUnlock.label'),
        value: last ? formatRelative(last.unlocked_at) : DASH,
        info: t('group.tiles.lastUnlock.info'),
        sub: last ? `${unlockLine([last.account_id], last.achievement)}${others}` : null,
        achievement: last?.achievement ?? null,
      },
      {
        key: 'perfect',
        label: t('group.tiles.perfect.label'),
        value: formatNumber(perfect.total),
        info: t('group.tiles.perfect.info'),
        sub: perfect.only_together
          ? t('group.tiles.perfect.onlyTogether', { count: formatNumber(perfect.only_together) }, perfect.only_together)
          : t('group.tiles.perfect.sub'),
        achievement: null,
      },
      {
        key: 'rarest',
        label: t('player.tiles.rarest.label'),
        value: rarest ? formatSteamPercent(rarest.global_percent) : DASH,
        info: t('group.tiles.rarest.info'),
        sub: !rarest
          ? null
          : rarest.achievement
            ? unlockLine(rarest.account_ids, rarest.achievement)
            : line(who(rarest.account_ids), t('player.tiles.rarest.ties', { count: formatNumber(rarest.count) })),
        achievement: rarest?.achievement ?? null,
      },
      {
        key: 'averageAll',
        label: t('player.tiles.averageAll.label'),
        value: percent(completion.average_all),
        info: t('group.tiles.averageAll.info'),
        sub: t('player.tiles.averageAll.sub', { count: formatNumber(counted) }, counted),
        achievement: null,
      },
    ]
  })

  return { head, more }
}
