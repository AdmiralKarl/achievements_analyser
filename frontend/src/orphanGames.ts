/** Orphans of "Dead data" (GET /api/admin/queue/hidden-data) */
import type { HiddenData, OrphanGame } from '@/api/types'

/** The hidden accounts that own the game, in the order of its ids; null unless admin */
export function ownersOf(game: OrphanGame, accounts: readonly HiddenData[]): HiddenData[] | null {
  if (game.hidden_owner_ids === null) return null
  const byId = new Map(accounts.map((account) => [account.account_id, account]))
  return game.hidden_owner_ids.flatMap((id) => byId.get(id) ?? [])
}
