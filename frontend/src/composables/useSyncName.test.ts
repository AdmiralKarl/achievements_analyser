import { expect, test } from 'vitest'

import type { QueueSync } from '@/api/types'
import { useSyncName } from '@/composables/useSyncName'

const GAME = { kind: 'game', app_id: 620, game_name: 'Portal 2' } as QueueSync

test.each([
  [GAME, 'Portal 2'],
  [{ ...GAME, game_name: null }, 'App 620'],
  [{ ...GAME, kind: 'all_games' as const, app_id: null, game_name: null }, 'Import of all games'],
  [{ ...GAME, kind: 'percentages' as const, app_id: null, game_name: null }, 'Fetch of the percentages'],
])('%j is called %s', (sync, name) => {
  expect(useSyncName()(sync)).toBe(name)
})
