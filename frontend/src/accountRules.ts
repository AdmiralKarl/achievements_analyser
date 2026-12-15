/** As on the server (web/auth/security.py): LatinUsernameUtil, SECURITY_PASSWORD_LENGTH_MIN, LengthMessagePasswordUtil */
export const USERNAME_MIN = 4
export const USERNAME_MAX = 32
export const PASSWORD_MIN = 15
export const PASSWORD_MAX = 128
// Latin letters with umlauts and accents, without the click letters and the "two with stroke" (look like | ! 2)
const LETTERS = 'A-Za-z\\u00c0-\\u00d6\\u00d8-\\u00f6\\u00f8-\\u01ba\\u01bc-\\u01bf\\u01c4-\\u024f\\u1e00-\\u1eff'
const USERNAME_CHARS = new RegExp(`^[${LETTERS}0-9_.-]+$`, 'u')
const USERNAME_EDGE = new RegExp(`^[${LETTERS}0-9](?:.*[${LETTERS}0-9])?$`, 'u')

/** Characters as the server counts them, not UTF-16 code units */
const length = (text: string) => Array.from(text).length

/** The name as the server stores it: NFKC turns e.g. fullwidth letters into the plain ones */
export const normalizeUsername = (name: string): string => name.trim().normalize('NFKC')

export function usernameProblem(name: string): 'length' | 'chars' | 'edge' | null {
  const normalized = normalizeUsername(name)
  if (length(normalized) < USERNAME_MIN || length(normalized) > USERNAME_MAX) return 'length'
  if (!USERNAME_CHARS.test(normalized)) return 'chars'
  return USERNAME_EDGE.test(normalized) ? null : 'edge'
}

/** Counted after NFKD like on the server, so e.g. Ö counts as two characters */
export function passwordProblem(password: string): 'short' | 'long' | null {
  const counted = length(password.normalize('NFKD'))
  if (counted < PASSWORD_MIN) return 'short'
  return counted > PASSWORD_MAX ? 'long' : null
}

/** As on the server (services/queue_admin_service.py, QueueAdminService) */
export const ACCOUNT_NAME_MAX = 64
const CONTROL = /\p{Cc}/u
// SteamID64, a link to /profiles/<id> or to a custom /id/<name>; with or without https:// and www.
const STEAM_PROFILE = /^(?:7656119[0-9]{10}|(?:https?:\/\/)?(?:www\.)?steamcommunity\.com\/(?:profiles\/7656119[0-9]{10}|id\/[A-Za-z0-9_-]{2,32})\/?)$/

/** The name a player is shown under, as the server checks it: without spaces around it */
export function accountNameProblem(name: string): 'empty' | 'length' | 'control' | null {
  const trimmed = name.trim()
  if (trimmed === '') return 'empty'
  if (length(trimmed) > ACCOUNT_NAME_MAX) return 'length'
  return CONTROL.test(trimmed) ? 'control' : null
}

export const isSteamProfile = (profile: string): boolean => STEAM_PROFILE.test(profile.trim())
