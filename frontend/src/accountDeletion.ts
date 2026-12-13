/** Deleting an account in the queue area (DELETE /api/admin/queue/accounts/<id>) */
import type { TiedGroup } from '@/api/types'
import { MIN_MEMBERS } from '@/composables/useMemberChoice'

/** The group keeps fewer players than a new one needs; it stays anyway */
export const leavesTooFew = (group: TiedGroup): boolean => group.members - 1 < MIN_MEMBERS
