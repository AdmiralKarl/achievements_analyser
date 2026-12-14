import { expect, test } from 'vitest'

import type { QueueSync } from '@/api/types'
import { FAILED_GAMES_SHOWN, hasProblem, shownFailedGames, someSyncEnded, syncEta, syncName, syncProgress, syncResult } from '@/queueSync'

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
  planned_imports: 0,
  imports_done: 0,
  planned_links: 0,
  links_done: 0,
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

const MINUTE = 60_000
const START = Date.parse('2026-12-13T10:00:00Z')

test('progress in whole percent, 0 before the plan', () => {
  expect(syncProgress({ ...SYNC, planned: 0 })).toBe(0)
  expect(syncProgress({ ...SYNC, planned: 3, done: 2 })).toBe(66)
  expect(syncProgress({ ...SYNC, planned: 3, done: 3 })).toBe(100)
})

test.each([
  [{ planned: 0, done: 0 }, { kind: 'planning' }],
  [{ planned: 1, done: 0 }, { kind: 'soon' }],
  [{ planned: 50, done: 50 }, { kind: 'soon' }],
  [{ planned: 50, done: 9 }, { kind: 'computing' }],
  [{ planned: 50, done: 10, started_at: null }, { kind: 'computing' }],
])('%j: %j', (fields, eta) => {
  expect(syncEta({ ...SYNC, started_at: '2026-12-13T10:00:00Z', ...fields }, START + 20 * MINUTE)).toEqual(eta)
})

test('the end from the time per done game since the start', () => {
  // 10 games in 20 minutes: 2 minutes each, 30 left
  const eta = syncEta({ ...SYNC, planned: 40, done: 10, started_at: '2026-12-13T10:00:00Z' }, START + 20 * MINUTE)

  expect(eta).toEqual({ kind: 'at', endsAt: START + 80 * MINUTE, minutesLeft: 60 })
})

test.each([
  [[1], [2, 3], [2], [3], true], // 1 ended, 2 started
  [[1], [2], [1], [2], false],
  [[], [2], [2], [], false], // the waiting one started
  [[], [2, 3], [], [3], true], // a single game ended without being seen running
  [[1], [], [], [], true],
  [[], [], [4], [], false],
])('running %j, waiting %j, then %j, %j', (running, waiting, runningAfter, waitingAfter, ended) => {
  const syncs = (ids: number[]) => ids.map((sync_id) => ({ ...SYNC, sync_id }))
  const before = { running: syncs(running), waiting: syncs(waiting) }
  const after = { running: syncs(runningAfter), waiting: syncs(waitingAfter) }

  expect(someSyncEnded(before, after)).toBe(ended)
})

test('the first failed games, or all of them', () => {
  const failed_games = Array.from({ length: FAILED_GAMES_SHOWN + 3 }, (_, i) => ({ app_id: i, name: null, reason: 'x' }))
  const sync = { ...SYNC, failed_games }

  expect(shownFailedGames(sync, false).map((game) => game.app_id)).toEqual(failed_games.slice(0, FAILED_GAMES_SHOWN).map((game) => game.app_id))
  expect(shownFailedGames(sync, true)).toHaveLength(FAILED_GAMES_SHOWN + 3)
})

test.each([
  [{ status: 'failed' as const }, 'failed', true],
  [{ status: 'aborted' as const }, 'aborted', true],
  [{ status: 'cancelled' as const, failed: 2 }, 'cancelled', false],
  [{ status: 'finished' as const, failed: 2 }, 'gamesFailed', true],
  [{ status: 'finished' as const }, 'finished', false],
])('%j ended as %s, a problem: %s', (fields, result, problem) => {
  expect(syncResult({ ...SYNC, ...fields })).toBe(result)
  expect(hasProblem({ ...SYNC, ...fields })).toBe(problem)
})
