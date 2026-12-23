import type { RouteLocationRaw } from 'vue-router'

/**
 * Whose achievements a page is about: a stored group or a comparison, i.e. players that are in no group together and
 * only named in the address. Written as in the addresses of the pages and of the API: ?group=3 or ?members=7,8.
 * `members` is passed on as it is; the API says if something is wrong with it.
 */
export type GroupChoice = { group: string } | { members: string }

export const choiceOfGroup = (groupId: number): GroupChoice => ({ group: String(groupId) })
export const choiceOfMembers = (accountIds: readonly number[]): GroupChoice => ({ members: accountIds.join(',') })

/** The same analyses exist for both (docs/conventions.md §12): /api/groups/3/<analysis> and /api/groups/compare/<analysis>?members=7,8 */
export function groupApiPath(choice: GroupChoice, analysis = '', params: Record<string, string> = {}): string {
  const base = 'group' in choice ? `/api/groups/${encodeURIComponent(choice.group)}` : '/api/groups/compare'
  const query = new URLSearchParams('group' in choice ? params : { members: choice.members, ...params }).toString()
  return `${base}${analysis && `/${analysis}`}${query && `?${query}`}`
}

/** An analysis over all players, only for those of `choice` if there is one (docs/conventions.md §12): /api/stats/accounts/progress?group=3 */
export const filteredApiPath = (path: string, choice: GroupChoice | null): string =>
  choice === null ? path : `${path}?${new URLSearchParams(choice).toString()}`

/** Sub-pages of a group and of a comparison */
export const GROUP_PAGES = ['overview', 'players', 'games', 'progress'] as const
export type GroupPage = (typeof GROUP_PAGES)[number]

/** A page of the group or comparison */
export function groupRoute(choice: GroupChoice, page: GroupPage = 'overview'): RouteLocationRaw {
  return 'group' in choice ? { name: `group-${page}`, params: { id: choice.group } } : { name: `comparison-${page}`, query: { members: choice.members } }
}
