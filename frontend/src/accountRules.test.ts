import { expect, test } from 'vitest'

import { passwordTooShort, usernameProblem } from '@/accountRules'

test('a username has 4 to 32 letters or digits, in any script', () => {
  expect(usernameProblem('jörg')).toBeNull()
  expect(usernameProblem('李小龍四')).toBeNull()
  expect(usernameProblem('abc')).toBe('length')
  expect(usernameProblem('a'.repeat(33))).toBe('length')
  expect(usernameProblem('no space')).toBe('chars')
  expect(usernameProblem('mona_2')).toBe('chars')
})

test('a password needs 15 characters, counted as the server counts them', () => {
  expect(passwordTooShort('a'.repeat(14))).toBe(true)
  expect(passwordTooShort('a'.repeat(15))).toBe(false)
  // 14 characters, but 28 UTF-16 code units
  expect(passwordTooShort('😀'.repeat(14))).toBe(true)
})
