/**
 * The only place that talks to the Flask API (/api/...). Every answer is JSON; errors have the shape
 * {"meta": {"code": 400}, "response": {"errors": ["Bad Request"]}} (web/access.py, Flask-Security).
 *
 * CSRF: Flask-Security puts the token into the XSRF-TOKEN cookie at login and wants it back in the
 * X-XSRF-Token header of every request that changes something (web/security.py).
 */

const CSRF_COOKIE = 'XSRF-TOKEN'
const CSRF_HEADER = 'X-XSRF-Token'
export const LOGIN_PATH = '/api/auth/login'

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly errors: string[],
  ) {
    super(`API answered ${status}: ${errors.join(', ')}`)
  }
}

/** Answer of GET /api/auth/login: a fresh CSRF token for the current session */
interface LoginInfo {
  response: { csrf_token: string }
}

let onUnauthorized: (() => void) | null = null

/** Called on a 401 (session ended on the server), e.g. to send the user to the login page. */
export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler
}

/** `expectUnauthorized`: a 401 is a normal answer here (GET /api/me before login), no handler call. */
export function getJson<T>(path: string, { expectUnauthorized = false } = {}): Promise<T> {
  return request<T>('GET', path, undefined, undefined, expectUnauthorized)
}

/** For requests that change something; without a token it uses the one from the cookie. */
export async function postJson<T>(path: string, body?: unknown, csrfToken?: string): Promise<T> {
  return request<T>('POST', path, body, csrfToken ?? (await currentCsrfToken()))
}

/** A token straight from the server. The login needs it: after the session expired, the cookie may be stale. */
export async function freshCsrfToken(): Promise<string> {
  return (await getJson<LoginInfo>(LOGIN_PATH)).response.csrf_token
}

async function currentCsrfToken(): Promise<string> {
  const cookie = document.cookie
    .split('; ')
    .find((entry) => entry.startsWith(`${CSRF_COOKIE}=`))
    ?.slice(CSRF_COOKIE.length + 1)
  return cookie !== undefined ? decodeURIComponent(cookie) : freshCsrfToken()
}

async function request<T>(
  method: 'GET' | 'POST',
  path: string,
  body?: unknown,
  csrfToken?: string,
  expectUnauthorized = false,
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }
  if (csrfToken !== undefined) {
    headers[CSRF_HEADER] = csrfToken
  }
  const response = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'same-origin',
  })
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && !expectUnauthorized && onUnauthorized !== null) {
      onUnauthorized()
    }
    throw new ApiError(response.status, errorsOf(data))
  }
  return data as T
}

function errorsOf(data: unknown): string[] {
  const errors = (data as { response?: { errors?: unknown } } | null)?.response?.errors
  return Array.isArray(errors) ? errors.map(String) : []
}
