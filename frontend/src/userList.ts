import { ApiError } from '@/api/client'
import type { ManagedUser } from '@/api/types'

export const USER_FILTERS = {
  all: () => true,
  roles: (user: ManagedUser) => user.roles.length > 0,
  locked: (user: ManagedUser) => userStatus(user) === 'locked',
  off: (user: ManagedUser) => !user.active,
} satisfies Record<string, (user: ManagedUser) => boolean>
export type UserFilter = keyof typeof USER_FILTERS
export const USER_FILTER_KEYS = Object.keys(USER_FILTERS) as UserFilter[]

export type UserStatus = 'active' | 'locked' | 'off'

/** Deactivated counts before locked: a deactivated user cannot log in anyway */
export function userStatus(user: ManagedUser): UserStatus {
  if (!user.active) return 'off'
  return user.locked_until === null ? 'active' : 'locked'
}

/** A user for useFuzzySearch, which searches only string fields; the list shows `accountNames` as they are */
export interface SearchableUser {
  user: ManagedUser
  username: string
  accountNames: string
}

export function searchable(user: ManagedUser): SearchableUser {
  return { user, username: user.username, accountNames: user.accounts.map((account) => account.name).join(', ') }
}

export type UserAction = 'unlock' | 'password' | 'role' | 'deactivate' | 'activate' | 'delete'

/** What the row's menu offers; nothing for a user the logged-in one may not manage */
export function userActions(user: ManagedUser, canGrant: boolean): UserAction[] {
  if (user.not_manageable) return []
  return [
    ...(user.locked_until === null ? [] : (['unlock'] as const)),
    'password',
    ...(canGrant ? (['role'] as const) : []),
    user.active ? 'deactivate' : 'activate',
    'delete',
  ]
}

/** The field among `fields` that a refused change is about, so the dialog shows the error there */
export function refusedField<F extends string>(error: unknown, fields: readonly F[]): F | null {
  if (!(error instanceof ApiError)) return null
  const field = error.code === 'name_taken' || error.code === 'invalid_parameter' ? error.details.parameter : undefined
  return fields.find((candidate) => candidate === field) ?? null
}
