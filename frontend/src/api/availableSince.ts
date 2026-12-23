/** Entering since when achievements are available (web/views/admin_available_since_views.py) */
import { deleteJson, postJson, putJson } from '@/api/client'

export interface UpdateValues {
  available_since: string
  name: string | null
  source: string | null
}

export interface AvailableSinceChanges {
  updates: (UpdateValues & { achievements: string[] })[]
  /** Achievements that lose their entered date */
  removed: string[]
}

export const availableSincePath = (appId: number) => `/api/admin/queue/games/${appId}/available-since`
const updatePath = (appId: number, updateId: number) => `/api/admin/queue/games/${appId}/updates/${updateId}`

/** The server takes 64 KB; the rest is room for the values of an update */
const NAMES_PER_REQUEST = 50_000

/** Parts small enough for one request each. An update cut in two is one again on the server: its values are the same. */
export function inRequests(changes: AvailableSinceChanges, limit = NAMES_PER_REQUEST): AvailableSinceChanges[] {
  const encoder = new TextEncoder()
  const bytesOf = (value: unknown) => encoder.encode(JSON.stringify(value)).length + 1
  let part: AvailableSinceChanges = { updates: [], removed: [] }
  const parts = [part]
  let size = 0
  /** Whether a new part had to begin */
  function beginsPart(bytes: number): boolean {
    if (size === 0 || size + bytes <= limit) return false
    part = { updates: [], removed: [] }
    parts.push(part)
    size = 0
    return true
  }

  for (const { achievements, ...values } of changes.updates) {
    const head = bytesOf({ ...values, achievements: [] })
    let names: string[] | null = null
    for (const name of achievements) {
      const bytes = bytesOf(name)
      if (beginsPart(bytes + (names === null ? head : 0)) || names === null) {
        names = []
        part.updates.push({ ...values, achievements: names })
        size += head
      }
      names.push(name)
      size += bytes
    }
  }
  for (const name of changes.removed) {
    const bytes = bytesOf(name)
    beginsPart(bytes)
    part.removed.push(name)
    size += bytes
  }
  return parts
}

export async function saveAvailableSince(appId: number, changes: AvailableSinceChanges): Promise<void> {
  for (const part of inRequests(changes)) await postJson<null>(availableSincePath(appId), part)
}

export const changeUpdate = (appId: number, updateId: number, values: UpdateValues) => putJson<null>(updatePath(appId, updateId), values)
export const deleteUpdate = (appId: number, updateId: number) => deleteJson<null>(updatePath(appId, updateId))
