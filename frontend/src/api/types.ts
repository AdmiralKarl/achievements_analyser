/**
 * Answers of the API, kept by hand in sync with the Python side (CONVENTIONS.md §12).
 * Field names are snake_case, as the API sends them.
 */

/** AppType in game_enums.py */
export type AppType = 'game' | 'demo' | 'mod' | 'software' | 'beta'

/** GET /api/stats/overview (web/stats.py) */
export interface StatsOverview {
  games: {
    total: number
    with_achievements: number
    without_achievements: number
    by_app_type: Record<AppType, number>
  }
  achievements: { total: number }
  accounts: { total: number }
}

/**
 * GET /api/stats/achievements/global-percentage-distribution (web/stats.py)
 * counts[i]: not archived achievements with i * bin_width <= global percent < (i + 1) * bin_width; 100 % is in the last bin.
 */
export interface PercentageDistribution {
  bin_width: number
  counts: number[]
}
