import { expect, test } from 'vitest'

import type { QueueSync } from '@/api/types'
import { syncName } from '@/queueSync'

const SYNC: QueueSync = {
  sync_id: 1,
  kind: 'account',
  status: 'waiting',
  trigger: 'manual',
  requested_by: 'tomas',
  account: null,
  external_id: 'https://steamcommunity.com/id/klaus',
  new_account_name: null,
  app_id: null,
  game_name: null,
  created_at: '2026-12-13T10:00:00+00:00',
  started_at: null,
  finished_at: null,
  planned: 0,
  done: 0,
  imported: 0,
  updated: 0,
  linked: 0,
  skipped: 0,
  hidden: 0,
  failed: 0,
  error: null,
  failed_games: [],
}

test.each([
  [{ account: { account_id: 7, name: 'Gorgo', visibility: 'public' as const }, new_account_name: 'Klaus' }, 'Gorgo'],
  [{ new_account_name: 'Klaus' }, 'Klaus'],
  [{}, 'https://steamcommunity.com/id/klaus'],
  [{ kind: 'game' as const, app_id: 620, game_name: 'Portal 2' }, 'Portal 2'],
  [{ kind: 'game' as const, app_id: 620 }, null],
])('%j is about %s', (fields, name) => {
  expect(syncName({ ...SYNC, ...fields })).toBe(name)
})
