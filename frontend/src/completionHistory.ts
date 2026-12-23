/**
 * How the completion of an account or a group developed, computed from the counts per game the API sends
 * (CompletionHistory): the curve, how far it may be off and because of which games, and what changed when. No Vue and no
 * texts in here.
 *
 * All days are days in UTC ("2026-12-01"), so they can be compared as texts.
 */
import { bisectLeft, bisector, descending, group, max, mean, min, sum, utcDay, utcMonday, utcMonth, utcYear } from 'd3'

import { dateOf, dayOf, isDay, type Day } from '@/activityCalendar'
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

/** A line as a chart or table shows it */
export interface ShownLine extends HistoryLine {
  name: string
  /** For CSS */
  color: string
  /** What its values are measured from: 0 for the completion itself, for changes that at the beginning of the period */
  base: number
}

/** Smaller differences show as 0.0 */
const SHOWN = 0.05

const daysBetween = (from: Day, to: Day): number => utcDay.count(dateOf(from), dateOf(to))
const daysBefore = (day: Day, days: number): Day => dayOf(utcDay.offset(dateOf(day), -days))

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

// --- What is shown ---

/** Until today, back to the beginning of the lines or a number of days */
export const RANGES = ['all', '5y', '1y', '90d'] as const
export type Range = (typeof RANGES)[number]
const RANGE_DAYS: Record<Range, number> = { all: Infinity, '5y': 1826, '1y': 365, '90d': 90 }
/** In a shorter period there is nothing to see */
const SHORTEST = 7

/** From the first point of the lines until today; the server's day can already be the next one */
export function wholePeriod(lines: readonly HistoryLine[], today: Day): Period {
  const to = max([today, ...lines.flatMap(({ points }) => points.at(-1)?.day ?? [])]) ?? today
  const from = min([daysBefore(to, SHORTEST), ...lines.flatMap(({ points }) => points[0]?.day ?? [])]) ?? to
  return { from, to }
}

export const isWhole = (period: Period, whole: Period): boolean => period.from === whole.from && period.to === whole.to

export function periodOf(range: Range, whole: Period): Period {
  const days = RANGE_DAYS[range]
  return days < daysBetween(whole.from, whole.to) ? { from: daysBefore(whole.to, days), to: whole.to } : whole
}

/** A period chosen by its ends (from the URL or drawn), cut to what there is; null if they make no sense */
export function periodBetween(from: string | undefined, to: string | undefined, whole: Period): Period | null {
  if (from === undefined || to === undefined || !isDay(from) || !isDay(to) || from > to || from > whole.to || to < whole.from) return null
  // Long enough, first to the left and, at the beginning, to the right
  const end = max([min([to, whole.to]) ?? to, dayOf(utcDay.offset(dateOf(whole.from), SHORTEST))]) ?? to
  return { from: max([whole.from, min([from, daysBefore(end, SHORTEST)]) ?? from]) ?? from, to: end }
}

/** The least height of the y axis in percentage points: tiny changes should not look like jumps */
const LEAST_HEIGHT = 4

function highEnough(lowest: number, highest: number): [from: number, to: number] {
  const missing = Math.max(0, LEAST_HEIGHT - (highest - lowest)) / 2
  return [lowest - missing, highest + missing]
}

/** The part of 0 to 100 % the y axis has to cover */
export function axisRange(completions: readonly number[]): [from: number, to: number] {
  const [from, to] = highEnough(min(completions) ?? 0, max(completions) ?? 100)
  return [Math.max(0, from), Math.min(100, to)]
}

/** The same for changes, always with the 0 all lines begin at */
export const changeAxisRange = (changes: readonly number[]): [from: number, to: number] =>
  highEnough(min([0, ...changes]) ?? 0, max([0, ...changes]) ?? 0)

/** Moves labels apart that are closer than `gap`, in their order and between `top` and `bottom` if there is room */
export function spread(positions: readonly number[], gap: number, top: number, bottom: number): number[] {
  const labels = positions.map((position, index) => ({ position, index })).sort((a, b) => a.position - b.position)
  let least = top
  for (const label of labels) {
    label.position = Math.max(label.position, least)
    least = label.position + gap
  }
  let most = bottom
  for (const label of labels.reverse()) {
    label.position = Math.min(label.position, most)
    most = label.position - gap
  }
  return labels.sort((a, b) => a.index - b.index).map(({ position }) => position)
}

// --- Moving through the chart ---

/** The days to stop at, the earliest first: those on which something changed and the two ends of the lines */
export function stopsIn(lines: readonly HistoryLine[], period: Period): Day[] {
  const stops = lines.flatMap(({ points }) =>
    pointsIn(points, period).flatMap(({ day, changed }) => (changed || day === period.from || day === period.to ? [day] : [])),
  )
  return [...new Set(stops)].sort()
}

/** Where a key leads to from a day, which need not be a stop, or without one; null if the key moves nothing */
export function stopByKey(stops: readonly Day[], current: Day | null, key: string): Day | null {
  const last = stops.length - 1
  const index = current === null ? null : bisectLeft(stops, current)
  const targets: Record<string, number> = {
    ArrowLeft: index === null ? last : index - 1,
    ArrowRight: index === null ? 0 : stops[index] === current ? index + 1 : index,
    Home: 0,
    End: last,
  }
  const target = targets[key]
  return target === undefined ? null : (stops[Math.max(0, Math.min(last, target))] ?? null)
}

// --- How sure it is ---

export const isUncertain = (point: HistoryPoint, uncertainPoints: number): boolean => point.off > uncertainPoints

/**
 * The line in pieces that are all certain enough or all uncertain. Each one begins where the one before ends; the step
 * between them is part of the uncertain one.
 */
export function piecesIn(line: HistoryLine, period: Period, uncertainPoints: number): { uncertain: boolean; points: HistoryPoint[] }[] {
  const pieces: { uncertain: boolean; points: HistoryPoint[] }[] = []
  for (const point of pointsIn(line.points, period)) {
    const uncertain = isUncertain(point, uncertainPoints)
    const piece = pieces.at(-1)
    const before = piece?.points.at(-1)
    if (piece === undefined || before === undefined) {
      pieces.push({ uncertain, points: [point] })
    } else if (piece.uncertain === uncertain || point.day === period.to) {
      // A piece that would begin on the last day has no length
      piece.points.push(point)
    } else {
      const joint = uncertain ? { ...before, day: point.day } : point
      piece.points.push(joint)
      pieces.push({ uncertain, points: uncertain ? [joint, point] : [point] })
    }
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
