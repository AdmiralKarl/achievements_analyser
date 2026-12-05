import { expect, test } from 'vitest'

import { ApiError } from '@/api/client'
import type { ManagedUser } from '@/api/types'
import { refusedField, searchable, USER_FILTERS, userActions, userStatus } from '@/userList'

const LATER = '2026-12-05T21:47:00+00:00'

function user(changes: Partial<ManagedUser> = {}): ManagedUser {
  return {
    user_id: 1,
    username: 'alice',
    roles: [],
    active: true,
    locked_until: null,
    created_at: '2026-11-27T10:00:00+00:00',
    accounts: [],
    groups: [],
    not_manageable: null,
    ...changes,
  }
}

test('a deactivated user counts as deactivated even while locked', () => {
  expect(userStatus(user())).toBe('active')
  expect(userStatus(user({ locked_until: LATER }))).toBe('locked')
  expect(userStatus(user({ active: false, locked_until: LATER }))).toBe('off')
})

test('each filter shows its users', () => {
  const users = [
    user({ username: 'mona', roles: ['user_manager'] }),
    user({ username: 'bernd', locked_until: LATER }),
    user({ username: 'dora', active: false, locked_until: LATER }),
    user({ username: 'carol' }),
  ]
  const names = (filter: keyof typeof USER_FILTERS) => users.filter(USER_FILTERS[filter]).map((entry) => entry.username)

  expect(names('all')).toEqual(['mona', 'bernd', 'dora', 'carol'])
  expect(names('roles')).toEqual(['mona'])
  expect(names('locked')).toEqual(['bernd'])
  expect(names('off')).toEqual(['dora'])
})

test('the account names are searched as the text the list shows', () => {
  const accounts = [{ account_id: 1, name: 'AliceInChains' }, { account_id: 2, name: 'alice_alt' }]

  expect(searchable(user({ accounts })).accountNames).toBe('AliceInChains, alice_alt')
  expect(searchable(user()).accountNames).toBe('')
})

test('the menu offers only what fits the user', () => {
  expect(userActions(user(), false)).toEqual(['password', 'deactivate', 'delete'])
  expect(userActions(user({ locked_until: LATER }), true)).toEqual(['unlock', 'password', 'role', 'deactivate', 'delete'])
  expect(userActions(user({ active: false }), false)).toEqual(['password', 'activate', 'delete'])
  expect(userActions(user({ roles: ['admin'], not_manageable: 'admin' }), true)).toEqual([])
})

test('a refused name or password is shown at its field, anything else above the form', () => {
  const fields = ['username', 'password'] as const

  expect(refusedField(new ApiError(409, 'name_taken', { parameter: 'username' }), fields)).toBe('username')
  expect(refusedField(new ApiError(400, 'invalid_parameter', { parameter: 'password' }), fields)).toBe('password')
  expect(refusedField(new ApiError(400, 'invalid_parameter', { parameter: 'role' }), fields)).toBeNull()
  expect(refusedField(new ApiError(403, 'reauth_required', {}), fields)).toBeNull()
  expect(refusedField(new TypeError('offline'), fields)).toBeNull()
})
