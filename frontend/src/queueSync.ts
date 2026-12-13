import type { QueueSync } from '@/api/types'

/**
 * Whom or what a sync is about: the account's name, the name it is added under, the profile as entered, or the game.
 * null for a game without a name in the database; the page shows its app id then.
 */
export function syncName(sync: QueueSync): string | null {
  if (sync.kind === 'game') return sync.game_name
  return sync.account?.name ?? sync.new_account_name ?? sync.external_id
}
