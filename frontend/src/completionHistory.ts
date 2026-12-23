/**
 * How the completion of an account or a group developed, computed from the counts per game the API sends
 * (CompletionHistory): the curve, how far it may be off and because of which games, and what changed when. No Vue and no
 * texts in here.
 *
 * All days are days in UTC ("2026-12-01"), so they can be compared as texts.
 */
import { bisector, descending, group, mean, sum, utcDay, utcMonday, utcMonth, utcYear } from 'd3'

import { dateOf, dayOf, type Day } from '@/activityCalendar'
import type { CompletionLine, GameSteps } from '@/api/types'

/** Both days belong to it */
export interface Period {
  from: Day
  to: Day
}

/** Holds until the day of the next one */
export interface HistoryPoint {
  day: Day
  /** The average over the started games, in percent */
  completion: number
  /** How many percentage points `completion` may be off at most */
  off: number
  /** Started by then */
  games: number
  /** Whether anything was unlocked or added; otherwise only `off` is different */
  changed: boolean
}

/** The counts of a game from a day on, and the completion they give (0 to 1): the one shown and its bounds */
interface GameStep {
  day: Day
  unlocked: number
  unlockedAtLeast: number
  achievements: number
  completion: number
  lowest: number
  highest: number
}

export interface HistoryLine {
  /** null for the group */
  accountId: number | null
  /** The earliest first; empty if no unlock has a time */
  points: HistoryPoint[]
  games: { appId: number; steps: GameStep[] }[]
}

/** Smaller differences show as 0.0 */
const SHOWN = 0.05

const daysBetween = (from: Day, to: Day): number => utcDay.count(dateOf(from), dateOf(to))

const byDay = bisector((entry: { day: Day }) => entry.day)
/** The last entry that is not after `day`, undefined before the first one */
const at = <T extends { day: Day }>(entries: readonly T[], day: Day): T | undefined => entries[byDay.right(entries, day) - 1]

// --- The curve ---

export function historyLine(line: CompletionLine): HistoryLine {
  const games = line.games.map((game) => ({ appId: game.app_id, steps: stepsOf(game) }))
  return { accountId: line.account_id, games, points: pointsOf(games) }
}

function stepsOf(game: GameSteps): GameStep[] {
  return game.days.map((day, index) => {
    const count = (counts: number[]) => counts[index] ?? 0
    const [unlocked, unlockedAtLeast, achievements] = [count(game.unlocked), count(game.unlocked_at_least), count(game.achievements)]
    return {
      day,
      unlocked,
      unlockedAtLeast,
      achievements,
      completion: unlocked / achievements,
      lowest: unlockedAtLeast / achievements,
      highest: count(game.unlocked_at_most) / count(game.achievements_at_least),
    }
  })
}

function pointsOf(games: HistoryLine['games']): HistoryPoint[] {
  const stepsByDay = group(
    games.flatMap(({ appId, steps }) => steps.map((step, index) => ({ appId, step, before: steps[index - 1] }))),
    ({ step }) => step.day,
  )
  const current = new Map<number, GameStep>()
  return [...stepsByDay.keys()].sort().map((day) => {
    const steps = stepsByDay.get(day) ?? []
    for (const { appId, step } of steps) current.set(appId, step)
    const average = (rate: (step: GameStep) => number) => 100 * (mean(current.values(), rate) ?? 0)
    const completion = average((step) => step.completion)
    return {
      day,
      completion,
      off: Math.max(completion - average((step) => step.lowest), average((step) => step.highest) - completion),
      games: current.size,
      changed: steps.some(({ step, before }) => step.unlocked !== before?.unlocked || step.achievements !== before.achievements),
    }
  })
}

/** What holds on that day; null before the first unlock */
export const pointAt = (points: readonly HistoryPoint[], day: Day): HistoryPoint | null => at(points, day) ?? null

/** What a change in the period is measured from; a line that begins later is measured from its first point */
export function startOf(points: readonly HistoryPoint[], { from }: Period): { day: Day; completion: number } | null {
  const point = at(points, from) ?? points[0]
  return point === undefined ? null : { day: point.day > from ? point.day : from, completion: point.completion }
}

/** The points to draw as steps: every one in the period, with what holds on its first and its last day */
export function pointsIn(points: readonly HistoryPoint[], { from, to }: Period): HistoryPoint[] {
  const before = at(points, from)
  const shown = points.filter(({ day }) => day > from && day <= to)
  if (before !== undefined) shown.unshift({ ...before, day: from })
  const last = shown.at(-1)
  if (last !== undefined && last.day < to) shown.push({ ...last, day: to })
  return shown
}

// --- How sure it is ---

export const isUncertain = (point: HistoryPoint, uncertainPoints: number): boolean => point.off > uncertainPoints

/** The line in pieces that are all certain enough or all uncertain. Each one begins with the last point of the one before. */
export function piecesIn(line: HistoryLine, period: Period, uncertainPoints: number): { uncertain: boolean; points: HistoryPoint[] }[] {
  const pieces: { uncertain: boolean; points: HistoryPoint[] }[] = []
  for (const point of pointsIn(line.points, period)) {
    const piece = pieces.at(-1)
    piece?.points.push(point)
    const uncertain = isUncertain(point, uncertainPoints)
    // A piece that would begin on the last day has no length
    if (piece === undefined || (piece.uncertain !== uncertain && point.day < period.to)) pieces.push({ uncertain, points: [point] })
  }
  return pieces
}

/** How much of a deviation comes from one game */
export interface GameShare {
  appId: number
  off: number
}

const largestFirst = (shares: Iterable<GameShare>): GameShare[] => [...shares].sort((a, b) => descending(a.off, b.off))

function sharesAt(line: HistoryLine, day: Day): GameShare[] {
  const started = line.games.flatMap(({ appId, steps }) => {
    const step = at(steps, day)
    return step === undefined ? [] : [{ appId, below: step.completion - step.lowest, above: step.highest - step.completion }]
  })
  // The side on which the line may be off further
  const side = sum(started, ({ below }) => below) >= sum(started, ({ above }) => above) ? 'below' : 'above'
  return started.map((game) => ({ appId: game.appId, off: (100 * game[side]) / started.length })).filter(({ off }) => off >= SHOWN)
}

/** The games because of which the line may be off on that day, the largest share first */
export const offSharesAt = (line: HistoryLine, day: Day): GameShare[] => largestFirst(sharesAt(line, day))

function addedUp(shares: Iterable<GameShare>): GameShare[] {
  const sums = new Map<number, number>()
  for (const { appId, off } of shares) sums.set(appId, (sums.get(appId) ?? 0) + off)
  return largestFirst([...sums].map(([appId, off]) => ({ appId, off })))
}

/**
 * The games because of which the lines are uncertain in the period, the largest share first, weighted by how long it
 * lasted. null if no piece of a line is uncertain.
 */
export function uncertainShares(lines: readonly HistoryLine[], period: Period, uncertainPoints: number): GameShare[] | null {
  const pieces = lines.flatMap((line) => piecesIn(line, period, uncertainPoints).map((piece) => ({ ...piece, line })))
  const uncertain = pieces.filter((piece) => piece.uncertain)
  if (!uncertain.length) return null
  return addedUp(
    uncertain.flatMap(({ line, points }) =>
      points.slice(0, -1).flatMap((point, index) => {
        const days = daysBetween(point.day, points[index + 1]?.day ?? point.day)
        return sharesAt(line, point.day).map(({ appId, off }) => ({ appId, off: off * days }))
      }),
    ),
  )
}

/** The same for single days, the rows of the table */
export function uncertainSharesOn(lines: readonly HistoryLine[], days: readonly Day[], uncertainPoints: number): GameShare[] | null {
  const uncertain = lines.flatMap((line) =>
    days.flatMap((day) => {
      const point = at(line.points, day)
      return point !== undefined && isUncertain(point, uncertainPoints) ? [{ line, day }] : []
    }),
  )
  return uncertain.length ? addedUp(uncertain.flatMap(({ line, day }) => sharesAt(line, day))) : null
}

/** How to put a deviation down to games: at most two are named */
export interface OffReason {
  /** only: no other game matters; mainly: they make up at least half; spread: they do not, there are many */
  kind: 'only' | 'mainly' | 'spread'
  appIds: number[]
  /** All games with a share */
  games: number
}

/** `shares`: the largest first; null without any */
export function reasonOf(shares: readonly GameShare[]): OffReason | null {
  if (!shares.length) return null
  const named = shares.slice(0, 2)
  const off = (some: readonly GameShare[]) => sum(some, (share) => share.off)
  const kind = shares.length === named.length ? 'only' : off(named) >= off(shares) / 2 ? 'mainly' : 'spread'
  return { kind, appIds: named.map(({ appId }) => appId), games: shares.length }
}

// --- What changed ---

/** What happened in a game on one day */
export interface GameChange {
  appId: number
  /** The first unlock: from here on the game counts */
  started: boolean
  unlocked: number
  /** How many of `unlocked` have no time, so they need not have been on this day */
  undated: number
  /** Achievements that came with an update or a DLC */
  added: number
}

export function changesOn(line: HistoryLine, day: Day): GameChange[] {
  return line.games.flatMap(({ appId, steps }) => {
    const index = steps.findIndex((step) => step.day === day)
    const [step, before] = [steps[index], steps[index - 1]]
    if (step === undefined) return []
    const unlocked = step.unlocked - (before?.unlocked ?? 0)
    // An unlock with a time is certain on its day
    const undated = Math.max(0, unlocked - (step.unlockedAtLeast - (before?.unlockedAtLeast ?? 0)))
    const added = before === undefined ? 0 : step.achievements - before.achievements
    return unlocked || added ? [{ appId, started: before === undefined, unlocked, undated, added }] : []
  })
}

export interface Jump {
  day: Day
  /** In percentage points */
  change: number
}

/** The days in the period on which the completion changed most, up or down; the beginning of the line is none */
export function largestJumps(points: readonly HistoryPoint[], { from, to }: Period, count: number): Jump[] {
  return points
    .slice(1)
    .map(({ day, completion }, index) => ({ day, change: completion - (points[index]?.completion ?? completion) }))
    .filter(({ day, change }) => day > from && day <= to && Math.abs(change) >= SHOWN)
    .sort((a, b) => descending(Math.abs(a.change), Math.abs(b.change)))
    .slice(0, count)
}

// --- The table ---

/** From more days than this on, the table has a row per year, or per month */
const YEARLY_FROM = 1100
const MONTHLY_FROM = 120

/** The rows, the newest first: the two ends of the period and between them every beginning of a year, month or week */
export function tableDays({ from, to }: Period): Day[] {
  const length = daysBetween(from, to)
  const unit = length > YEARLY_FROM ? utcYear : length > MONTHLY_FROM ? utcMonth : utcMonday
  const between = unit.range(dateOf(from), dateOf(to)).map(dayOf)
  return [...new Set([from, ...between, to])].reverse()
}
