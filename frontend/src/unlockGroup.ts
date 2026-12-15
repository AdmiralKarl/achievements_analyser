import type { FeedAchievement, ListedAchievement, UnlockGroup } from '@/api/types'

/** An achievement of the group with the group's game, as a row of a list shows it */
export const withGame = (group: UnlockGroup, achievement: FeedAchievement): ListedAchievement & { unlocked_at: string } => ({
  ...achievement,
  app_id: group.app_id,
  game_name: group.game_name,
  header_url: group.header_url,
})
