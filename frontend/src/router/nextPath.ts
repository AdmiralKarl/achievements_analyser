/**
 * Where to go after the login. Only a path of this site: a link like /login?next=https://evil.example
 * must not send the user elsewhere ("open redirect"). "//host" and "/\host" are other sites for browsers.
 */
export function safeNextPath(next: unknown): string {
  if (typeof next === 'string' && next.startsWith('/') && !next.startsWith('//') && !next.startsWith('/\\')) {
    return next
  }
  return '/'
}
