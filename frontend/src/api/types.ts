/**
 * Answers of the API, kept by hand in sync with the Python side (docs/conventions.md §12).
 * Field names are snake_case, as the API sends them.
 */

/** AppType in core/game_enums.py */
export type AppType = 'game' | 'demo' | 'mod' | 'software' | 'beta'

/** GET /api/stats/overview (web/views/stats_views.py) */
export interface StatsOverview {
  games: { total: number; with_achievements: number }
  /** rare: below 10 % (RARE_BELOW in database/queries/listed_achievements.py) */
  achievements: { total: number; rare: number }
  accounts: number
  /** Stored groups of players */
  groups: number
}

/**
 * GET /api/stats/achievements/global-percentage-distribution (web/views/stats_views.py)
 * counts[i]: not archived achievements with a global percentage of i * bin_width; 100 % is in the last bin. bin_width is
 * 0.1, as fine as Steam's values.
 */
export interface PercentageHistogram {
  bin_width: number
  counts: number[]
}

/**
 * GET /api/accounts/<id>/stats/achievements/global-percentage-distribution (web/views/accounts_views.py)
 * Bins as in PercentageHistogram, unlocked and open achievements apart, the open ones in the started games and in
 * all of them. The lists are empty for a private profile.
 */
export interface AccountPercentageHistogram {
  bin_width: number
  unlocked: number[]
  open_started: number[]
  open_all: number[]
}

/** One achievement in GET /api/stats/games/summary; name in the requested language, else English */
export interface AchievementPercent {
  api_name: string
  name: string | null
  global_percent: number
}

/**
 * One entry of GET /api/stats/games/summary?lang=<Language> (web/views/stats_views.py): every game, sorted by app_id. name is in the
 * requested language, else English.
 */
export interface GameSummary {
  app_id: number
  name: string | null
  name_english: string | null
  header_url: string | null
  app_type: AppType
  /** Without archived ones */
  achievements: number
  /** Our public accounts that own it */
  owners: number
  /** Global percentages of its achievements, 0–100; null without achievements */
  percentages: { average: number; rarest: AchievementPercent; most_common: AchievementPercent } | null
}

/** AccountVisibility in core/account_enums.py: what a stranger sees of the account on the platform; unknown counts like hidden */
export type AccountVisibility = 'public' | 'profile_private' | 'game_details_hidden' | 'unknown'

/** AchievementsStatus in core/account_enums.py: outcome of the last attempt to fetch the unlocks of an owned game */
export type AchievementsStatus = 'pending' | 'fetched' | 'hidden' | 'schema_outdated'

/** One entry of GET /api/accounts, sorted by id, and GET /api/accounts/<id> (web/views/accounts_views.py) */
export interface AccountInfo {
  account_id: number
  platform: 'steam'
  /** The platform's id, for Steam the SteamID64 */
  external_id: string
  name: string
  display_name: string
  avatar_url: string | null
  visibility: AccountVisibility
  /** Whether the account's pages show its stored data to the caller: public, or the caller is admin */
  data_shown: boolean
  /** ISO 8601 */
  last_fetched_at: string
}

/**
 * One entry of GET /api/stats/accounts/progress (web/views/stats_views.py): the figures of a public account.
 * Only games with fetched unlocks count (docs/conventions.md §12); not_counted_games says how many games with
 * achievements are left out. Percentages are 0–100.
 */
export interface AccountFigures {
  account_id: number
  games_with_achievements: number
  unlocked_achievements: number
  /** Mean completion per game over the games with at least one unlock (as Steam); null without any unlock */
  average_completion: number | null
  perfect_games: number
  not_counted_games: number
}

/** An unlocked achievement in the key figures of a profile; names in the requested language, else English */
export interface UnlockedAchievementName {
  app_id: number
  api_name: string
  name: string | null
  game_name: string | null
  icon_url: string
}

/**
 * GET /api/accounts/<id>/stats/overview?lang=<Language> (web/views/accounts_views.py)
 * Every field is null for a private profile. Percentages are 0–100.
 */
export interface AccountOverview {
  games: {
    total: number
    with_achievements: number
    without_achievements: number
    /** Only games with achievements */
    by_status: Record<AchievementsStatus, number>
    /** Games with achievements whose unlocks were fetched at least once: they count towards the figures */
    counted: number
    /** Never fetched: left out of every figure */
    not_counted: number
  } | null
  /**
   * average: mean completion per game over the started games (as Steam); average_all: over all counted games, also
   * those without an unlock (null without counted games)
   */
  completion: { average: number | null; started_games: number; average_all: number | null } | null
  achievements: { unlocked: number; total: number } | null
  perfect_games: number | null
  /** null without any unlock. achievement is only named if no other unlock shares the lowest percentage. */
  rarest: {
    global_percent: number
    count: number
    achievement: UnlockedAchievementName | null
  } | null
  /** Mean global percentage of all unlocks; null without any unlock */
  average_rarity: number | null
  /**
   * The latest unlock with a known time; null without one. Of several at the same time (count) the rarest is named,
   * ties by app id and api name.
   */
  last_unlock: {
    /** ISO 8601 */
    unlocked_at: string
    count: number
    achievement: UnlockedAchievementName
  } | null
}

/**
 * One entry of GET /api/accounts/<id>/games?lang=<Language> (web/views/accounts_views.py): every owned game, sorted by
 * app id; empty for a private profile. Searching, filtering and sorting happen in the browser (docs/conventions.md §12).
 */
export interface AccountGame {
  app_id: number
  /** In the requested language, else English; null only if the database has neither */
  name: string | null
  name_english: string | null
  header_url: string | null
  playtime_minutes: number
  achievements_status: AchievementsStatus
  /** Not archived achievements of the game; 0: a game without achievements */
  achievements: number
  /** null while the unlocks were never fetched: unknown, not 0. After an earlier fetch the state of that fetch. */
  unlocked: number | null
  /** ISO 8601; null also if Steam gave no time */
  last_unlocked_at: string | null
}

/**
 * A player account the logged-in web user linked: "accounts" in GET /api/me and the answer of every write to
 * /api/me/accounts (web/views/me_views.py), in the order they were linked. At most one has is_main.
 * A link proves nothing and grants no rights.
 */
export interface LinkedAccount {
  account_id: number
  platform: 'steam'
  external_id: string
  name: string
  display_name: string
  avatar_url: string | null
  is_main: boolean
  visibility: AccountVisibility
}

/** GET /api/me/freshness (web/views/me_views.py): how many seconds sensitive changes still need no password prompt; 0 = ask */
export interface Freshness {
  fresh_seconds: number
}

/**
 * The set of an achievement in a list, null for the default set. With dlc_app_id it is a DLC, otherwise a
 * category of the base game (Portal 2: single player / coop).
 */
export interface SetLabel {
  set_id: number
  name: string | null
  dlc_app_id: number | null
}

/** An achievement without its game, where the game stands beside it (AchievementWithoutGame in api_dto/achievement_list_dto.py) */
export interface AchievementWithoutGame {
  api_name: string
  name: string | null
  description: string | null
  /** Steam hides the description until unlocked */
  hidden: boolean
  icon_url: string
  icon_gray_url: string
  /** 0–100 */
  global_percent: number
  achievement_set: SetLabel | null
}

/** One achievement in a list (ListedAchievement in api_dto/achievement_list_dto.py). Texts in the requested language, else English. */
export interface ListedAchievement extends AchievementWithoutGame {
  app_id: number
  game_name: string | null
  header_url: string | null
}

/** An achievement of a group in the unlock feed; the group names its game */
export type FeedAchievement = AchievementWithoutGame & { unlocked_at: string }

/**
 * GET /api/accounts/<id>/stats/achievements/open (web/views/accounts_views.py), paged by the server, most common first.
 * total counts the rows after per_game. owners: our public accounts that started the game; have: how many of them
 * have it (the counter "k of n").
 */
export interface OpenAchievementPage {
  items: (ListedAchievement & { owners: number; have: number })[]
  total: number
  page: number
  page_size: number
  /** Games with achievements whose unlocks were never fetched (docs/conventions.md §12); null for a private profile */
  not_counted_games: number | null
}

/**
 * GET /api/accounts/<id>/stats/achievements/rarest (web/views/accounts_views.py), paged by the server, rarest first.
 * total counts the rows after the filters; owners and have as in OpenAchievementPage.
 */
export interface AccountRarestPage {
  /** unlocked_at: ISO 8601, null if Steam gave no time */
  items: (ListedAchievement & { unlocked_at: string | null; owners: number; have: number })[]
  total: number
  page: number
  page_size: number
  /** Games with achievements whose unlocks were never fetched (docs/conventions.md §12); null for a private profile */
  not_counted_games: number | null
}

/**
 * GET /api/achievements/search (web/views/achievements_views.py), paged by the server, best hits first. total and games count the
 * hits of all pages and the games they belong to; owners and have as in OpenAchievementPage.
 */
export interface AchievementSearchPage {
  items: (ListedAchievement & {
    name_english: string | null
    /** The best hit. name_english: the English name, which is not the one shown */
    found_in: 'name' | 'name_english' | 'description'
    owners: number
    have: number
  })[]
  total: number
  games: number
  page: number
  page_size: number
}

/** An account that has an achievement */
export interface UnlockingAccount {
  account_id: number
  name: string
  avatar_url: string | null
  /** ISO 8601, null if Steam gave no time */
  unlocked_at: string | null
}

export interface RarestAchievement extends ListedAchievement {
  /** Public accounts that have it, earliest first */
  unlocked_by: UnlockingAccount[]
  /** Public accounts that started the game */
  owners: number
}

/** GET /api/stats/achievements/rarest (web/views/stats_views.py): a top list of at most 200 rows */
export interface RarestAchievementList {
  items: RarestAchievement[]
  has_more: boolean
  /** Owned games of public accounts whose unlocks were never fetched (docs/conventions.md §12) */
  not_counted_games: number
}

/** The global percentages (AchievementListRepository.RARE_LIMITS) below which unlocks are counted */
export type RareLimit = '1' | '5' | '10'

export interface AccountRareUnlocks {
  account_id: number
  name: string
  avatar_url: string | null
  /** Global percentage of the account's rarest unlock; null without any unlock */
  lowest_percent: number | null
  below: Record<RareLimit, number>
}

/** GET /api/stats/accounts/rare-unlocks (web/views/stats_views.py): every public account with known unlocks, by name */
export interface RareUnlocks {
  accounts: AccountRareUnlocks[]
  /** Different achievements over all accounts */
  achievements_below: Record<RareLimit, number>
  not_counted_games: number
}

/** An account lacking an achievement in a game it started */
export interface MissingAccount {
  account_id: number
  name: string
  avatar_url: string | null
  playtime_minutes: number
}

export interface MissedAchievement extends ListedAchievement {
  /** Most playtime first */
  missing: MissingAccount[]
  /** Public accounts that started the game; owners - missing.length have the achievement */
  owners: number
}

/** GET /api/stats/achievements/missed (web/views/stats_views.py): a top list of at most 200 rows */
export interface MissedAchievementList {
  items: MissedAchievement[]
  has_more: boolean
  /** Owned games of public accounts whose unlocks were never fetched (docs/conventions.md §12) */
  not_counted_games: number
}

/**
 * One entry of GET /api/games?lang=<Language> (web/views/games_views.py): a game with achievements. name is in the requested
 * language, else English; both are null if the database has neither.
 */
export interface GameNames {
  app_id: number
  name: string | null
  name_english: string | null
}

/**
 * GET /api/games/<app_id>?lang=<Language> (web/views/games_views.py): the game page, its head and every set. Release dates as ISO 8601: during
 * early access release_date is its start; after it, release_date is the full release and original_release_date the
 * start of early access (if Steam knows it). Archived achievements count nowhere, only their number is given.
 */
export interface GameHead {
  app_id: number
  name: string | null
  header_url: string | null
  app_type: AppType
  release_date: string | null
  original_release_date: string | null
  is_early_access: boolean
  achievements: {
    total: number
    archived: number
    /** Sets with at least one not archived achievement */
    sets: number
    /** 0–100; null without achievements */
    average_percent: number | null
    /** null without achievements; api_name only if no other shares the lowest percentage, its texts are in sets */
    rarest: { global_percent: number; count: number; api_name: string | null } | null
  }
  sets: GameAchievementSet[]
}

/** One achievement in GameHead.sets; texts in the requested language, else English */
export interface GameAchievement {
  api_name: string
  name: string | null
  description: string | null
  hidden: boolean
  icon_url: string
  icon_gray_url: string
  /** 0–100 */
  global_percent: number
}

/**
 * One set in GameHead.sets, the sets in Steam's order, each with its not
 * archived achievements in Steam's order. set_id 0 is the default set (no name); with dlc_app_id a DLC, otherwise a
 * category of the base game.
 */
export interface GameAchievementSet {
  set_id: number
  name: string | null
  dlc_app_id: number | null
  achievements: GameAchievement[]
}

/**
 * One entry of GET /api/games/<app_id>/accounts (web/views/games_views.py): a public account owning the game, by name.
 * unlocks maps api_name → time (ISO 8601, null if Steam gave none); null while never fetched (docs/conventions.md §12).
 */
export interface GameOwner {
  account_id: number
  name: string
  avatar_url: string | null
  playtime_minutes: number
  achievements_status: AchievementsStatus
  unlocks: Record<string, string | null> | null
}

/**
 * One entry of GET /api/games/<app_id>/achievements/<api_name>/accounts (web/views/games_views.py): a public account that started
 * the game, by name. unlocked_at is null if not unlocked or if Steam gave no time.
 */
export interface AchievementAccount {
  account_id: number
  name: string
  avatar_url: string | null
  playtime_minutes: number
  unlocked: boolean
  /** ISO 8601 */
  unlocked_at: string | null
}

/** A calendar day ("2026-12-01") in the time zone asked for (?tz=) and how many achievements were unlocked on it */
export interface DayCount {
  day: string
  count: number
}

/** What one account unlocked in one game on one day (UnlockGroup in api_dto/unlock_feed_dto.py); count and the others cover all of it */
export interface UnlockGroup {
  /** Only in the feed over all accounts */
  account?: { account_id: number; name: string; avatar_url: string | null }
  app_id: number
  game_name: string | null
  header_url: string | null
  day: string
  count: number
  /** 0–100 */
  rarest_percent: number
  /** ISO 8601 */
  first_unlocked_at: string
  /** ISO 8601 */
  last_unlocked_at: string
  /** Latest first, at most 100: a larger group only names its latest ones */
  achievements: FeedAchievement[]
}

/**
 * GET /api/stats/unlocks/recent (web/views/stats_views.py) and GET /api/accounts/<id>/stats/unlocks/recent (web/views/accounts_views.py),
 * paged by the server, latest first. A page counts groups (total, page_size), not achievements.
 */
export interface UnlockFeedPage {
  items: UnlockGroup[]
  /** The days of this page with all their unlocks that match the filters, also those on other pages */
  days: DayCount[]
  total: number
  page: number
  page_size: number
  /** Unlocks over all pages; null for a private profile */
  unlocks: number | null
  /**
   * Unlocks that match the filters, but are not in the list because Steam gave no time; does not depend on the period.
   * null for a private profile
   */
  undated: number | null
  /** Games with achievements whose unlocks were never fetched (docs/conventions.md §12); null for a private profile */
  not_counted_games: number | null
}

/** GET /api/accounts/<id>/stats/unlocks/per-day (web/views/accounts_views.py); no days and null for a private profile */
export interface UnlocksPerDay {
  /** Only days with unlocks, earliest first */
  days: DayCount[]
  /** Unlocks without a time */
  undated: number | null
  not_counted_games: number | null
}

/** Why a member of a group counts in no figure and no list */
export type LeftOut = Exclude<AccountVisibility, 'public'>

/** GET /api/groups/<id> and /api/groups/compare?members=7,8 (web/views/groups_views.py), also the answer to creating and changing one */
export interface Group {
  /** null for a comparison, which is not stored; so is the name */
  group_id: number | null
  name: string | null
  /** By name */
  members: {
    account_id: number
    name: string
    avatar_url: string | null
    /** null for everyone who counts */
    left_out: LeftOut | null
  }[]
}

export type GroupMember = Group['members'][number]

/**
 * One entry of GET /api/groups/<id>/games?lang=<Language> and /api/groups/compare/games (web/views/groups_views.py): a game with
 * achievements that at least two counted members own
 */
export interface GroupGame {
  app_id: number
  /** In the requested language, else English */
  name: string | null
  name_english: string | null
  header_url: string | null
  achievements: number
  /** Reached together; null if nobody's unlocks are known */
  unlocked: number | null
  /** The counted members who own the game; unlocked is null if it was never fetched */
  members: { account_id: number; unlocked: number | null }[]
}

/**
 * What the members of a group reached together in the games with achievements that at least two of them own. An achievement is
 * reached as soon as one has it.
 */
export type GroupFigures =
  | {
      /** complemented: games in which no member alone has everything the group has */
      games: { total: number; owned_by_all: number; complemented: number }
      /** Of the group as if it were one person */
      completion: NonNullable<AccountOverview['completion']>
      achievements: { unlocked: number; total: number }
      /** only_together: of those, the games no member completed alone */
      perfect_games: { total: number; only_together: number }
      /** Games in which nobody's unlocks were ever fetched (docs/conventions.md §12); only `games` counts them */
      not_counted_games: number
    }
  /** Fewer than two members count */
  | { games: null; completion: null; achievements: null; perfect_games: null; not_counted_games: null }

/**
 * GET /api/groups/<id>/stats/overview?lang=<Language> and /api/groups/compare/stats/overview (web/views/groups_views.py): the
 * figures and the most notable unlocks in the same games
 */
export type GroupOverview = GroupFigures & {
  /** null without any unlock. count: different achievements; account_ids: the members who have at least one of them */
  rarest: (NonNullable<AccountOverview['rarest']> & { account_ids: number[] }) | null
  /** Of any member, also of an achievement another one already had; null without an unlock with a known time */
  last_unlock: (NonNullable<AccountOverview['last_unlock']> & { account_id: number }) | null
}

/** One entry of GET /api/groups (web/views/groups_views.py), with the figures of the group */
export type GroupListEntry = GroupFigures & {
  group_id: number
  name: string
  members: { account_id: number; name: string; avatar_url: string | null }[]
}

/**
 * The counts of one game on every day one of them changed, from the first unlock on; each holds until the next day.
 * All lists have the length of `days`.
 */
export interface GameSteps {
  app_id: number
  /** The earliest first */
  days: string[]
  /** An unlock without a time counts from the first one with a time in the same game, else of all games */
  unlocked: number[]
  /** Without the unlocks that may have come later */
  unlocked_at_least: number[]
  /** With the unlocks that may have come earlier */
  unlocked_at_most: number[]
  /** That existed by then, as far as it is known */
  achievements: number[]
  /** Without those of unknown age that may have come later */
  achievements_at_least: number[]
}

/** One account, or a group as if it were one person */
export interface CompletionLine {
  /** null for the group */
  account_id: number | null
  /** In `games` of CompletionHistory, with and without a time */
  unlocks: number
  /** Empty if no unlock has a time: there is no history then */
  games: GameSteps[]
}

/** What added achievements to a game, for the days in GameSteps on which their number grows */
export interface AddedAchievements {
  day: string
  /** Of the update or the DLC */
  name: string
}

export interface CompletionGame {
  app_id: number
  name: string | null
  /** Nothing tells their age, they count from the game's release */
  undated_achievements: number
  /** Unlocks without a time, of all accounts in the answer */
  undated_unlocks: number
  /** The earliest first */
  added: AddedAchievements[]
}

/**
 * GET /api/accounts/<id>/stats/completion/history (web/views/accounts_views.py), the same for a group and a comparison
 * (web/views/groups_views.py). All dates are days in UTC ("2026-12-01"). Of a private account and of a group with fewer
 * than two counted members the lists are empty.
 */
export interface CompletionHistory {
  /** A completion that may be off by more percentage points counts as uncertain */
  uncertain_points: number
  /** Every started game, by app id */
  games: CompletionGame[]
  /** The accounts by id, then the group */
  lines: CompletionLine[]
  /** Unlocks never fetched; null without lines */
  not_counted_games: number | null
}

/** GET /api/stats/unlocks/summary (web/views/stats_views.py): all public accounts together */
export interface UnlocksSummary {
  /** Unlocks of the last `days` days */
  recent: { days: number; unlocks: number }
  /** Different achievements below this global percentage that at least one account has */
  rare: { below: number; achievements: number }
  /** The latest sync of an account (ISO 8601); null without accounts */
  last_fetched_at: string | null
}

/** RoleName in core/user_enums.py */
export type Role = 'admin' | 'user_manager' | 'queue_manager'

/** One entry of GET /api/admin/users (web/views/admin_users_views.py) */
export interface ManagedUser {
  user_id: number
  username: string
  roles: Role[]
  active: boolean
  /** null once the lock has ended */
  locked_until: string | null
  created_at: string
  accounts: { account_id: number; name: string }[]
  groups: { group_id: number; name: string }[]
  /** Why the logged-in user may not manage this one; null if they may */
  not_manageable: 'admin' | 'has_role' | null
}

/** GET /api/admin/users */
export interface UserList {
  users: ManagedUser[]
  /** The roles the logged-in user may give */
  grantable_roles: Role[]
}

/** GET /api/admin/queue/workers (web/views/admin_queue_views.py) */
export interface QueueWorkers {
  /** The workers that answer and take account syncs; null if the queue cannot be reached */
  workers: { name: string; queues: string[]; busy: number; slots: number }[] | null
  /** Tasks per queue not yet taken by a worker; null as for workers */
  waiting_tasks: Record<string, number> | null
}

/** GET /api/admin/queue/overview (web/views/admin_queue_views.py) */
export interface QueueOverview {
  /** null if the rate limit cannot be read */
  steam: { calls_today: number; daily_warning: number; cooldown_until: string | null } | null
  /** Syncs that ended in the last 24 hours */
  last_day: { ended: number; with_failed_games: number; failed: number }
}

/** GET /api/admin/queue/database-size (web/views/admin_queue_views.py) */
export interface DatabaseSize {
  /** More than the tables together: also the system tables of PostgreSQL */
  total_bytes: number
  /** The largest first */
  tables: TableSize[]
}

export interface TableSize {
  name: string
  /** With its indexes */
  total_bytes: number
  /** As of the last VACUUM or ANALYZE; null before the first */
  estimated_rows: number | null
}

/** A row of the sync table (QueueSync in api_dto/queue_dto.py): an account sync, a single game, all games or the percentages */
export interface QueueSync {
  sync_id: number
  kind: 'account' | 'game' | 'all_games' | 'percentages'
  status: 'waiting' | 'running' | 'finished' | 'failed' | 'aborted' | 'cancelled'
  trigger: 'manual' | 'schedule'
  /** Username; null for the schedule or a deleted user */
  requested_by: string | null
  /** null for games, and for an account not yet saved or deleted since */
  account: { account_id: number; name: string; visibility: AccountVisibility } | null
  /** As entered: SteamID64 or profile link; only accounts */
  external_id: string | null
  /** Only for an account added by hand */
  new_account_name: string | null
  /** Only a single game */
  app_id: number | null
  game_name: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  /** Games of the sync, known once it is planned */
  planned: number
  done: number
  imported: number
  updated: number
  linked: number
  skipped: number
  hidden: number
  failed: number
  /** Games to import; one more for each game imported again */
  planned_imports: number
  imports_done: number
  /** Games to link; one less for each game whose import was skipped or failed */
  planned_links: number
  links_done: number
  /** Why the sync itself failed, was aborted or cancelled */
  error: string | null
  failed_games: { app_id: number; name: string | null; reason: string }[]
}

/** GET /api/admin/queue/syncs/active */
export interface ActiveSyncs {
  running: QueueSync[]
  /** In the order they start: single games, then account syncs and all games by hand, then by schedule */
  waiting: QueueSync[]
}

/** GET /api/admin/queue/games/import: what an import of all games takes */
export interface AllGamesEffort {
  /** Stored games, without skipped apps */
  games: number
  /** At least, if the calls to Steam only wait for the rate limit */
  seconds: number
}

/** GET /api/admin/queue/accounts: every stored account with the state of its syncs */
export interface QueuePlayer {
  account_id: number
  name: string
  external_id: string
  visibility: AccountVisibility
  /** Stored games, also of an account that hides them now */
  games: number
  /** Last sync that reached Steam */
  last_fetched_at: string
  /** Last finished sync plus interval_hours; null: due at the next run of the schedule */
  next_sync_at: string | null
}

/** A game of GET /api/admin/queue/games, also an app the import skipped or that never got stored */
export interface QueueGame {
  app_id: number
  /** null for an app that was never stored */
  name: string | null
  achievements: number | null
  /** How many of them have an entered available-since date; null if not stored */
  entered_dates: number | null
  /** How many of these are after the first unlock of any stored account; null if not stored */
  doubtful_dates: number | null
  /** Last import or check; null if it never succeeded */
  fetched_at: string | null
  /** failed: the last import failed, reason is the error; skipped: not stored, reason is a SkipReason */
  problem: { kind: 'failed' | 'skipped'; reason: string; detail: string | null } | null
}

export interface QueueGamePage {
  items: QueueGame[]
  total: number
  page: number
  page_size: number
  /** Without search and filter */
  all_games: number
  /** Without search */
  with_problems: number
  /** Stored games with at least one; without search */
  with_achievements: number
  /** Those of them whose available-since dates are not all entered; without search */
  with_missing_dates: number
  /** Games with doubtful_dates; without search */
  with_doubtful_dates: number
}

/** An account that hides its games, with the count of what is stored of it */
export interface HiddenData {
  account_id: number
  name: string
  visibility: AccountVisibility
  /** null if the account was never seen showing its games */
  hidden_since: string | null
  /** Stored unlocks nobody is shown */
  unlocks: number
  visibility_checked_at: string | null
}

/** A group a deleted account leaves */
export interface TiedGroup {
  group_id: number
  name: string
  /** With the account */
  members: number
}

/** GET /api/admin/queue/accounts/<id>/ties: what goes with an account when it is deleted */
export interface AccountTies {
  account_id: number
  name: string
  /** Stored games it owns */
  games: number
  unlocks: number
  /** By name */
  groups: TiedGroup[]
  /** Usernames of the web users who linked the account, by name */
  linked_by: string[]
}

/** A stored game that no account showing its games owns */
export interface OrphanGame {
  app_id: number
  name: string | null
  name_english: string | null
  header_url: string | null
  /** Not archived */
  achievements: number
  /** Last import */
  fetched_at: string
  /** Accounts that own it but hide their games; 0: no stored account owns it, e.g. its owners were deleted */
  hidden_owners: number
  /** These accounts, all in HiddenDataOverview.accounts; null unless admin */
  hidden_owner_ids: number[] | null
}

/** DELETE /api/admin/queue/orphans */
export interface OrphansDeleted {
  /** Games no account owned */
  deleted: number
}

/** GET /api/admin/queue/hidden-data */
export interface HiddenDataOverview {
  accounts: HiddenData[]
  /** Stored games that no account showing its games owns */
  orphans: OrphanGame[]
}

/** An update of a game that added achievements, entered by a user. All dates here are days in UTC ("2026-12-01"). */
export interface GameUpdate {
  update_id: number
  available_since: string
  name: string | null
  /** Free text, may be a link */
  source: string | null
}

export interface DatedSet {
  /** 0 is the default set (name "") */
  set_id: number
  name: string | null
  /** null for the default set and categories of the base game */
  dlc_app_id: number | null
  dlc_release: string | null
}

export type AvailableSinceBasis = 'entered' | 'dlc_release' | 'first_seen' | 'game_release' | 'first_unlock'

export interface DatedAchievement {
  api_name: string
  name: string | null
  description: string | null
  icon_url: string
  set_id: number
  /** null without an entered date */
  update_id: number | null
  /** null if it was there when the game was first imported */
  first_seen: string | null
  /** Of all stored accounts, private ones too */
  first_unlock: string | null
  /** null if no date is known at all */
  available_since: string | null
  basis: AvailableSinceBasis | null
  /** Nothing tells the achievement's age; available_since is only a stopgap */
  undated: boolean
}

/** GET /api/admin/queue/games/<app_id>/available-since */
export interface GameAvailableSince {
  app_id: number
  name: string | null
  /** The start of early access, if the store tells it */
  game_release: string | null
  /** Only those of the achievements below */
  sets: DatedSet[]
  /** The newest first */
  updates: GameUpdate[]
  /** In Steam's order, across the sets */
  achievements: DatedAchievement[]
}
