/**
 * The page where since-when dates are entered: in what order the achievements stand, which of them share a card, and
 * what is known about their dates. Steam's list is mostly in the order the achievements were added, so it also tells
 * something about those without a date.
 */
import type { AvailableSinceBasis, DatedAchievement, DatedSet, GameAvailableSince, GameUpdate } from '@/api/types'

/** The base game's own set */
export const BASE_SET = 0

/** with_dlc: a base game achievement in the middle of a DLC's in Steam's list, probably added together with them */
export type DateBasis = AvailableSinceBasis | 'with_dlc'

export interface DateSource {
  date: string
  basis: DateBasis
}

export interface PlacedAchievement extends DatedAchievement {
  /** Place on the page */
  index: number
  /** Place in Steam's list */
  steamIndex: number
  set: DatedSet
  /** The DLC whose release dates it: its own, or the one it stands in (then with_dlc). Only DLCs with a date. */
  dlc: DatedSet | null
  update: GameUpdate | null
  /** Achievements without an entered date share a card if this is the same */
  origin: string
}

export interface DatedList {
  achievements: PlacedAchievement[]
  gameRelease: string | null
  /** Steam's order fits the release dates of the DLCs, so it may be used for hints */
  ordered: boolean
}

export interface AchievementCard {
  key: string
  achievements: [PlacedAchievement, ...PlacedAchievement[]]
}

export function arrange(game: GameAvailableSince): DatedList {
  const sets = new Map(game.sets.map((set, rank) => [set.set_id, { set, rank }]))
  const updates = new Map(game.updates.map((update) => [update.update_id, update]))
  const setOf = (achievement: DatedAchievement): { set: DatedSet; rank: number } =>
    sets.get(achievement.set_id) ?? { set: { set_id: achievement.set_id, name: null, dlc_app_id: null, dlc_release: null }, rank: sets.size }

  /** Neighbours in Steam's list of the same set */
  const runs: { set: DatedSet; achievements: DatedAchievement[] }[] = []
  for (const achievement of game.achievements) {
    const last = runs.at(-1)
    if (last?.set.set_id === achievement.set_id) last.achievements.push(achievement)
    else runs.push({ set: setOf(achievement).set, achievements: [achievement] })
  }
  const dlcs = runs.map((run) => run.set).filter((set) => set.dlc_release !== null)
  const visits = dlcs.filter((set, i) => set.set_id !== dlcs[i - 1]?.set_id)
  const ordered =
    new Set(visits.map((set) => set.set_id)).size === visits.length &&
    visits.every((set, i) => i === 0 || (visits[i - 1]?.dlc_release ?? '') <= (set.dlc_release ?? ''))

  const placed: { achievement: PlacedAchievement; part: number; rank: number }[] = []
  let part = -1
  let around: DatedSet | null = null
  runs.forEach((run, n) => {
    const own = run.set.dlc_release === null ? null : run.set
    const nextDlc = own ?? runs.slice(n + 1).find((later) => later.set.dlc_release !== null)?.set
    if (around === null || nextDlc?.set_id !== around.set_id) {
      part += 1
      around = own
    }
    for (const achievement of run.achievements) {
      const cardPart = ordered ? part : 0
      placed.push({
        achievement: {
          ...achievement,
          index: 0,
          steamIndex: placed.length,
          set: run.set,
          dlc: ordered ? around : own,
          update: achievement.update_id === null ? null : (updates.get(achievement.update_id) ?? null),
          origin: `${cardPart}|${run.set.set_id}`,
        },
        part: cardPart,
        // The DLC first, then what the base game added with it
        rank: ordered && own !== null ? -1 : setOf(achievement).rank,
      })
    }
  })
  placed.sort((a, b) => a.part - b.part || a.rank - b.rank || a.achievement.steamIndex - b.achievement.steamIndex)
  return {
    achievements: placed.map(({ achievement }, index) => ({ ...achievement, index })),
    gameRelease: game.game_release,
    ordered,
  }
}

/** What the achievement's date rests on, unlocks aside; null if nothing tells its age */
export function knownDate(achievement: PlacedAchievement): DateSource | null {
  if (achievement.update !== null) return { date: achievement.update.available_since, basis: 'entered' }
  if (achievement.dlc?.dlc_release != null) {
    return { date: achievement.dlc.dlc_release, basis: achievement.dlc.set_id === achievement.set_id ? 'dlc_release' : 'with_dlc' }
  }
  return achievement.first_seen === null ? null : { date: achievement.first_seen, basis: 'first_seen' }
}

export const isOpen = (achievement: PlacedAchievement): boolean => knownDate(achievement) === null

/** The date in use. An earlier unlock corrects an estimate, but never an entered date. */
export function dateInUse(achievement: PlacedAchievement, gameRelease: string | null): DateSource | null {
  const known = knownDate(achievement) ?? (gameRelease === null ? null : { date: gameRelease, basis: 'game_release' as const })
  if (known?.basis === 'entered' || achievement.first_unlock === null) return known
  return known === null || achievement.first_unlock < known.date ? { date: achievement.first_unlock, basis: 'first_unlock' } : known
}

/** An unlock before the entered date: one of the two is wrong */
export const unlockedTooEarly = (achievement: PlacedAchievement): boolean =>
  achievement.update !== null && achievement.first_unlock !== null && achievement.first_unlock < achievement.update.available_since

function sharesCard(a: PlacedAchievement, b: PlacedAchievement): boolean {
  if (a.update === null && b.update === null) return a.origin === b.origin
  return a.set_id === b.set_id && a.update?.update_id === b.update?.update_id
}

/**
 * Neighbours of one set with the same update, or without one from the same place. `gathered`: also those that are no
 * neighbours, for picking single achievements.
 */
export function cardsOf(achievements: readonly PlacedAchievement[], gathered: boolean): AchievementCard[] {
  const cards: AchievementCard[] = []
  for (const achievement of achievements) {
    const card = gathered ? cards.find((other) => sharesCard(other.achievements[0], achievement)) : cards.at(-1)
    if (card !== undefined && sharesCard(card.achievements[0], achievement)) card.achievements.push(achievement)
    else cards.push({ key: achievement.api_name, achievements: [achievement] })
  }
  return cards
}

/** The DLC before a card of the base game in Steam's list, to tell such cards apart; null for any other card */
export function dlcBefore(card: AchievementCard, list: DatedList): DatedSet | null {
  const [first] = card.achievements
  if (!list.ordered || first.set_id !== BASE_SET || first.dlc !== null) return null
  let latest: PlacedAchievement | null = null
  for (const other of list.achievements) {
    const inDlc = other.set.dlc_release !== null && other.steamIndex < first.steamIndex
    if (inDlc && (latest === null || other.steamIndex > latest.steamIndex)) latest = other
  }
  return latest?.set ?? null
}

/** The nearest one with a known date before it in Steam's list, from another card */
export function datedBefore(achievement: PlacedAchievement, list: DatedList): PlacedAchievement | null {
  if (!list.ordered) return null
  let nearest: PlacedAchievement | null = null
  let entered: PlacedAchievement | null = null
  for (const other of list.achievements) {
    if (other.steamIndex >= achievement.steamIndex) continue
    if (other.origin !== achievement.origin && !isOpen(other) && other.steamIndex > (nearest?.steamIndex ?? -1)) nearest = other
    if (other.update !== null && other.steamIndex > (entered?.steamIndex ?? -1)) entered = other
  }
  return nearest ?? entered
}

/** The one with the earliest known date behind it in Steam's list */
export function datedAfter(achievement: PlacedAchievement, list: DatedList): PlacedAchievement | null {
  if (!list.ordered) return null
  let earliest: { achievement: PlacedAchievement; date: string } | null = null
  for (const other of list.achievements) {
    const date = other.steamIndex > achievement.steamIndex ? knownDate(other)?.date : undefined
    if (date === undefined) continue
    if (earliest === null || date < earliest.date || (date === earliest.date && other.steamIndex < earliest.achievement.steamIndex)) {
      earliest = { achievement: other, date }
    }
  }
  return earliest?.achievement ?? null
}

export interface DateCounts {
  entered: number
  estimated: number
  open: number
}

export function countDates(achievements: readonly PlacedAchievement[]): DateCounts {
  const entered = achievements.filter((achievement) => achievement.update !== null).length
  const open = achievements.filter(isOpen).length
  return { entered, open, estimated: achievements.length - entered - open }
}

/** Exact, unlike the other searches: all hits can be chosen at once, and a similar name would get a wrong date */
export function matchesSearch(achievement: DatedAchievement, search: string): boolean {
  const wanted = search.trim().toLocaleLowerCase()
  return [achievement.name ?? achievement.api_name, achievement.description ?? ''].join('\n').toLocaleLowerCase().includes(wanted)
}
