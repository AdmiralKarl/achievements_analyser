/** What the parts of a list of games share (GameList, GameViewSwitch) */

import type { AccountGame } from '@/api/types'

export const GAME_LIST_VIEWS = ['table', 'rows', 'tiles'] as const
export type GameListView = (typeof GAME_LIST_VIEWS)[number]

/** What GameList shows of every game; the rest comes from the page */
export type ListedGame = Pick<AccountGame, 'app_id' | 'name' | 'name_english' | 'header_url'>
