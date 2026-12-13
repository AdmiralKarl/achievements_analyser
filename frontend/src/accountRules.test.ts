import { describe, expect, it, test } from 'vitest'

import { accountNameProblem, isSteamProfile, normalizeUsername, passwordTooShort, usernameProblem } from '@/accountRules'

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

describe('account name', () => {
  it.each([
    ['  Klaus der Große  ', null],
    ['x'.repeat(64), null],
    ['😀'.repeat(64), null],
    ['   ', 'empty'],
    ['x'.repeat(65), 'length'],
    ['Kla\u0000us', 'control'],
    ['Kla\nus', 'control'],
    ['Kla\u0085us', 'control'],
  ])('%j: %s', (name, problem) => {
    expect(accountNameProblem(name)).toBe(problem)
  })
})

describe('steam profile', () => {
  it.each([
    ['76561198000000001', true],
    [' https://steamcommunity.com/profiles/76561198000000001/ ', true],
    ['steamcommunity.com/profiles/76561198000000001', true],
    ['http://www.steamcommunity.com/id/Go_r-go/', true],
    ['1234', false],
    ['86561198000000001', false],
    ['765611980000000012', false],
    ['https://example.com/id/gorgo', false],
    ['https://steamcommunity.com/id/a b', false],
  ])('%j: %s', (profile, valid) => {
    expect(isSteamProfile(profile)).toBe(valid)
  })
})
