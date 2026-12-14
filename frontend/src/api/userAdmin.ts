import { deleteJson, patchJson, postJson, putJson } from '@/api/client'
import type { ManagedUser, Role } from '@/api/types'

/** web/views/admin_users_views.py; every change needs a fresh login (stores/reauth.ts) */
const USERS = '/api/admin/users'

/** `roles`: all of them, empty for none */
export const createUser = (username: string, password: string, roles: readonly Role[]) =>
  postJson<ManagedUser>(USERS, { username, password, roles })

/** `roles`: the complete list afterwards, empty for none */
export const changeUser = (userId: number, changes: { roles?: readonly Role[]; active?: boolean }) =>
  patchJson<ManagedUser>(`${USERS}/${userId}`, changes)

export const setStartPassword = (userId: number, password: string) => putJson<ManagedUser>(`${USERS}/${userId}/password`, { password })

export const unlockUser = (userId: number) => deleteJson<ManagedUser>(`${USERS}/${userId}/lock`)

export const deleteUser = (userId: number) => deleteJson<{ user_id: number }>(`${USERS}/${userId}`)
