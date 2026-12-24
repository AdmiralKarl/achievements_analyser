# Server API

Every endpoint of the web server: who may call it, what it takes and what it does on the server.

This file is maintained by hand. **If it disagrees with the code, the code is right.**

- **Checked by a test** (`tests/web/test_api_docs.py`): the columns Endpoint, Method and Access, and that without a login only the `PUBLIC` endpoints answer.
- **Not checked:** everything else, in particular Arguments, Effect on the server and additions such as `fresh login`. Read the code before you rely on them.

`flask --app achievements_analyser.web.app access` lists the endpoints with their access straight from the code.

The column Answer names the class in `achievements_analyser/api_dto/` that describes the JSON of a successful answer, `[X]` for a list of them. What is special about a field is noted at the field.

## How to read the tables

**Access**

| Value | Meaning |
|---|---|
| `PUBLIC` | no login |
| `USER` | logged in, no role needed |
| `USER_MANAGER` | logged in with the role `user_manager` or `admin`, otherwise `403` |
| `QUEUE_MANAGER` | logged in with the role `queue_manager` or `admin`, otherwise `403` |

- The login is a session cookie. Without it every path under `/api` answers `401`, also paths that do not exist. Only `/api/auth/login` is open.
- `fresh login` means that the password was entered within the last 10 minutes (at the login or with `POST /api/auth/verify`), otherwise the answer is `403` with the code `reauth_required`. Not `401`: that would mean the session has ended.
- Every `POST`, `PUT`, `PATCH` and `DELETE` also needs the CSRF token in the header `X-XSRF-Token`. `GET /api/auth/login` hands it out.

**Arguments**

- *Path* arguments are in the endpoint itself. *Query* arguments follow the `?`. *Body* arguments are sent as a JSON object of at most 64 KB.
- Query arguments are optional unless they are marked as required. Body arguments are all required.
- These query arguments mean the same everywhere:

| Argument | Meaning | Default |
|---|---|---|
| `lang` | language of names and texts, e.g. `german` | `english` |
| `tz` | time zone in which days begin and end, e.g. `Europe/Berlin` | `UTC` |
| `page`, `page_size` | one page of a long list | `1`, `50` (at most 100) |
| `limit` | length of a top list | `100` (at most 200) |
| `account` | only games these accounts own, can be repeated up to 100 times | all games |
| `group` **or** `members` | only the members of a stored group (`group=3`) or of a comparison of 2 to 10 accounts (`members=7,8`) | all public accounts |
| `player` | only this account | all |
| `app_id` | only this game | all |
| `per_game`, `per_player` | at most this many rows per game or player, or `all` | see the table |
| `hide_dlc`, `rare`, `most_of_us`, `descriptions` | switches, `1` is on | `0` |

**Effect on the server**

| Value | Meaning |
|---|---|
| `READ` | only reads the database |
| `CREATE`, `UPDATE`, `DELETE` | writes to the named table |
| `SESSION` | changes the login session or its cookies |
| `FILE` | reads a file of the built frontend |
| `TASK` | puts a task into the task queue |
| `QUEUE` | asks the task queue and Redis: workers, waiting tasks, calls to Steam |

- `READ` is left out where an endpoint also writes.
- Every request with a session also reads `web_user` and its roles to check the login.

**Common status codes:** `400` invalid argument or CSRF token missing, `401` not logged in, `404` unknown id, `409` name taken, `413` body too large, `429` too many wrong passwords (`too_many_attempts`, the account is locked for a while). The shape of an error is described in `web/errors.py`.

## Login (`web/auth/security.py`, Flask-Security)

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose |
|---|---|---|---|---|---|
| `/api/auth/login` | GET | PUBLIC | – | SESSION: stores a CSRF token and sets the cookie `XSRF-TOKEN` | Get a CSRF token |
| `/api/auth/login` | POST | PUBLIC | Body: `username`, `password` | SESSION: starts the login<br>UPDATE `web_user`: counts wrong passwords, locks the user for 15 minutes after 5 of them, resets both after a successful login | Log in |
| `/api/auth/logout` | POST | USER | – | SESSION: ends the login<br>UPDATE `web_user`: new `fs_uniquifier`, which ends the user's sessions on every device | Log out |
| `/api/auth/change` | GET | USER | – | SESSION: stores a CSRF token | Form data of the password change, not used by the frontend |
| `/api/auth/change` | POST | USER | Body: `password`, `new_password`, `new_password_confirm` | UPDATE `web_user`: new password hash; a wrong current password counts as at the login, while locked the answer is `429`<br>SESSION: ends all other sessions of the user, this one stays logged in | Change the own password |
| `/api/auth/change-username` | GET | USER (fresh login) | – | SESSION: stores a CSRF token | Form data of the name change, not used by the frontend |
| `/api/auth/change-username` | POST | USER (fresh login) | Body: `username` | UPDATE `web_user`: new username; a name another user took meanwhile gives `409 name_taken`, a name taken before a `400` with `field_errors` | Change the own username |
| `/api/auth/verify` | GET | USER | – | SESSION: stores a CSRF token | Form data of the password check, not used by the frontend |
| `/api/auth/verify` | POST | USER | Body: `password` | SESSION: the login counts as fresh again<br>UPDATE `web_user`: wrong passwords count as at the login, while locked the answer is `429` | Enter the password again, before a change that needs a fresh login |

## The logged-in user (`web/views/me_views.py`)

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/me` | GET | USER | – | READ | Own name, roles and linked Steam accounts, each with its visibility (`LinkedAccount.visibility`, no exception for admin) | `Me` |
| `/api/me/freshness` | GET | USER | – | – | How many seconds the login still counts as fresh, so the frontend can ask for the password before a dialog opens | `Freshness` |
| `/api/me/accounts` | POST | USER | Body: `account_id` | CREATE `web_user_linked_account`, the first one becomes the main account. Nothing changes if it is linked already. | Link a Steam account | `[LinkedAccount]` afterwards, in the order they were linked; status `201`, `200` if it was linked already. Unknown account: `404`. |
| `/api/me/accounts/<account_id>` | PATCH | USER | Path: `account_id`<br>Body: `is_main` | UPDATE `web_user_linked_account`, also the old main account | Choose the main account, or none | `[LinkedAccount]` afterwards; `404` if not linked |
| `/api/me/accounts/<account_id>` | DELETE | USER | Path: `account_id` | DELETE `web_user_linked_account`, the account itself stays | Unlink a Steam account | `[LinkedAccount]` afterwards; `404` if not linked |

## Player accounts (`web/views/accounts_views.py`)

An account that is not public (`AccountInfo.visibility`) shows none of its stored data: lists are empty, figures `null`, `total` is `0`. Only the role `admin` sees the data on the account's own pages below (`AccountInfo.data_shown`). Lists and figures over all players and groups leave it out for everyone.

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/accounts` | GET | USER | – | READ | All accounts, without figures | `[AccountInfo]`, by id |
| `/api/accounts/<account_id>` | GET | USER | Path: `account_id` | READ | One account, without figures | `AccountInfo` |
| `/api/accounts/<account_id>/games` | GET | USER | Path: `account_id`<br>Query: `lang` | READ | Its games with progress | `[AccountGame]`, by app id; empty unless the account is public |
| `/api/accounts/<account_id>/stats/overview` | GET | USER | Path: `account_id`<br>Query: `lang` | READ | Key figures of the profile | `AccountOverview` |
| `/api/accounts/<account_id>/stats/completion/history` | GET | USER | Path: `account_id`<br>Query: `lang` | READ | How its average completion developed, as counts per game and day | `CompletionHistory`, one line. The last counts give the average of the overview. Days in UTC. Rules: `services/completion_history_service.py`. |
| `/api/accounts/<account_id>/stats/achievements/open` | GET | USER | Path: `account_id`<br>Query: `lang`, `page`, `page_size`, `games` (`started` or `all`, default `started`), `per_game` (default `all`), `app_id` | READ | Its open achievements, most common first | `OpenAchievementPage`. `per_game`: 1 to 1000 or `all`, not with `app_id`. Unknown `app_id`: `404`. |
| `/api/accounts/<account_id>/stats/achievements/rarest` | GET | USER | Path: `account_id`<br>Query: `lang`, `page`, `page_size`, `per_game` (default `all`), `app_id`, `hide_dlc` | READ | Its unlocked achievements, rarest first | `AccountRarestPage`, `per_game` and `app_id` as in `open` |
| `/api/accounts/<account_id>/stats/achievements/global-percentage-distribution` | GET | USER | Path: `account_id` | READ | Its achievements by global percentage, for the histogram | `AccountPercentageHistogram`. Empty lists unless the account is public. |
| `/api/accounts/<account_id>/stats/unlocks/recent` | GET | USER | Path: `account_id`<br>Query: `lang`, `tz`, `page`, `page_size`, `app_id`, `rare` and at most one period: `year`, `day` (`2026-12-01`) or `week` with `weekday` (1 = Monday) | READ | Its latest unlocks | `UnlockFeedPage`, the groups without `account`. Several periods, or only `week` or `weekday`: `400`. `undated` does not depend on the period. |
| `/api/accounts/<account_id>/stats/unlocks/per-day` | GET | USER | Path: `account_id`<br>Query: `tz` | READ | Its unlocks per day, for the calendar | `UnlocksPerDay` |
| `/api/accounts/<account_id>/stats/unlocks/undated` | GET | USER | Path: `account_id`<br>Query: `lang`, `page`, `page_size`, `app_id`, `rare` | READ | Its unlocks without a date | `AccountRarestPage`, `unlocked_at` always null |

## Games (`web/views/games_views.py`)

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/games` | GET | USER | Query: `lang` | READ | Names of all games with achievements, for the filters | `[GameNames]`, by app id |
| `/api/games/<app_id>` | GET | USER | Path: `app_id`<br>Query: `lang` | READ | The game page: head, figures and its achievements by set | `GameHead`, sets in Steam's order |
| `/api/games/<app_id>/accounts` | GET | USER | Path: `app_id`<br>Query: `group` or `members` | READ | Its owners with their unlocks | `[GameOwner]`, by name |
| `/api/games/<app_id>/achievements/<api_name>/accounts` | GET | USER | Path: `app_id`, `api_name`<br>Query: `group` or `members` | READ | Who has one achievement | `[AchievementAccount]`, by name; `404` also for an archived achievement |

## Groups and comparisons (`web/views/groups_views.py`)

Every logged-in user may create, change and delete every group. `compare` stands for a group that is not stored.

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/groups` | GET | USER | – | READ | All groups with their figures | `[GroupListEntry]`, by name |
| `/api/groups` | POST | USER | Body: `name`, `members` (list of 2 to 10 account ids) | CREATE `account_group`, `account_group_member` | Create a group | `Group`, status `201` |
| `/api/groups/<group_id>` | GET | USER | Path: `group_id` | READ | One group with its members | `Group` |
| `/api/groups/<group_id>` | PUT | USER | Path: `group_id`<br>Body: `name`, `members` (the complete new list) | UPDATE `account_group`<br>DELETE and CREATE `account_group_member`: all members are written anew | Change a group | `Group` |
| `/api/groups/<group_id>` | DELETE | USER | Path: `group_id` | DELETE `account_group`, its `account_group_member` rows go with it. The accounts stay. | Delete a group for everyone | status `204` |
| `/api/groups/<group_id>/games` | GET | USER | Path: `group_id`<br>Query: `lang` | READ | Games of the group with the progress of each member | `[GroupGame]` |
| `/api/groups/<group_id>/stats/overview` | GET | USER | Path: `group_id`<br>Query: `lang` | READ | What the group reached together, only over the games of the group | `GroupOverview` |
| `/api/groups/<group_id>/stats/completion/history` | GET | USER | Path: `group_id`<br>Query: `lang` | READ | How the completion of the members and of the group as one person developed, only over the games of the group | `CompletionHistory`, a line per counted member and one for the group. Empty lists with fewer than two counted members. |
| `/api/groups/compare` | GET | USER | Query: `members` (required) | READ | The compared accounts | `Group` |
| `/api/groups/compare/games` | GET | USER | Query: `members` (required), `lang` | READ | As for a group | `[GroupGame]` |
| `/api/groups/compare/stats/overview` | GET | USER | Query: `members` (required), `lang` | READ | As for a group | `GroupOverview` |
| `/api/groups/compare/stats/completion/history` | GET | USER | Query: `members` (required), `lang` | READ | As for a group | `CompletionHistory` |

## Achievements of all games (`web/views/achievements_views.py`)

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/achievements/search` | GET | USER | Query: `q` (required, 3 to 100 characters), `descriptions`, `app_id`, `lang`, `page`, `page_size`, `group` or `members` | READ | Achievements whose name (in `lang` or English) matches `q`, best hits first; with `descriptions` also those whose description contains it. Forgives typing errors in names. `group` and `members` do not change the hits, only who is counted as having them. | `AchievementSearchPage`; unknown `app_id`: `404` |

## Statistics over all accounts (`web/views/stats_views.py`)

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/stats/overview` | GET | USER | Query: `account` | READ | Number of games, achievements (also the rare ones), accounts and groups | `StatsOverview` |
| `/api/stats/achievements/global-percentage-distribution` | GET | USER | Query: `account` | READ | All achievements by global percentage, for the histogram | `PercentageHistogram` |
| `/api/stats/games/summary` | GET | USER | Query: `lang`, `account` | READ | All games with their number of achievements and of public owners, and their average, rarest and most common achievement | `[GameSummary]`, by app id |
| `/api/stats/achievements/missed` | GET | USER | Query: `lang`, `per_game` (default `3`), `per_player` (default `10`), `player`, `app_id`, `most_of_us`, `hide_dlc`, `limit`, `group` or `members` | READ | Common achievements some of our players lack | `MissedAchievementList`. Rules of the limits: `AchievementListRepository.missed_achievements`. Unknown `player` or `app_id`: `404`. `most_of_us` is a beta. |
| `/api/stats/achievements/rarest` | GET | USER | Query: `lang`, `per_game` (default `3`), `per_player` (default `10`), `player`, `app_id`, `hide_dlc`, `limit`, `group` or `members` | READ | The rarest achievements our players have | `RarestAchievementList`, order and limits: `AchievementListRepository.rarest_achievements` |
| `/api/stats/accounts/progress` | GET | USER | Query: `group` or `members` | READ | Figures of the list of players | `[AccountFigures]`, by id; only public accounts |
| `/api/stats/accounts/rare-unlocks` | GET | USER | Query: `group` or `members` | READ | Number of rare achievements per player | `RareUnlocks` |
| `/api/stats/unlocks/recent` | GET | USER | Query: `lang`, `tz`, `page`, `page_size`, `player`, `app_id`, `rare`, `group` or `members` | READ | Latest unlocks of all players | `UnlockFeedPage`. `rare`: only achievements below 10 %. |
| `/api/stats/unlocks/summary` | GET | USER | Query: `group` or `members` | READ | Figures of the tiles "Rarity" and "Activity" | `UnlocksSummary` |

## User management (`web/views/admin_users_views.py`)

Who may manage whom is decided in `services/user_admin_service.py`. `403 forbidden` for a user or role that is not the caller's to manage.

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/admin/users` | GET | USER_MANAGER | – | READ | All web users, whether the caller may manage each, and the roles the caller may grant | `UserList` |
| `/api/admin/users` | POST | USER_MANAGER (fresh login) | Body: `username`, `password`, `roles` (list of the roles in `grantable_roles`, may be empty) | CREATE `web_user`, `web_user_role` | Create a user with a start password | `ManagedUser`, status `201`; `409 name_taken` for a taken name |
| `/api/admin/users/<user_id>` | PATCH | USER_MANAGER (fresh login) | Path: `user_id`<br>Body: `roles` (the complete list afterwards, may be empty) and/or `active` | UPDATE `web_user_role`, `web_user`; deactivating ends all sessions of the user | Change the roles, deactivate or activate | `ManagedUser` |
| `/api/admin/users/<user_id>` | DELETE | USER_MANAGER (fresh login) | Path: `user_id` | DELETE `web_user`, with the groups the user created, their links and roles | Delete a user | status `204` |
| `/api/admin/users/<user_id>/password` | PUT | USER_MANAGER (fresh login) | Path: `user_id`<br>Body: `password` | UPDATE `web_user`: new hash, ends all sessions and the lock | Set a new start password | `ManagedUser` |
| `/api/admin/users/<user_id>/lock` | DELETE | USER_MANAGER (fresh login) | Path: `user_id` | UPDATE `web_user`: ends the lock after wrong passwords | Lift the lock | `ManagedUser` |

## Queue (`web/views/admin_queue_views.py`)

The task queue as `QueueControl` (`core/queue_control.py`) sees it, the syncs in the database, and its size. No fresh login.

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/admin/queue/overview` | GET | QUEUE_MANAGER | – | READ, QUEUE | Calls to Steam today, syncs of the last 24 hours | `QueueOverview` |
| `/api/admin/queue/workers` | GET | QUEUE_MANAGER | – | QUEUE (the workers' answer is up to 5 s old) | Workers and waiting tasks. Apart from the overview, because asking the workers takes seconds when no answer is cached | `QueueWorkers` |
| `/api/admin/queue/database-size` | GET | QUEUE_MANAGER | – | READ | Size of the database and of each table with its indexes, the largest first, with PostgreSQL's estimate of the rows. Apart from the overview, which the browser asks for every few seconds: the size changes slowly | `DatabaseSize` |
| `/api/admin/queue/syncs/active` | GET | QUEUE_MANAGER | Query: `lang` | READ | Running syncs, and the waiting ones in the order they start | `ActiveSyncs` |
| `/api/admin/queue/accounts` | GET | QUEUE_MANAGER | – | READ | Every account with its state in the database, by name, also those whose games are hidden (only counts, no games) | `[QueuePlayer]` |
| `/api/admin/queue/games` | GET | QUEUE_MANAGER | Query: `lang`, `page`, `page_size` (25, at most 100), `q` (optional: part of the name or the whole app id, at most 100 characters), `problems` (`1`: only games with a problem), `achievements` (`1`: only stored games with at least one achievement), `missing_dates` (`1`: only stored games with an achievement without an entered available-since date), `doubtful_dates` (`1`: only stored games with an achievement unlocked before its entered available-since date) | READ | Stored games, skipped apps and games that failed in a sync, the longest unfetched first. A problem is a failure in a sync after the last successful import or check (a failed fetch of the percentages also ends with the next fetch of them), else a skip by the import | `QueueGamePage` |
| `/api/admin/queue/hidden-data` | GET | QUEUE_MANAGER | Query: `lang` | READ | Accounts that hide their games now but have games stored from before, the longest hidden first, with the count of their unlocks. Orphans: stored games that no account showing its games owns, with how many hidden accounts own each (0: no stored account owns it). Which accounts these are only for admin; the stored data itself is shown only to admins, on the player pages | `HiddenDataOverview` |
| `/api/admin/queue/orphans` | DELETE | QUEUE_MANAGER (fresh login) | – | DELETE `game` rows that no account owns, with their translations, sets, achievements, the history of their percentages and the dates entered for them | Delete the orphans without any owner (`hidden_owners` 0 under `hidden-data`); those owned by hidden accounts stay. Decided by the database at this moment, not by the list the browser showed. A sync that brings a game back stores it anew | `OrphansDeleted`; `409 changed_meanwhile` if a sync gave one of them an owner at the same moment |
| `/api/admin/queue/accounts` | POST | QUEUE_MANAGER | Body: `profile` (SteamID64, `…/profiles/<id>` or `…/id/<name>`), `name` (1–64 characters without control characters, spaces around it are dropped) | CREATE `sync_run`, TASK | Add an account: queue its first sync, before the scheduled ones. The sync saves it, a private one too. A known account is only noticed by its SteamID64 (`409 account_known`, details `account_id` and `name`); one given by a custom link is synced and keeps its name | `SyncQueued`, status `201`; `409 sync_active` if a sync of the same profile waits or runs |
| `/api/admin/queue/accounts/<account_id>/ties` | GET | QUEUE_MANAGER | Path: `account_id` | READ | What goes with the account when it is deleted: its stored games and unlocks, the groups it leaves (with their members) and the web users who linked it, for the question before deleting | `AccountTies`; `404` |
| `/api/admin/queue/accounts/<account_id>` | DELETE | QUEUE_MANAGER (fresh login) | Path: `account_id` | DELETE `player_account`, with its `owned_game`, `unlocked_achievement`, `account_group_member` and `web_user_linked_account` rows; its `sync_run` rows stay without the account | Delete an account and everything stored of it. Not while a sync of it waits or runs (cancel it first); a group may be left with fewer than 2 players. Its games stay; those nobody else owns show up as orphans under `hidden-data`. It can be added again | status `204`; `404`; `409 sync_active` |
| `/api/admin/queue/accounts/<account_id>/sync` | POST | QUEUE_MANAGER | Path: `account_id` | CREATE `sync_run`, TASK | Sync a known account now, before the scheduled ones | `SyncQueued`, status `201`; `409 sync_active` |
| `/api/admin/queue/syncs/<sync_id>/cancel` | POST | QUEUE_MANAGER | Path: `sync_id` | UPDATE `sync_run`, TASK | Cancel a waiting or running sync. Games stored by then stay; a running one stops after the game it works on. Unless it was a single game, the queue is told to start the next one | status `204`; `404`; `409 sync_ended` |
| `/api/admin/queue/syncs/<sync_id>/retry` | POST | QUEUE_MANAGER | Path: `sync_id` | CREATE `sync_run`, UPDATE `sync_run`, TASK | Start an ended sync once more as a new manual one. A new account that was saved meanwhile is synced as a known one | `SyncQueued`, status `201`; `404` (also for a known account deleted since); `409 sync_active` (it has not ended, or another sync of it waits or runs); for a game `503 queue_unreachable` like below |
| `/api/admin/queue/games/<app_id>/import` | POST | QUEUE_MANAGER | Path: `app_id` (a game, a skipped app or a game that failed in a sync) | CREATE `sync_run`, UPDATE `sync_run`, TASK | Import the game again (store data, achievements, percentages): a full import, also with an unchanged schema. It runs in its own queue before any account sync | `SyncQueued`, status `201`; `404`; `409 sync_active`; `503 queue_unreachable`: the task was not sent and the sync is failed |
| `/api/admin/queue/games/import` | GET | QUEUE_MANAGER | – | READ | How many games an import of all games takes and how long at least, for the question before it | `AllGamesEffort` |
| `/api/admin/queue/games/import` | POST | QUEUE_MANAGER | – | CREATE `sync_run`, TASK | Import every stored game again, each as a full import; skipped apps are left out. One sync for all, queued like an account sync by hand: no account sync runs beside it | `SyncQueued`, status `201`; `409 sync_active` if such an import waits or runs |
| `/api/admin/queue/syncs/ended` | GET | QUEUE_MANAGER | Query: `lang` | READ | Every ended sync the history keeps (`history_days` in `[sync]` and `[percentage_sync]`), the newest first, with its failed games | `[QueueSync]` |

## Since when achievements are available (`web/views/admin_available_since_views.py`)

Steam does not tell it, so a user enters the updates of a game with the achievements each of them added. Without an entry the date is estimated. No fresh login.

- `available_since` is a day such as `2024-10-21`. `name` (at most 60 characters) and `source` (at most 500, text or link) can be `null` or empty, but must be there.
- Updates of a game with the same three values are one update. An update without achievements is deleted.
- Archived achievements count as unknown.

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose | Answer |
|---|---|---|---|---|---|---|
| `/api/admin/queue/games/<app_id>/available-since` | GET | QUEUE_MANAGER | Path: `app_id`<br>Query: `lang` | READ | The achievements of a game with all that is known about their dates: entered, release of the DLC, first seen by an import, first unlock of all stored accounts (private ones too, without naming them) | `GameAvailableSince`; `404` |
| `/api/admin/queue/games/<app_id>/available-since` | POST | QUEUE_MANAGER | Path: `app_id`<br>Body: `updates` (list of objects with `available_since`, `name`, `source` and `achievements`, a list of `api_name`), `removed` (list of `api_name`) | CREATE, UPDATE, DELETE `achievement_available_since`<br>CREATE, DELETE `achievement_update` | Enter several updates at once, all or nothing. Each achievement in `achievements` then belongs to that update, also if it belonged to another; those in `removed` have no entered date any more. No achievement may be named twice | status `204`; `404`, with the detail `parameter` = `achievements` if the game does not have one of them |
| `/api/admin/queue/games/<app_id>/updates/<update_id>` | PUT | QUEUE_MANAGER | Path: `app_id`, `update_id`<br>Body: `available_since`, `name`, `source` | UPDATE `achievement_update`, or UPDATE `achievement_available_since` and DELETE `achievement_update` | Change an update for all its achievements. If another update of the game has the same values, its achievements move there | status `204`; `404` |
| `/api/admin/queue/games/<app_id>/updates/<update_id>` | DELETE | QUEUE_MANAGER | Path: `app_id`, `update_id` | DELETE `achievement_update`, with its `achievement_available_since` rows | Delete an update; its achievements have no entered date any more | status `204`; `404` |

## Frontend (`web/views/frontend_views.py`)

| Endpoint | Method | Access | Arguments | Effect on the server | Purpose |
|---|---|---|---|---|---|
| `/` | GET | PUBLIC | – | FILE | The Vue app |
| `/<path>` | GET | PUBLIC | Path: `path` | FILE | The Vue app for every other page. Paths under `/api` and file names answer an error instead. |
| `/assets/<filename>` | GET | PUBLIC | Path: `filename` | FILE | Scripts, styles and fonts of the app |
