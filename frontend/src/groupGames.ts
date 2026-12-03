import type { GroupGame } from '@/api/types'

/** Shares of a game's achievements, 0 to 1 */
export interface JointProgress {
  /** What the group reached together: an achievement counts as soon as one member has it */
  joint: number
  /** What the member with the most achievements has alone */
  best: number
}

/** null: unknown, nobody's achievements were fetched */
export function jointProgress(game: Pick<GroupGame, 'achievements' | 'unlocked' | 'members'>): JointProgress | null {
  if (game.unlocked === null || game.achievements === 0) return null
  const best = Math.max(0, ...game.members.map((member) => member.unlocked ?? 0))
  return { joint: game.unlocked / game.achievements, best: best / game.achievements }
}

/** What a group reached together in one game, on the game's page */
export interface TogetherProgress {
  unlocked: number
  progress: JointProgress
  playtimeMinutes: number
}
