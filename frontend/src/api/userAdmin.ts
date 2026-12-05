import { deleteJson, patchJson, postJson, putJson } from '@/api/client'
import type { ManagedUser, Role } from '@/api/types'

/** web/admin_users.py; every change needs a fresh login (stores/reauth.ts) */
const USERS = '/api/admin/users'

export const createUser = (username: string, password: string, role: Role | null) =>
  postJson<ManagedUser>(USERS, { username, password, role })

export const changeUser = (userId: number, changes: { role?: Role | null; active?: boolean }) =>
  patchJson<ManagedUser>(`${USERS}/${userId}`, changes)

export const setStartPassword = (userId: number, password: string) => putJson<ManagedUser>(`${USERS}/${userId}/password`, { password })

export const unlockUser = (userId: number) => deleteJson<ManagedUser>(`${USERS}/${userId}/lock`)

export const deleteUser = (userId: number) => deleteJson<{ user_id: number }>(`${USERS}/${userId}`)
