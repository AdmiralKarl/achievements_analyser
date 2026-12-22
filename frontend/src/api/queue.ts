/** Actions of the queue area (web/views/admin_queue_views.py); reading goes through useAnswer */
import { deleteJson, postJson } from '@/api/client'
import type { OrphansDeleted } from '@/api/types'

const QUEUE_PATH = '/api/admin/queue'

/** POST answer of a new sync; `sent` false: the queue was not reachable, the schedule starts it within 5 minutes */
export interface SyncQueued {
  sync_id: number
  sent: boolean
}

export const cancelSync = (syncId: number) => postJson<null>(`${QUEUE_PATH}/syncs/${syncId}/cancel`)
export const retrySync = (syncId: number) => postJson<SyncQueued>(`${QUEUE_PATH}/syncs/${syncId}/retry`)
export const importGame = (appId: number) => postJson<SyncQueued>(`${QUEUE_PATH}/games/${appId}/import`)
export const importAllGames = () => postJson<SyncQueued>(`${QUEUE_PATH}/games/import`)
export const addAccount = (profile: string, name: string) => postJson<SyncQueued>(`${QUEUE_PATH}/accounts`, { profile, name })
export const syncAccount = (accountId: number) => postJson<SyncQueued>(`${QUEUE_PATH}/accounts/${accountId}/sync`)
export const deleteAccount = (accountId: number) => deleteJson<null>(`${QUEUE_PATH}/accounts/${accountId}`)
export const deleteOrphans = () => deleteJson<OrphansDeleted>(`${QUEUE_PATH}/orphans`)
