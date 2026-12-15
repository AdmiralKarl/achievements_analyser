/**
 * The only place that talks to the Flask API (/api/...). Every answer is JSON, except 204 without a body; errors have the shape
 * {"meta": {"code": 400}, "response": {"errors": ["Bad Request"]}} (web/errors.py, Flask-Security).
 *
 * Our own errors also carry a machine-readable `code` (ErrorCode in web/errors.py, docs/conventions.md §12);
 * Flask-Security's do not, but its forms (change password, change username) name the fields that failed in
 * `field_errors`. Their texts are English only, so the frontend shows its own text per field.
 *
 * CSRF: Flask-Security puts the token into the XSRF-TOKEN cookie at login and wants it back in the
 * X-XSRF-Token header of every request that changes something (web/auth/security.py).
 */

const CSRF_COOKIE = 'XSRF-TOKEN'
const CSRF_HEADER = 'X-XSRF-Token'
export const LOGIN_PATH = '/api/auth/login'

export class ApiError extends Error {
  constructor(
    readonly status: number,
    /** null for Flask-Security's errors */
    readonly code: string | null,
    readonly details: Record<string, string>,
    /** Flask-Security's forms: field name → its messages (English). Empty for every other error. */
    readonly fieldErrors: Record<string, string[]> = {},
  ) {
    super(`API answered ${status} (${code ?? 'no code'})`)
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

let running = 0

/** Whether an answer is still to come */
export const isWaiting = (): boolean => running > 0

/** A request that hangs longer than this ends with an error, so nothing shows "loading" forever. */
export const REQUEST_TIMEOUT_MS = 30_000

interface GetOptions {
  /** A 401 is a normal answer here (GET /api/me before login), no handler call. */
  expectUnauthorized?: boolean
  /** Ends the request early, e.g. when its answer is no longer wanted */
  signal?: AbortSignal
}

interface RequestOptions extends GetOptions {
  body?: unknown
  csrfToken?: string
}

export function getJson<T>(path: string, options: GetOptions = {}): Promise<T> {
  return request<T>('GET', path, options)
}

/** For requests that change something; without a token it uses the one from the cookie. */
export async function postJson<T>(path: string, body?: unknown, csrfToken?: string): Promise<T> {
  return request<T>('POST', path, { body, csrfToken: csrfToken ?? (await currentCsrfToken()) })
}

export async function patchJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>('PATCH', path, { body, csrfToken: await currentCsrfToken() })
}

export async function putJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>('PUT', path, { body, csrfToken: await currentCsrfToken() })
}

export async function deleteJson<T>(path: string): Promise<T> {
  return request<T>('DELETE', path, { csrfToken: await currentCsrfToken() })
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
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  path: string,
  { body, csrfToken, expectUnauthorized = false, signal }: RequestOptions,
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }
  if (csrfToken !== undefined) {
    headers[CSRF_HEADER] = csrfToken
  }
  const { response, data, isJson } = await send(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'same-origin',
  }, signal)
  if (!response.ok) {
    if (response.status === 401 && !expectUnauthorized && onUnauthorized !== null) {
      onUnauthorized()
    }
    const error = (data as { response?: { code?: unknown; details?: unknown; field_errors?: unknown } } | null)?.response
    const code = typeof error?.code === 'string' ? error.code : null
    const details = typeof error?.details === 'object' && error.details !== null ? error.details : {}
    const fieldErrors = typeof error?.field_errors === 'object' && error.field_errors !== null ? error.field_errors : {}
    throw new ApiError(response.status, code, details as Record<string, string>, fieldErrors as Record<string, string[]>)
  }
  // E.g. the maintenance page of a proxy with status 200: not our server, so it counts as not reachable (errorMessage)
  if (!isJson && response.status !== 204) {
    throw new Error(`API answered ${response.status} without JSON`)
  }
  return data as T
}

async function send(
  path: string,
  options: RequestInit,
  signal?: AbortSignal,
): Promise<{ response: Response; data: unknown; isJson: boolean }> {
  // An own timer rather than AbortSignal.timeout: it also covers reading the body, and tests can fake it
  const ended = new AbortController()
  const timer = setTimeout(() => ended.abort(new DOMException('No answer in time', 'TimeoutError')), REQUEST_TIMEOUT_MS)
  if (signal?.aborted) ended.abort(signal.reason)
  signal?.addEventListener('abort', () => ended.abort(signal.reason), { once: true })
  running += 1
  try {
    const response = await fetch(path, { ...options, signal: ended.signal })
    let data: unknown = null
    let isJson = true
    try {
      data = await response.json()
    } catch {
      isJson = false
    }
    // Ended while the body was read: that is no empty answer
    if (ended.signal.aborted) throw ended.signal.reason
    return { response, data, isJson }
  } finally {
    running -= 1
    clearTimeout(timer)
  }
}
