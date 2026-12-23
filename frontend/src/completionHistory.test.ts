import { describe, expect, test } from 'vitest'

import type { GameSteps } from '@/api/types'
import {
  axisRange,
  changeAxisRange,
  changesOn,
  historyLine,
  isUncertain,
  largestJumps,
  offSharesAt,
  periodBetween,
  periodOf,
  piecesIn,
  pointAt,
  pointsIn,
  reasonOf,
  spread,
  startOf,
  stopByKey,
  stopsIn,
  tableDays,
  uncertainShares,
  uncertainSharesOn,
  wholePeriod,
  type HistoryLine,
} from '@/completionHistory'

const [CIV, FEZ, ABZU] = [1, 2, 3]
const LIMIT = 5

/** By day: [unlocked, achievements], for uncertain counts also [at least, at most, achievements at least] */
type Counts = Record<string, [number, number, [number, number, number]?]>

function game(app_id: number, counts: Counts): GameSteps {
  const steps = Object.values(counts).map(([unlocked, achievements, bounds]) => ({
    unlocked,
    achievements,
    bounds: bounds ?? [unlocked, unlocked, achievements],
  }))
  return {
    app_id,
    days: Object.keys(counts),
    unlocked: steps.map((step) => step.unlocked),
    unlocked_at_least: steps.map(({ bounds }) => bounds[0]),
    unlocked_at_most: steps.map(({ bounds }) => bounds[1]),
    achievements: steps.map((step) => step.achievements),
    achievements_at_least: steps.map(({ bounds }) => bounds[2]),
  }
}

const line = (...games: GameSteps[]): HistoryLine => historyLine({ account_id: 7, unlocks: 0, games })
const completions = ({ points }: HistoryLine) => points.map(({ day, completion, games }) => [day, completion, games])

describe('the curve', () => {
  test('is the average over the games started by then', () => {
    const two = line(game(CIV, { '2020-01-01': [1, 4], '2020-03-01': [2, 4] }), game(FEZ, { '2020-02-01': [10, 10] }))

    expect(completions(two)).toEqual([
      ['2020-01-01', 25, 1],
      ['2020-02-01', 62.5, 2],
      ['2020-03-01', 75, 2],
    ])
    expect(two.accountId).toBe(7)
  })

  test('falls when a game gets new achievements', () => {
    expect(completions(line(game(CIV, { '2020-01-01': [40, 40], '2021-01-01': [40, 50] })))).toEqual([
      ['2020-01-01', 100, 1],
      ['2021-01-01', 80, 1],
    ])
  })

  test('has no points if no unlock has a time', () => {
    const none = line()

    expect(none.points).toEqual([])
    expect(startOf(none.points, { from: '2020-01-01', to: '2021-01-01' })).toBeNull()
    expect(uncertainShares([none], { from: '2020-01-01', to: '2021-01-01' }, LIMIT)).toBeNull()
  })

  test('holds until the next point', () => {
    const { points } = line(game(CIV, { '2020-01-01': [1, 4], '2020-03-01': [2, 4] }))

    expect(pointAt(points, '2019-12-31')).toBeNull()
    expect(pointAt(points, '2020-02-29')?.completion).toBe(25)
    expect(pointAt(points, '2020-03-01')?.completion).toBe(50)
    expect(pointAt(points, '2026-01-01')?.completion).toBe(50)
  })
})

describe('a period', () => {
  const { points } = line(game(CIV, { '2020-01-01': [1, 4], '2020-03-01': [2, 4], '2020-06-01': [3, 4] }))
  const shown = (from: string, to: string) => pointsIn(points, { from, to }).map(({ day, completion }) => [day, completion])

  test('begins and ends with what holds then', () => {
    expect(shown('2020-02-01', '2020-04-01')).toEqual([
      ['2020-02-01', 25],
      ['2020-03-01', 50],
      ['2020-04-01', 50],
    ])
    expect(shown('2020-03-01', '2020-06-01')).toEqual([
      ['2020-03-01', 50],
      ['2020-06-01', 75],
    ])
  })

  test('shows a line that begins later from its first point on', () => {
    expect(shown('2019-01-01', '2020-02-01')).toEqual([
      ['2020-01-01', 25],
      ['2020-02-01', 25],
    ])
    expect(shown('2018-01-01', '2019-01-01')).toEqual([])
  })

  test('changes are measured from its beginning, or from the first point', () => {
    expect(startOf(points, { from: '2020-04-01', to: '2020-12-01' })).toEqual({ day: '2020-04-01', completion: 50 })
    expect(startOf(points, { from: '2019-01-01', to: '2020-12-01' })).toEqual({ day: '2020-01-01', completion: 25 })
  })
})

describe('what is shown', () => {
  const TODAY = '2026-12-23'
  const old = line(game(CIV, { '2015-06-07': [1, 4], '2020-03-01': [2, 4] }))
  const young = line(game(FEZ, { '2026-10-01': [1, 4] }))
  const whole = wholePeriod([young, old], TODAY)

  test('everything is from the first point of any line until today', () => {
    expect(whole).toEqual({ from: '2015-06-07', to: TODAY })
    // The clock of the browser is behind
    expect(wholePeriod([young], '2026-09-30')).toEqual({ from: '2026-09-24', to: '2026-10-01' })
  })

  test('a line that begins today still gets a week', () => {
    expect(wholePeriod([line(game(CIV, { [TODAY]: [1, 4] }))], TODAY)).toEqual({ from: '2026-12-16', to: TODAY })
    expect(wholePeriod([], TODAY)).toEqual({ from: '2026-12-16', to: TODAY })
  })

  test('a range ends today and never begins before the lines', () => {
    expect(periodOf('all', whole)).toEqual(whole)
    expect(periodOf('1y', whole)).toEqual({ from: '2025-12-23', to: TODAY })
    expect(periodOf('5y', whole)).toEqual({ from: '2021-12-23', to: TODAY })
    expect(periodOf('1y', wholePeriod([young], TODAY))).toEqual({ from: '2026-10-01', to: TODAY })
  })

  test.each([
    ['inside', '2020-01-01', '2020-06-01', { from: '2020-01-01', to: '2020-06-01' }],
    ['cut to what there is', '2010-01-01', '2030-01-01', { from: '2015-06-07', to: TODAY }],
    ['at least a week', '2020-01-01', '2020-01-02', { from: '2019-12-26', to: '2020-01-02' }],
    ['at least a week at the beginning', '2015-06-07', '2015-06-08', { from: '2015-06-07', to: '2015-06-14' }],
  ])('a chosen period: %s', (_, from, to, period) => {
    expect(periodBetween(from, to, whole)).toEqual(period)
  })

  test.each([
    ['2020-01-01', undefined],
    [undefined, '2020-01-01'],
    ['2020-02-30', '2020-06-01'],
    ['2020-06-01', '2020-01-01'],
    ['2010-01-01', '2011-01-01'],
    ['2027-01-01', '2028-01-01'],
    ['yesterday', '2020-06-01'],
  ])('a period from %s to %s counts as none', (from, to) => {
    expect(periodBetween(from, to, whole)).toBeNull()
  })

  test.each([
    ['fits the values', [20, 80], [20, 80]],
    ['is not too low', [50, 51], [48.5, 52.5]],
    ['stays within 0 to 100 %', [99.5, 100], [97.75, 100]],
    ['stays within 0 to 100 % at the bottom', [0, 1], [0, 2.5]],
  ])('the y axis %s', (_, completions, range) => {
    expect(axisRange(completions)).toEqual(range)
  })
})

describe('several lines', () => {
  test.each([
    ['fits the values', [2, 8], [0, 8]],
    ['has the 0 also if all fell', [-8, -2], [-8, 0]],
    ['is not too low', [0.5], [-1.75, 2.25]],
    ['is there without a value', [], [-2, 2]],
  ])('the y axis for changes %s', (_, changes, range) => {
    expect(changeAxisRange(changes)).toEqual(range)
  })

  test.each([
    ['stay where they are with enough room', [100, 50, 10], [100, 50, 10]],
    ['move apart in their order', [52, 50, 100], [65, 50, 100]],
    ['move up from the bottom', [198, 199], [175, 190]],
    ['move down from the top', [1, 0], [25, 10]],
  ])('labels %s', (_, positions, moved) => {
    expect(spread(positions, 15, 10, 190)).toEqual(moved)
  })
})

describe('moving through the chart', () => {
  const PERIOD = { from: '2026-01-01', to: '2026-12-31' }

  test('stops where something changed and at both ends', () => {
    const lines = [
      line(game(CIV, { '2025-06-07': [1, 4], '2026-03-01': [2, 4] })),
      line(game(FEZ, { '2026-02-01': [1, 4], '2026-03-01': [2, 4], '2027-01-01': [3, 4] })),
    ]
    expect(stopsIn(lines, PERIOD)).toEqual(['2026-01-01', '2026-02-01', '2026-03-01', '2026-12-31'])
  })

  test('does not stop where only the deviation is different', () => {
    // On March 1 the second achievement is known to have existed
    const only = line(game(CIV, { '2026-02-01': [1, 2, [1, 1, 1]], '2026-03-01': [1, 2] }))
    expect(stopsIn([only], PERIOD)).toEqual(['2026-02-01', '2026-12-31'])
  })

  const STOPS = ['2026-01-01', '2026-02-01', '2026-03-01']

  test.each([
    ['ArrowRight', null, '2026-01-01'],
    ['ArrowLeft', null, '2026-03-01'],
    ['ArrowRight', '2026-01-01', '2026-02-01'],
    ['ArrowLeft', '2026-02-01', '2026-01-01'],
    ['ArrowRight', '2026-01-15', '2026-02-01'],
    ['ArrowLeft', '2026-01-15', '2026-01-01'],
    ['ArrowRight', '2026-03-01', '2026-03-01'],
    ['ArrowLeft', '2026-01-01', '2026-01-01'],
    ['Home', '2026-03-01', '2026-01-01'],
    ['End', null, '2026-03-01'],
    ['Enter', '2026-01-01', null],
  ])('%s from %s leads to %s', (key, current, day) => {
    expect(stopByKey(STOPS, current, key)).toBe(day)
  })

  test('without a line there is nothing to stop at', () => {
    expect(stopsIn([], PERIOD)).toEqual([])
    expect(stopByKey([], null, 'ArrowRight')).toBeNull()
  })
})

describe('how sure it is', () => {
  // Civ may be at 50 instead of 25 until March, Fez is sure
  const unsure = line(
    game(CIV, { '2020-01-01': [1, 4, [1, 1, 2]], '2020-03-01': [1, 4] }),
    game(FEZ, { '2020-02-01': [5, 10] }),
  )
  const all = { from: '2020-01-01', to: '2020-12-31' }

  test('the larger bound counts, spread over the started games', () => {
    expect(unsure.points.map(({ day, off, changed }) => [day, off, changed])).toEqual([
      ['2020-01-01', 25, true],
      ['2020-02-01', 12.5, true],
      // Nothing was unlocked or added, only the doubt ends
      ['2020-03-01', 0, false],
    ])
    expect(line(game(CIV, { '2020-01-01': [3, 4, [1, 4, 4]] })).points[0]?.off).toBe(50)
  })

  test('exactly the limit is still sure enough', () => {
    const point = { day: '2020-01-01', completion: 50, off: 5, games: 1, changed: true }

    expect(isUncertain(point, 5)).toBe(false)
    expect(isUncertain(point, 4)).toBe(true)
  })

  test('the pieces of a line join', () => {
    const pieces = piecesIn(unsure, all, LIMIT)

    expect(pieces.map(({ uncertain, points }) => [uncertain, points.map(({ day }) => day)])).toEqual([
      [true, ['2020-01-01', '2020-02-01', '2020-03-01']],
      [false, ['2020-03-01', '2020-12-31']],
    ])
  })

  test('the step to an uncertain value is uncertain, too', () => {
    const jump = line(game(CIV, { '2020-01-01': [1, 50], '2020-01-07': [16, 50, [16, 16, 25]], '2020-06-01': [20, 50] }))

    expect(piecesIn(jump, all, LIMIT).map(({ uncertain, points }) => [uncertain, points.map(({ day, completion }) => [day, completion])])).toEqual([
      [false, [['2020-01-01', 2], ['2020-01-07', 2]]],
      [true, [['2020-01-07', 2], ['2020-01-07', 32], ['2020-06-01', 40]]],
      [false, [['2020-06-01', 40], ['2020-12-31', 40]]],
    ])
  })

  test('names the games on the side the line may be off further, the largest first', () => {
    const three = line(
      game(CIV, { '2020-01-01': [2, 10, [2, 4, 10]] }),
      game(FEZ, { '2020-01-01': [2, 10, [2, 8, 10]] }),
      // Off in the other direction, and less
      game(ABZU, { '2020-01-01': [2, 10, [0, 2, 10]] }),
    )

    expect(offSharesAt(three, '2020-01-01').map(({ appId, off }) => [appId, Math.round(off * 10) / 10])).toEqual([
      [FEZ, 20],
      [CIV, 6.7],
    ])
    expect(offSharesAt(three, '2019-01-01')).toEqual([])
  })

  test('weighs the games by how long they made the lines uncertain', () => {
    const short = line(game(FEZ, { '2020-01-01': [1, 10, [1, 5, 10]], '2020-01-11': [1, 10] }))
    const long = line(game(CIV, { '2020-01-01': [1, 10, [1, 3, 10]], '2020-02-20': [1, 10] }))

    // 40 points for 10 days, 20 points for 50 days
    expect(uncertainShares([short, long], all, LIMIT)?.map(({ appId, off }) => [appId, Math.round(off)])).toEqual([
      [CIV, 1000],
      [FEZ, 400],
    ])
    // Cut off by the period
    expect(uncertainShares([short, long], { from: '2020-01-06', to: '2020-01-31' }, LIMIT)?.map(({ off }) => Math.round(off))).toEqual([500, 200])
  })

  test('says nothing is uncertain exactly if no piece and no row is', () => {
    // Uncertain until March 1 and again from October 1 on
    const twice = line(
      game(CIV, { '2020-01-01': [1, 4, [1, 1, 2]], '2020-03-01': [1, 4], '2020-10-01': [2, 4, [1, 2, 4]] }),
    )
    const days = ['2020-01-01', '2020-02-29', '2020-03-01', '2020-05-05', '2020-09-30', '2020-10-01', '2020-10-02', '2020-12-31']

    for (const from of days) {
      for (const to of days.filter((day) => day > from)) {
        const pieces = piecesIn(twice, { from, to }, LIMIT)
        const expected = from < '2020-03-01' || to > '2020-10-01'
        expect([from, to, pieces.some(({ uncertain }) => uncertain)]).toEqual([from, to, expected])
        expect(uncertainShares([twice], { from, to }, LIMIT) !== null).toBe(expected)
      }
    }
    expect(uncertainSharesOn([twice], ['2020-05-05', '2020-03-01'], LIMIT)).toBeNull()
    expect(uncertainSharesOn([twice], ['2020-05-05', '2020-10-01'], LIMIT)).toEqual([{ appId: CIV, off: 25 }])
  })

  test('is uncertain even if no game is worth naming', () => {
    const hardly = line(game(CIV, { '2020-01-01': [1, 10_000, [1, 2, 10_000]] }))

    expect(uncertainShares([hardly], all, 0)).toEqual([])
    expect(reasonOf([])).toBeNull()
  })

  test.each([
    { offs: [3], reason: { kind: 'only', appIds: [1], games: 1 } },
    { offs: [3, 1], reason: { kind: 'only', appIds: [1, 2], games: 2 } },
    { offs: [3, 1, 1], reason: { kind: 'mainly', appIds: [1, 2], games: 3 } },
    { offs: [2, 2, 2, 2], reason: { kind: 'mainly', appIds: [1, 2], games: 4 } },
    { offs: [2, 2, 2, 2, 1], reason: { kind: 'spread', appIds: [1, 2], games: 5 } },
  ])('names at most two games: $offs', ({ offs, reason }) => {
    expect(reasonOf(offs.map((off, index) => ({ appId: index + 1, off })))).toEqual(reason)
  })
})

describe('what changed', () => {
  const history = line(
    game(CIV, {
      '2020-01-01': [2, 10, [1, 2, 10]],
      '2020-02-01': [5, 14, [4, 5, 14]],
      // The unlock without a time is certain from here on
      '2020-03-01': [5, 14],
    }),
    game(FEZ, { '2020-02-01': [5, 5] }),
  )

  test('per game: started, unlocked and added', () => {
    expect(changesOn(history, '2020-01-01')).toEqual([{ appId: CIV, started: true, unlocked: 2, undated: 1, added: 0 }])
    expect(changesOn(history, '2020-02-01')).toEqual([
      { appId: CIV, started: false, unlocked: 3, undated: 0, added: 4 },
      { appId: FEZ, started: true, unlocked: 5, undated: 0, added: 0 },
    ])
    expect(changesOn(history, '2020-03-01')).toEqual([])
    expect(changesOn(history, '2020-02-02')).toEqual([])
  })

  test('the largest jumps come first, up or down', () => {
    const { points } = line(
      game(CIV, { '2020-01-01': [2, 10], '2020-02-01': [3, 10], '2020-03-01': [9, 10], '2020-04-01': [9, 30], '2020-05-01': [9, 30, [8, 9, 30]] }),
    )
    const all = { from: '2020-01-01', to: '2020-12-31' }
    const jumps = largestJumps(points, all, 6)

    // Neither the beginning nor a day on which only the doubt changed
    expect(jumps.map(({ day }) => day)).toEqual(['2020-03-01', '2020-04-01', '2020-02-01'])
    expect(jumps.map(({ change }) => Math.round(change))).toEqual([60, -60, 10])
    expect(largestJumps(points, all, 1)).toHaveLength(1)
    expect(largestJumps(points, { from: '2020-03-01', to: '2020-04-01' }, 6).map(({ day }) => day)).toEqual(['2020-04-01'])
  })
})

describe('the rows of the table', () => {
  test.each([
    ['weeks, from Monday on', '2026-11-26', '2026-12-10', ['2026-12-10', '2026-12-07', '2026-11-30', '2026-11-26']],
    ['months', '2026-06-15', '2026-12-01', ['2026-12-01', '2026-11-01', '2026-10-01', '2026-09-01', '2026-08-01', '2026-07-01', '2026-06-15']],
    ['years', '2022-01-01', '2026-12-23', ['2026-12-23', '2026-01-01', '2025-01-01', '2024-01-01', '2023-01-01', '2022-01-01']],
  ])('%s', (_, from, to, days) => {
    expect(tableDays({ from, to })).toEqual(days)
  })
})
