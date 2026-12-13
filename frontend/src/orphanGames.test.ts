import { expect, test } from 'vitest'

import type { HiddenData, OrphanGame } from '@/api/types'
import { ownersOf, unownedCount } from '@/orphanGames'

const account = (account_id: number, name: string): HiddenData => ({
  account_id,
  name,
  visibility: 'profile_private',
  hidden_since: null,
  unlocks: 0,
  visibility_checked_at: null,
})
const ACCOUNTS = [account(1, 'georg'), account(2, 'henry')]

const orphan = (hidden_owner_ids: number[] | null): OrphanGame => ({
  app_id: 400,
  name: 'Portal',
  name_english: 'Portal',
  header_url: null,
  achievements: 0,
  fetched_at: '2026-12-13T12:00:00Z',
  hidden_owners: hidden_owner_ids?.length ?? 2,
  hidden_owner_ids,
})

test.each([
  ['nobody but admin', null, null],
  ['no owner left', [], []],
  ['the owners in the order of the ids', [2, 1], ['henry', 'georg']],
  ['an unknown id left out', [3, 1], ['georg']],
])('%s', (_case, ids, names) => {
  expect(ownersOf(orphan(ids), ACCOUNTS)?.map((owner) => owner.name) ?? null).toEqual(names)
})

test('only orphans without any owner count as unowned', () => {
  expect(unownedCount([orphan([]), orphan([1]), orphan(null), { ...orphan(null), hidden_owners: 0 }])).toBe(2)
})
