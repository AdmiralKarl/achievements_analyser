import type { AccountInfo } from '@/api/types'

/**
 * Whether the account's unlocks can be in a list over all players: only public ones are, for admin too (server side,
 * docs/conventions.md §12), so choosing another one there would always show nothing.
 */
export function showsAchievements(account: Pick<AccountInfo, 'visibility'>): boolean {
  return account.visibility === 'public'
}

/** Whether the account's pages show data that only admin sees */
export function shownToAdminOnly(account: Pick<AccountInfo, 'visibility' | 'data_shown'>): boolean {
  return account.data_shown && account.visibility !== 'public'
}
