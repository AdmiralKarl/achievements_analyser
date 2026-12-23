/** Which achievements are chosen for an update on the page of since-when dates, and what saving them sends. */
import { datedAfter, isOpen, knownDate, type DateBasis, type DatedList, type PlacedAchievement } from '@/achievementDates'
import type { AvailableSinceChanges, UpdateValues } from '@/api/availableSince'
import type { GameUpdate } from '@/api/types'

/** As the server allows */
export const NAME_MAX = 60
export const SOURCE_MAX = 500

/** Achievements by api_name: their places can change with the next answer of the server */
export type Selection = RangeSelection | { kind: 'picks'; names: ReadonlySet<string> }

export interface RangeSelection {
  kind: 'range'
  from: string
  to: string
  /** The next click sets the end */
  pending: boolean
  /** It began anew because the click was in another card */
  restarted: boolean
}

/** The fields of the form; empty text for nothing */
export interface UpdateDraft {
  date: string
  name: string
  source: string
}

/** An existing update by id, a new one, or still to choose because the chosen ones belong to different updates */
export type UpdateChoice = number | 'new' | 'undecided'

export const rangeOf = (from: string, to = from, pending = false): RangeSelection => ({ kind: 'range', from, to, pending, restarted: false })

export function selectedOf(selection: Selection | null, achievements: readonly PlacedAchievement[]): PlacedAchievement[] {
  if (selection === null) return []
  if (selection.kind === 'picks') return achievements.filter((achievement) => selection.names.has(achievement.api_name))
  const ends = [selection.from, selection.to].map((name) => achievements.findIndex((achievement) => achievement.api_name === name))
  return ends.includes(-1) ? [] : achievements.slice(Math.min(...ends), Math.max(...ends) + 1)
}

/** A click on a row: the first one begins a range, the second one ends it if it is in the same card */
export function clickRange(selection: Selection | null, name: string, inSameCard: (from: string) => boolean): Selection {
  if (selection?.kind !== 'range' || !selection.pending) return rangeOf(name, name, true)
  if (name === selection.from) return selection
  return inSameCard(selection.from) ? rangeOf(selection.from, name) : { ...rangeOf(name, name, true), restarted: true }
}

/** Adds or takes away; null when nothing is left */
export function togglePicks(selection: Selection | null, names: readonly string[]): Selection | null {
  const picked = new Set(selection?.kind === 'picks' ? selection.names : [])
  const all = names.every((name) => picked.has(name))
  for (const name of names) {
    if (all) picked.delete(name)
    else picked.add(name)
  }
  return picked.size === 0 ? null : { kind: 'picks', names: picked }
}

/** Those that saving changes: what already has an update stays, unless it shall be replaced or nothing else is chosen */
export function targetsOf(selected: readonly PlacedAchievement[], replace: boolean): readonly PlacedAchievement[] {
  const open = selected.filter((achievement) => achievement.update === null)
  return replace || open.length === 0 ? selected : open
}

/** The update the chosen ones already have */
export function suggestedChoice(selected: readonly PlacedAchievement[]): UpdateChoice {
  const ids = new Set(selected.flatMap((achievement) => (achievement.update === null ? [] : [achievement.update.update_id])))
  const [first] = ids
  if (first === undefined) return 'new'
  if (ids.size === 1) return first
  return selected.every((achievement) => achievement.update !== null) ? 'undecided' : 'new'
}

export const draftOf = (update: UpdateValues | null): UpdateDraft => ({
  date: update?.available_since ?? '',
  name: update?.name ?? '',
  source: update?.source ?? '',
})

export const valuesOf = (draft: UpdateDraft): UpdateValues => ({
  available_since: draft.date,
  name: draft.name.trim() || null,
  source: draft.source.trim() || null,
})

export const isSameUpdate = (a: UpdateValues, b: UpdateValues): boolean =>
  a.available_since === b.available_since && a.name === b.name && a.source === b.source

/** An update that may be the one being entered: the same day or the same name */
export function similarUpdate(draft: UpdateDraft, updates: readonly GameUpdate[], except: number | null = null): GameUpdate | null {
  const name = draft.name.trim().toLocaleLowerCase()
  return (
    updates.find(
      (update) =>
        update.update_id !== except &&
        (update.available_since === draft.date || (name !== '' && update.name?.toLocaleLowerCase() === name)),
    ) ?? null
  )
}

export interface DateDoubts {
  /** The game's release, if the date is before it */
  gameRelease: string | null
  /** An earlier date further back in Steam's list */
  later: PlacedAchievement | null
  /** How many were unlocked before the date */
  unlockedEarlier: number
}

/** What speaks against a date. It can still be right, so saving stays possible. */
export function doubtsAbout(
  date: string,
  selected: readonly PlacedAchievement[],
  targets: readonly PlacedAchievement[],
  list: DatedList,
): DateDoubts {
  if (date === '') return { gameRelease: null, later: null, unlockedEarlier: 0 }
  const last = selected.at(-1)
  const later = last === undefined ? null : datedAfter(last, list)
  const laterDate = later === null ? undefined : knownDate(later)?.date
  return {
    gameRelease: list.gameRelease !== null && date < list.gameRelease ? list.gameRelease : null,
    later: later !== null && laterDate !== undefined && laterDate < date && !targets.includes(later) ? later : null,
    unlockedEarlier: targets.filter((achievement) => achievement.first_unlock !== null && achievement.first_unlock < date).length,
  }
}

export const assigning = (values: UpdateValues, achievements: readonly PlacedAchievement[]): AvailableSinceChanges => ({
  updates: [{ available_since: values.available_since, name: values.name, source: values.source, achievements: achievements.map((achievement) => achievement.api_name) }],
  removed: [],
})

/** Those whose date is estimated from more than the release of the game */
export const estimatedOf = (achievements: readonly PlacedAchievement[]): PlacedAchievement[] =>
  achievements.filter((achievement) => achievement.update === null && !isOpen(achievement))

/**
 * Enters the estimates as they are. What came with a DLC gets its name, so its own achievements and those of the base
 * game are one update. `sourceOf`: where the date comes from, as text.
 */
export function confirming(achievements: readonly PlacedAchievement[], sourceOf: (basis: DateBasis) => string): AvailableSinceChanges {
  const updates = new Map<string, AvailableSinceChanges['updates'][number]>()
  for (const achievement of estimatedOf(achievements)) {
    const known = knownDate(achievement)
    if (known === null) continue
    const name = Array.from(achievement.dlc?.name ?? '').slice(0, NAME_MAX).join('').trim() || null
    const key = `${known.date}|${name}`
    const update = updates.get(key) ?? {
      available_since: known.date,
      name,
      source: sourceOf(known.basis === 'with_dlc' ? 'dlc_release' : known.basis),
      achievements: [],
    }
    update.achievements.push(achievement.api_name)
    updates.set(key, update)
  }
  return { updates: [...updates.values()], removed: [] }
}

export const removing = (achievements: readonly PlacedAchievement[]): AvailableSinceChanges => ({
  updates: [],
  removed: achievements.map((achievement) => achievement.api_name),
})

/** Brings back what the achievements have now, to undo a change to them */
export function restoring(achievements: readonly PlacedAchievement[]): AvailableSinceChanges {
  const updates = new Set(achievements.flatMap((achievement) => achievement.update ?? []))
  const members = (update: GameUpdate | null) => achievements.filter((achievement) => achievement.update === update)
  return {
    updates: [...updates].flatMap((update) => assigning(update, members(update)).updates),
    removed: removing(members(null)).removed,
  }
}

/** Where to go on after saving: right behind the last one, if that is still open and from the same place */
export function nextOpen(saved: readonly PlacedAchievement[], list: DatedList): PlacedAchievement | null {
  const last = saved.at(-1)
  const next = last === undefined ? undefined : list.achievements[last.index + 1]
  return last !== undefined && next !== undefined && isOpen(next) && next.origin === last.origin ? next : null
}
