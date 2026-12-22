import type { ActiveSyncs, QueueSync } from '@/api/types'

/** Where the texts of a sync without an account or a game are, below `queue`; null for the others */
export function untargetedTexts(sync: QueueSync): 'allGames' | 'percentages' | null {
  if (sync.kind === 'all_games') return 'allGames'
  return sync.kind === 'percentages' ? 'percentages' : null
}

/**
 * Whom or what a sync is about: the account's name, the name it is added under, the profile as entered, or the game.
 * null for a sync without a target and for a game without a name in the database; useSyncName has a text for them.
 */
export function syncName(sync: QueueSync): string | null {
  if (untargetedTexts(sync) !== null) return null
  if (sync.kind === 'game') return sync.game_name
  return sync.account?.name ?? sync.new_account_name ?? sync.external_id
}

/** Steam calls of a step: a full import makes about 4 (achievements and store data per language), a link 1 */
export const IMPORT_WEIGHT = 4
export const LINK_WEIGHT = 1

/** An end is only guessed from this many done steps on; before, the first (often slow) ones would mislead */
export const MIN_STEPS_FOR_ETA = 10

/** The work of a sync in Steam calls: imports and links, weighted */
function work(sync: QueueSync): { done: number; planned: number } {
  return {
    done: sync.imports_done * IMPORT_WEIGHT + sync.links_done * LINK_WEIGHT,
    planned: sync.planned_imports * IMPORT_WEIGHT + sync.planned_links * LINK_WEIGHT,
  }
}

/** Whole percent of the weighted work done; 0 while nothing is planned */
export function syncProgress(sync: QueueSync): number {
  const { done, planned } = work(sync)
  return planned > 0 ? Math.min(100, Math.floor((done / planned) * 100)) : 0
}

export interface SyncStep {
  done: number
  planned: number
  /** Whole percent; 100 if there is nothing to do */
  percent: number
}

function step(done: number, planned: number): SyncStep {
  return { done, planned, percent: planned > 0 ? Math.min(100, Math.floor((done / planned) * 100)) : 100 }
}

/** The two bars of a running account sync: fetching the game data, then recording the achievements */
export function syncSteps(sync: QueueSync): { imports: SyncStep; links: SyncStep } {
  return { imports: step(sync.imports_done, sync.planned_imports), links: step(sync.links_done, sync.planned_links) }
}

export type SyncEta =
  | { kind: 'planning' }
  | { kind: 'soon' }
  | { kind: 'computing' }
  | { kind: 'at'; endsAt: number; minutesLeft: number }

/**
 * When a running account sync is about done: time since its start ÷ done work × open work, in weighted steps,
 * because the imports run first and take longer. `now` in milliseconds.
 * "planning" while no game is planned yet, "soon" for one planned game or no open work, "computing" before
 * MIN_STEPS_FOR_ETA steps are done.
 */
export function syncEta(sync: QueueSync, now: number): SyncEta {
  if (sync.planned === 0) return { kind: 'planning' }
  const { done, planned } = work(sync)
  if (sync.planned === 1 || done >= planned) return { kind: 'soon' }
  if (sync.imports_done + sync.links_done < MIN_STEPS_FOR_ETA || sync.started_at === null) return { kind: 'computing' }
  const left = ((now - new Date(sync.started_at).getTime()) / done) * (planned - done)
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

export const ENDED_FILTERS = ['all', 'problems', 'percentages'] as const
export type EndedFilter = (typeof ENDED_FILTERS)[number]

/** "all" leaves out the runs that fetch percentages: there are many, and they would hide the other syncs */
export function matchesEndedFilter(sync: QueueSync, filter: EndedFilter): boolean {
  if (filter === 'problems') return hasProblem(sync)
  return (sync.kind === 'percentages') === (filter === 'percentages')
}
