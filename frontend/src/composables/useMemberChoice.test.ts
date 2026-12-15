import { expect, test } from 'vitest'
import { ref } from 'vue'

import type { AccountInfo, AccountVisibility } from '@/api/types'
import { MAX_MEMBERS, useMemberChoice } from '@/composables/useMemberChoice'

function account(id: number, visibility: AccountVisibility = 'public'): AccountInfo {
  return {
    account_id: id,
    platform: 'steam',
    external_id: String(id),
    name: `player ${id}`,
    display_name: '',
    avatar_url: null,
    visibility,
    data_shown: visibility === 'public',
    last_fetched_at: '2026-12-01T00:00:00+00:00',
  }
}
const idsOf = (accounts: readonly AccountInfo[]) => accounts.map(({ account_id }) => account_id)

test('a click adds a player, a second one removes them again', () => {
  const [first, second] = [account(1), account(2)]
  const { chosen, enough, start, toggle } = useMemberChoice([first, second])
  start([], false)
  toggle(second)
  expect([idsOf(chosen.value), enough.value]).toEqual([[2], false])
  toggle(first)
  expect([idsOf(chosen.value), enough.value]).toEqual([[2, 1], true])
  toggle(second)
  expect(idsOf(chosen.value)).toEqual([1])
})

test('no more than a group can have, until someone is removed', () => {
  const others = Array.from({ length: MAX_MEMBERS - 1 }, (_, index) => account(index + 10))
  const [first, late] = [account(1), account(2)]
  const { chosen, full, canToggle, start, toggle } = useMemberChoice([first, late, ...others])
  start(idsOf([first, ...others]), false)
  expect([full.value, canToggle(late), canToggle(first)]).toEqual([true, false, true])
  toggle(late)
  expect(idsOf(chosen.value)).not.toContain(2)
  toggle(first)
  toggle(late)
  expect(idsOf(chosen.value)).toEqual([...idsOf(others), 2])
})

test('who shows no achievements cannot be added', () => {
  const [hidden, secret] = [account(1, 'game_details_hidden'), account(2, 'profile_private')]
  const { chosen, canToggle, start, toggle } = useMemberChoice([hidden, secret])
  start([], false)
  toggle(hidden)
  toggle(secret)
  expect([canToggle(hidden), canToggle(secret), chosen.value]).toEqual([false, false, []])
})

test('a member that shows no achievements any more may stay, be removed and come back while the dialog is open', () => {
  const hidden = account(1, 'game_details_hidden')
  const { chosen, start, toggle } = useMemberChoice([hidden, account(2)])
  start([1, 2], true)
  expect(idsOf(chosen.value)).toEqual([1, 2])
  toggle(hidden)
  expect(idsOf(chosen.value)).toEqual([2])
  toggle(hidden)
  expect(idsOf(chosen.value)).toEqual([2, 1])
})

test('a new group made from a comparison leaves them out', () => {
  const { chosen, start } = useMemberChoice([account(1, 'game_details_hidden'), account(2)])
  start([1, 2], false)
  expect(idsOf(chosen.value)).toEqual([2])
})

test('the players chosen from the start appear once the accounts have loaded', () => {
  const accounts = ref<AccountInfo[]>([])
  const { chosen, start } = useMemberChoice(accounts)
  start([2], true)
  expect(chosen.value).toEqual([])
  accounts.value = [account(1), account(2)]
  expect(idsOf(chosen.value)).toEqual([2])
})
