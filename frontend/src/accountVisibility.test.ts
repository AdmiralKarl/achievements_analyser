import { expect, test } from 'vitest'

import { showsAchievements, shownToAdminOnly } from '@/accountVisibility'
import type { AccountVisibility } from '@/api/types'

test.each<[AccountVisibility, boolean, boolean, boolean]>([
  ['public', true, true, false],
  ['profile_private', false, false, false],
  ['game_details_hidden', false, false, false],
  ['unknown', false, false, false],
  ['profile_private', true, false, true],
  ['game_details_hidden', true, false, true],
  ['unknown', true, false, true],
])('%s, data shown %s: in lists %s, admin only %s', (visibility, dataShown, inLists, adminOnly) => {
  const account = { visibility, data_shown: dataShown }
  expect([showsAchievements(account), shownToAdminOnly(account)]).toEqual([inLists, adminOnly])
})
