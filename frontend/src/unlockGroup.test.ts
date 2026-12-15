import { expect, test } from 'vitest'

import type { FeedAchievement, UnlockGroup } from '@/api/types'
import { withGame } from '@/unlockGroup'

const ACHIEVEMENT: FeedAchievement = {
  api_name: 'WIN',
  name: 'Gewonnen',
  description: null,
  hidden: false,
  icon_url: 'win.jpg',
  icon_gray_url: 'win_gray.jpg',
  global_percent: 12.5,
  achievement_set: null,
  unlocked_at: '2026-12-07T10:00:00Z',
}

test('an achievement of a group gets the group\'s game', () => {
  const group: UnlockGroup = {
    app_id: 620,
    game_name: 'Portal 2',
    header_url: 'portal.jpg',
    day: '2026-12-07',
    count: 1,
    rarest_percent: 12.5,
    first_unlocked_at: ACHIEVEMENT.unlocked_at,
    last_unlocked_at: ACHIEVEMENT.unlocked_at,
    achievements: [ACHIEVEMENT],
  }
  expect(withGame(group, ACHIEVEMENT)).toEqual({ ...ACHIEVEMENT, app_id: 620, game_name: 'Portal 2', header_url: 'portal.jpg' })
})
