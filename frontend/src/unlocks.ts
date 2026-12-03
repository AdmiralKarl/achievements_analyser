import type { GameOwner } from '@/api/types'

/**
 * Whether the achievement is unlocked; false if the unlocks are unknown. Not with `in`: every object also has names such
 * as "constructor" and "toString", and an achievement may be called that.
 */
export const hasUnlocked = (unlocks: GameOwner['unlocks'], apiName: string): boolean => unlocks !== null && Object.hasOwn(unlocks, apiName)
