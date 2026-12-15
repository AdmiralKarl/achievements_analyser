import { computed, type Ref } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

import type { AccountInfo, AccountOverview, UnlockedAchievementName } from '@/api/types'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const HEAD = ['averageCompletion', 'averageAll', 'achievements', 'share'] as const
const MORE = ['lastUnlock', 'perfectGames', 'rarest', 'averageRarity'] as const
type TileKey = (typeof HEAD | typeof MORE)[number]

/** One key figure of a profile, for StatCard; texts under player.tiles.<key> */
export interface ProfileTile {
  key: TileKey
  value: string
  info: string
  sub: string | null
  /** The achievement the sub line names: icon in front, link to its game in this player's view */
  linked: UnlockedAchievementName | null
  /** Where the value leads, and the sub line too if it names no achievement */
  to?: RouteLocationRaw
}

const DASH = '–'

/**
 * The key figures of a profile in two rows (decided 2026-12-02, Nachbesserungen vor T9):
 * - `head`: the four that matter most, in the head of every sub-page: Ø completion as Steam, Ø completion over all
 *   games, unlocked achievements and their share of all achievements.
 * - `more`: nice to know, on the sub-page "Overview": last unlock (is the account active?), perfect games, rarest
 *   unlock, Ø rarity.
 * Only games with fetched unlocks count (CONVENTIONS.md §12). An account whose data is not shown, or one where nothing is known yet,
 * gets dashes: "0 achievements" would claim more than we know.
 */
export function useProfileTiles(account: Ref<AccountInfo | null>, overview: Ref<AccountOverview | null>) {
  const { t } = useI18n()
  const { formatNumber, formatShare, formatSteamPercent } = useNumberFormat()
  const { formatRelative } = useDateFormat()

  const percent = (value: number | null) => (value === null ? DASH : formatShare(value / 100))
  const notShown = computed(() => account.value !== null && !account.value.data_shown)

  /** null: show dashes */
  const known = computed(() => {
    const data = overview.value
    if (notShown.value || !data?.games || !data.completion || !data.achievements) return null
    // Nothing fetched yet (e.g. all hidden)
    if (data.games.with_achievements > 0 && data.games.counted === 0) return null
    return { ...data, games: data.games, completion: data.completion, achievements: data.achievements }
  })

  function dashes(keys: readonly TileKey[]): ProfileTile[] {
    return keys.map((key) => ({
      key,
      value: DASH,
      info: notShown.value ? t('player.tiles.unavailableNotShown') : t(`player.tiles.${key}.info`),
      sub: null,
      linked: null,
    }))
  }

  /** "Achievement · Game" */
  function unlockedText(achievement: UnlockedAchievementName): string {
    const game = achievement.game_name ?? t('player.unnamedGame', { appId: achievement.app_id })
    return `${achievement.name ?? achievement.api_name} · ${game}`
  }

  const head = computed<ProfileTile[]>(() => {
    const data = known.value
    if (!data) return dashes(HEAD)
    const { completion, achievements, games } = data
    return [
      {
        key: 'averageCompletion',
        value: percent(completion.average),
        info: t('player.tiles.averageCompletion.info'),
        sub: t('player.tiles.averageCompletion.sub', { count: formatNumber(completion.started_games) }, completion.started_games),
        linked: null,
      },
      {
        key: 'averageAll',
        value: percent(completion.average_all),
        info: t('player.tiles.averageAll.info'),
        sub: t('player.tiles.averageAll.sub', { count: formatNumber(games.counted) }, games.counted),
        linked: null,
      },
      {
        key: 'achievements',
        value: formatNumber(achievements.unlocked),
        info: t('player.tiles.achievements.info'),
        sub: t('player.tiles.achievements.sub', { total: formatNumber(achievements.total) }),
        linked: null,
      },
      {
        key: 'share',
        value: achievements.total ? formatShare(achievements.unlocked / achievements.total) : DASH,
        info: t('player.tiles.share.info'),
        sub: null,
        linked: null,
      },
    ]
  })

  const more = computed<ProfileTile[]>(() => {
    const data = known.value
    if (!data) return dashes(MORE)
    const { rarest, last_unlock: last } = data
    // Several unlocks in the same second: the rarest is named, the others counted (LastUnlock in api_dto/account_stats_dto.py)
    const others = last && last.count > 1 ? ` ${t('player.tiles.lastUnlock.more', { count: formatNumber(last.count - 1) })}` : ''
    return [
      {
        key: 'lastUnlock',
        value: last ? formatRelative(last.unlocked_at) : DASH,
        info: t('player.tiles.lastUnlock.info'),
        sub: last ? `${unlockedText(last.achievement)}${others}` : null,
        linked: last?.achievement ?? null,
      },
      {
        key: 'perfectGames',
        value: formatNumber(data.perfect_games ?? 0),
        info: t('player.tiles.perfectGames.info'),
        sub: t('player.tiles.perfectGames.sub', { count: formatNumber(data.games.counted) }, data.games.counted),
        linked: null,
      },
      {
        key: 'rarest',
        value: rarest ? formatSteamPercent(rarest.global_percent) : DASH,
        info: t('player.tiles.rarest.info'),
        sub: !rarest ? null : rarest.achievement ? unlockedText(rarest.achievement) : t('player.tiles.rarest.ties', { count: formatNumber(rarest.count) }),
        linked: rarest?.achievement ?? null,
        to: rarest && account.value ? { name: 'player-rarest', params: { id: account.value.account_id } } : undefined,
      },
      {
        key: 'averageRarity',
        value: percent(data.average_rarity),
        info: t('player.tiles.averageRarity.info'),
        sub: data.average_rarity === null ? null : t('player.tiles.averageRarity.sub'),
        linked: null,
      },
    ]
  })

  return { head, more }
}
