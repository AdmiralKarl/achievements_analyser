/** As on the server (web/security.py): SECURITY_USERNAME_*, SECURITY_PASSWORD_LENGTH_MIN */
export const USERNAME_MIN = 4
export const USERNAME_MAX = 32
export const PASSWORD_MIN = 15
const USERNAME_CHARS = /^[\p{L}\p{N}]+$/u

/** Characters as the server counts them, not UTF-16 code units */
const length = (text: string) => Array.from(text).length

export function usernameProblem(name: string): 'length' | 'chars' | null {
  if (length(name) < USERNAME_MIN || length(name) > USERNAME_MAX) return 'length'
  return USERNAME_CHARS.test(name) ? null : 'chars'
}

export const passwordTooShort = (password: string): boolean => length(password) < PASSWORD_MIN
