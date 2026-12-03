import type { Account } from '@/api/types'

/**
 * Whether the account's unlocks can be in a list over all players: private profiles and those hiding every achievement
 * never are (server side, CONVENTIONS.md §12), so choosing them there would always show nothing.
 */
export function showsAchievements(account: Pick<Account, 'is_public' | 'hides_achievements'>): boolean {
  return account.is_public && !account.hides_achievements
}
