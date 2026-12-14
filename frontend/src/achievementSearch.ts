import type { MatchRange } from '@/composables/useFuzzySearch'

/** SEARCH_MIN_LENGTH and SEARCH_MAX_LENGTH in web/views/achievements_views.py */
const MIN_LENGTH = 3
const MAX_LENGTH = 100

/** As Python counts them: an emoji is one character, not two */
const charactersOf = (text: string): string[] => Array.from(text)

/**
 * What the server is asked for when this is typed into the field: without the spaces it ignores, and cut off where it
 * would be too long. null: too short to search.
 */
export function searchText(typed: string): string | null {
  const characters = charactersOf(typed.trim().replace(/\s+/g, ' '))
  return characters.length < MIN_LENGTH ? null : characters.slice(0, MAX_LENGTH).join('').trim()
}

/** Every place where `text` contains `wanted`, for HighlightedText; upper and lower case do not matter */
export function rangesOf(text: string, wanted: string): MatchRange[] {
  const inside = text.toLowerCase()
  const part = wanted.toLowerCase()
  // A few letters get longer in lower case (İ), the positions would be wrong
  if (part === '' || inside.length !== text.length) return []
  const ranges: MatchRange[] = []
  for (let at = inside.indexOf(part); at !== -1; at = inside.indexOf(part, at + part.length)) ranges.push([at, at + part.length - 1])
  return ranges
}

/**
 * What to mark in a name the search found: the text as typed, else each of its words that is in it. Words that are only
 * similar are not marked. A short word only counts at the beginning of a word, as on the server
 * (AchievementSearchRepository).
 */
export function nameRanges(name: string, wanted: string): MatchRange[] {
  const whole = rangesOf(name, wanted)
  if (whole.length > 0) return whole
  const beginsWord = ([start]: MatchRange) => start === 0 || !/[\p{L}\p{N}]/u.test(name.charAt(start - 1))
  return (wanted.match(/[\p{L}\p{N}]+/gu) ?? []).flatMap((word) => {
    const ranges = rangesOf(name, word)
    return charactersOf(word).length < 4 ? ranges.filter(beginsWord) : ranges
  })
}
