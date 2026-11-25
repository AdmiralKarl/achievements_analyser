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

/** One achievement in GET /api/stats/games/global-percentage-summary; name in the requested language, else English */
export interface AchievementPercent {
  api_name: string
  name: string | null
  global_percent: number
}

/**
 * GET /api/stats/games/global-percentage-summary?lang=<Language> (web/stats.py)
 * One entry per game with at least one not archived achievement, sorted by app_id. Percentages are 0–100.
 */
export interface GamePercentageSummary {
  app_id: number
  name: string | null
  achievement_count: number
  average: number
  rarest: AchievementPercent
  most_common: AchievementPercent
}
