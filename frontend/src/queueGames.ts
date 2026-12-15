/** Search of the queue's game list (GET /api/admin/queue/games) */

/** Part of a name from this length on; fewer letters would hit half the list */
export const GAME_SEARCH_MIN = 3
/** As the server allows */
export const GAME_SEARCH_MAX = 100

/** What is sent as ?q=: an app id of any length, a part of a name from GAME_SEARCH_MIN characters on; null: nothing */
export function gameSearchText(typed: string): string | null {
  const text = typed.trim()
  if (/^[0-9]+$/.test(text)) return text
  return Array.from(text).length < GAME_SEARCH_MIN ? null : Array.from(text).slice(0, GAME_SEARCH_MAX).join('')
}
