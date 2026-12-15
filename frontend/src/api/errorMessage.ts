import { ApiError } from '@/api/client'
import { isMessageKey, useI18n } from '@/i18n'

/** Error codes of the API's general errors by HTTP status, for answers without a code (Flask-Security's) */
const STATUS_CODES: Record<number, string> = {
  400: 'bad_request',
  401: 'unauthorized',
  403: 'forbidden',
  404: 'not_found',
}

/**
 * A text for the user in the current language: errors.<code> from the language files (docs/conventions.md §12).
 * Anything that is not an answer of the API (no connection, invalid JSON) counts as "server not reachable".
 */
export function errorMessage(error: unknown): string {
  const { t } = useI18n()
  if (!(error instanceof ApiError)) {
    return t('errors.unreachable')
  }
  const code = error.code ?? STATUS_CODES[error.status] ?? (error.status >= 500 ? 'internal_error' : 'bad_request')
  const key = `errors.${code}`
  // A code the frontend does not know yet (newer backend): fall back to the general one
  return isMessageKey(key) ? t(key, error.details) : t(error.status >= 500 ? 'errors.internal_error' : 'errors.bad_request')
}
