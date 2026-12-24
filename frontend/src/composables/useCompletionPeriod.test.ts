import { expect, test } from 'vitest'

import { useCompletionPeriod } from '@/composables/useCompletionPeriod'
import { settled, withRouter } from '@/testHelpers'

const WHOLE = { from: '2015-06-07', to: '2026-12-23' }
const LAST_YEAR = { from: '2025-12-23', to: '2026-12-23' }

const open = (query: string, { whole = WHOLE, withChange = true } = {}) =>
  withRouter(`/list${query}`, () =>
    useCompletionPeriod(
      () => whole,
      () => withChange,
    ),
  )

test('without a choice everything is shown', async () => {
  const { result: shown } = await open('')
  expect([shown.period.value, shown.range.value, shown.value.value]).toEqual([WHOLE, 'all', 'completion'])
})

test('a range or a drawn period is in the URL, one takes the place of the other', async () => {
  const { router, result: shown } = await open('')
  shown.range.value = '1y'
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?range=1y')
  expect(shown.period.value).toEqual(LAST_YEAR)

  shown.period.value = { from: '2020-01-01', to: '2020-06-30' }
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list?from=2020-01-01&to=2020-06-30')
  expect([shown.period.value, shown.range.value]).toEqual([{ from: '2020-01-01', to: '2020-06-30' }, null])

  shown.period.value = WHOLE
  await settled()
  expect(router.currentRoute.value.fullPath).toBe('/list')
})

test('changes are shown over a year instead of the whole time', async () => {
  const { router, result: shown } = await open('')
  shown.value.value = 'change'
  await settled()
  expect(router.currentRoute.value.query).toEqual({ show: 'change', range: '1y' })
  expect(shown.period.value).toEqual(LAST_YEAR)
  expect((['all', '5y', '1y', '90d'] as const).map(shown.isAllowed)).toEqual([false, true, true, true])

  // The period stays
  shown.value.value = 'completion'
  await settled()
  expect(router.currentRoute.value.query).toEqual({ range: '1y' })
  expect(shown.isAllowed('all')).toBe(true)
})

test('a shorter period stays when changes are shown', async () => {
  const { router, result: shown } = await open('?from=2020-01-01&to=2020-06-30')
  shown.value.value = 'change'
  await settled()
  expect(router.currentRoute.value.query).toEqual({ show: 'change', from: '2020-01-01', to: '2020-06-30' })
})

test.each(['?show=change', '?show=change&range=all', '?show=change&from=2010-01-01&to=2030-01-01', '?show=change&range=nonsense'])(
  '%s shows a year',
  async (query) => {
    const { result: shown } = await open(query)
    expect([shown.period.value, shown.range.value]).toEqual([LAST_YEAR, '1y'])
  },
)

test('a short history shows changes over 90 days, a very short one none', async () => {
  const { result: short } = await open('?show=change&range=5y', { whole: { from: '2026-06-01', to: '2026-12-23' } })
  expect([short.range.value, short.value.value]).toEqual(['90d', 'change'])

  const { result: veryShort } = await open('?show=change', { whole: { from: '2026-11-01', to: '2026-12-23' } })
  expect([veryShort.range.value, veryShort.value.value, veryShort.canShowChange.value]).toEqual(['all', 'completion', false])
})

test('one account alone has no changes to compare', async () => {
  const { result: shown } = await open('?show=change', { withChange: false })
  expect([shown.value.value, shown.range.value, shown.canShowChange.value]).toEqual(['completion', 'all', false])
})
