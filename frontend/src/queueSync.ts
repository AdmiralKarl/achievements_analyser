import type { ActiveSyncs, QueueSync } from '@/api/types'

/**
 * Whom or what a sync is about: the account's name, the name it is added under, the profile as entered, or the game.
 * null for a game without a name in the database; the page shows its app id then.
 */
export function syncName(sync: QueueSync): string | null {
  if (sync.kind === 'game') return sync.game_name
  return sync.account?.name ?? sync.new_account_name ?? sync.external_id
}

/** An end is only guessed from this many done games on; before, the first (often slow) games would mislead */
export const MIN_DONE_FOR_ETA = 10

/** Whole percent of the planned games done; 0 while nothing is planned */
export function syncProgress(sync: QueueSync): number {
  return sync.planned > 0 ? Math.floor((sync.done / sync.planned) * 100) : 0
}

export type SyncEta =
  | { kind: 'planning' }
  | { kind: 'soon' }
  | { kind: 'computing' }
  | { kind: 'at'; endsAt: number; minutesLeft: number }

/**
 * When a running account sync is about done: time since its start ÷ done games × open games. `now` in milliseconds.
 * "planning" while no game is planned yet, "soon" for one planned game, "computing" before MIN_DONE_FOR_ETA games are done.
 */
export function syncEta(sync: QueueSync, now: number): SyncEta {
  if (sync.planned === 0) return { kind: 'planning' }
  if (sync.planned === 1 || sync.done >= sync.planned) return { kind: 'soon' }
  if (sync.done < MIN_DONE_FOR_ETA || sync.started_at === null) return { kind: 'computing' }
  const left = ((now - new Date(sync.started_at).getTime()) / sync.done) * (sync.planned - sync.done)
  return { kind: 'at', endsAt: now + left, minutesLeft: Math.max(1, Math.round(left / 60_000)) }
}

/** A sync running or waiting in `before` is gone from `after`: it ended in between, maybe without being seen running */
export function someSyncEnded(before: ActiveSyncs, after: ActiveSyncs): boolean {
  const still = new Set([...after.running, ...after.waiting].map((sync) => sync.sync_id))
  return [...before.running, ...before.waiting].some((sync) => !still.has(sync.sync_id))
}

/** Failed games listed before the link to all of them */
export const FAILED_GAMES_SHOWN = 10

export function shownFailedGames(sync: QueueSync, all: boolean): QueueSync['failed_games'] {
  return all ? sync.failed_games : sync.failed_games.slice(0, FAILED_GAMES_SHOWN)
}

/** How an ended sync went, from worst to best: the order of the column "result" */
export const SYNC_RESULTS = ['failed', 'aborted', 'gamesFailed', 'cancelled', 'finished'] as const
export type SyncResult = (typeof SYNC_RESULTS)[number]

export function syncResult(sync: QueueSync): SyncResult {
  if (sync.status === 'failed' || sync.status === 'aborted' || sync.status === 'cancelled') return sync.status
  return sync.failed > 0 ? 'gamesFailed' : 'finished'
}

/** Something went wrong: the sync itself failed, or some of its games */
export function hasProblem(sync: QueueSync): boolean {
  const result = syncResult(sync)
  return result === 'failed' || result === 'aborted' || result === 'gamesFailed'
}
