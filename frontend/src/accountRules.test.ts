import { expect, test } from 'vitest'

import { normalizeUsername, passwordTooShort, usernameProblem } from '@/accountRules'

test('a username has 4 to 32 Latin letters, digits and _ - ., as on the server', () => {
  for (const name of ['jörg', 'Ærøskøbing', 'Łukasz.Żółw', 'Ștefan_Țepeș', 'Nguyễn-Văn', 'mona_2', '1234', '  bob1 ']) {
    expect(usernameProblem(name), name).toBeNull()
  }
  expect(usernameProblem('abc')).toBe('length')
  expect(usernameProblem('a'.repeat(33))).toBe('length')
  for (const name of ['no space', '李小龍四', 'Дмитрий', 'al@ce', '\u01c0bob', '1\u01bb34', 'alice\u0661']) {
    expect(usernameProblem(name), name).toBe('chars')
  }
  for (const name of ['_alice', 'alice.', '-bob-']) {
    expect(usernameProblem(name), name).toBe('edge')
  }
})

test('a username is normalized with NFKC first, like on the server', () => {
  expect(normalizeUsername(' \uff21\uff44\uff4d\uff49\uff4e ')).toBe('Admin')
  expect(usernameProblem('\uff21\uff44\uff4d\uff49\uff4e')).toBeNull()
  expect(normalizeUsername('Ju\u0308rgen')).toBe('J\u00fcrgen')
})

test('a password needs 15 characters, counted as the server counts them', () => {
  expect(passwordTooShort('a'.repeat(14))).toBe(true)
  expect(passwordTooShort('a'.repeat(15))).toBe(false)
  // 14 characters, but 28 UTF-16 code units
  expect(passwordTooShort('😀'.repeat(14))).toBe(true)
})
