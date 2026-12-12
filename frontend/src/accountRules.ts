/** As on the server (web/security.py): LatinUsernameUtil, SECURITY_PASSWORD_LENGTH_MIN */
export const USERNAME_MIN = 4
export const USERNAME_MAX = 32
export const PASSWORD_MIN = 15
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

export const passwordTooShort = (password: string): boolean => length(password) < PASSWORD_MIN
