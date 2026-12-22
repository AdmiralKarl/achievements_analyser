import { expect, test } from 'vitest'

import type { QueueSync } from '@/api/types'
import { ENDED_FILTERS, FAILED_GAMES_SHOWN, hasProblem, matchesEndedFilter, shownFailedGames, someSyncEnded, syncEta, syncName, syncProgress, syncResult, syncSteps } from '@/queueSync'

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
  [{ kind: 'all_games' as const, external_id: null }, null],
  [{ kind: 'percentages' as const, external_id: null }, null],
])('%j is about %s', (fields, name) => {
  expect(syncName({ ...SYNC, ...fields })).toBe(name)
})

const MINUTE = 60_000
const START = Date.parse('2026-12-13T10:00:00Z')

test('progress over the weighted steps, 0 before the plan', () => {
  expect(syncProgress({ ...SYNC, planned: 0 })).toBe(0)
  // 2 of 3 imports (8 of 12) and none of 4 links: 8 of 16
  expect(syncProgress({ ...SYNC, planned: 4, planned_imports: 3, imports_done: 2, planned_links: 4 })).toBe(50)
  expect(syncProgress({ ...SYNC, planned: 4, planned_imports: 3, imports_done: 3, planned_links: 4, links_done: 4 })).toBe(100)
  // Counted twice after a worker died: never above 100
  expect(syncProgress({ ...SYNC, planned: 1, planned_imports: 1, imports_done: 2 })).toBe(100)
})

test('an import of all games has a progress and an end without links', () => {
  const sync = { ...SYNC, kind: 'all_games' as const, planned: 200, planned_imports: 200, imports_done: 50, started_at: '2026-12-13T10:00:00+00:00' }

  expect(syncProgress(sync)).toBe(25)
  expect(syncEta(sync, START + 5 * MINUTE)).toEqual({ kind: 'at', endsAt: START + 20 * MINUTE, minutesLeft: 15 })
})

test('the two steps, each full if there is nothing to do', () => {
  const steps = syncSteps({ ...SYNC, planned: 229, planned_imports: 0, planned_links: 229, links_done: 87 })

  expect(steps).toEqual({ imports: { done: 0, planned: 0, percent: 100 }, links: { done: 87, planned: 229, percent: 37 } })
  expect(syncSteps({ ...SYNC, planned: 5, planned_imports: 5, imports_done: 5 }).links.percent).toBe(100)
})

const STARTED = '2026-12-13T10:00:00Z'

test.each([
  [{ planned: 0 }, { kind: 'planning' }],
  [{ planned: 1, planned_imports: 1 }, { kind: 'soon' }],
  [{ planned: 50, planned_imports: 50, imports_done: 50, planned_links: 0 }, { kind: 'soon' }],
  [{ planned: 50, planned_imports: 50, imports_done: 9 }, { kind: 'computing' }],
  [{ planned: 50, planned_imports: 50, imports_done: 10, started_at: null }, { kind: 'computing' }],
])('%j: %j', (fields, eta) => {
  expect(syncEta({ ...SYNC, started_at: STARTED, ...fields }, START + 20 * MINUTE)).toEqual(eta)
})

test('the end from the time per weighted step since the start', () => {
  // 10 imports in 20 minutes: 40 steps, half a minute each; 10 imports and 40 links left: 80 steps, 40 minutes
  const sync = { ...SYNC, planned: 40, planned_imports: 20, imports_done: 10, planned_links: 40, started_at: STARTED }

  expect(syncEta(sync, START + 20 * MINUTE)).toEqual({ kind: 'at', endsAt: START + 60 * MINUTE, minutesLeft: 40 })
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

test.each([
  [{}, ['all']],
  [{ failed: 1 }, ['all', 'problems']],
  [{ kind: 'percentages' as const }, ['percentages']],
  [{ kind: 'percentages' as const, failed: 1 }, ['problems', 'percentages']],
])('an ended sync with %j is listed under %j', (fields, filters) => {
  const sync = { ...SYNC, status: 'finished' as const, ...fields }

  expect(ENDED_FILTERS.filter((filter) => matchesEndedFilter(sync, filter))).toEqual(filters)
})
