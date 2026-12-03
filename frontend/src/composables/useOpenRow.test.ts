import { expect, test } from 'vitest'
import { nextTick, ref } from 'vue'

import { achievementKey, useOpenRow } from '@/composables/useOpenRow'

test('only one row is open at a time', () => {
  const { isOpen, toggleRow } = useOpenRow(ref(''))
  toggleRow('a')
  toggleRow('b')
  expect([isOpen('a'), isOpen('b')]).toEqual([false, true])
  toggleRow('b')
  expect(isOpen('b')).toBe(false)
})

test('another list closes it', async () => {
  const request = ref('/api/list?page=1')
  const { isOpen, toggleRow } = useOpenRow(request)
  toggleRow('a')
  request.value = '/api/list?page=2'
  await nextTick()
  expect(isOpen('a')).toBe(false)
})

test('achievements of different games can have the same name', () => {
  expect(achievementKey({ app_id: 1, api_name: 'WIN' })).not.toBe(achievementKey({ app_id: 2, api_name: 'WIN' }))
})
