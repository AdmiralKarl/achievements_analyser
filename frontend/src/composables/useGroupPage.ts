import { computed, inject, provide, type ComputedRef, type InjectionKey, type Ref } from 'vue'

import type { Group, GroupOverview, GroupMember } from '@/api/types'
import type { GroupChoice } from '@/groupChoice'

interface LoadedGroup {
  choice: Readonly<Ref<GroupChoice>>
  /** The sub-pages only show once this and the figures are there */
  group: Readonly<Ref<Group | null>>
  figures: Readonly<Ref<GroupOverview | null>>
}

/** What the page of a group (GroupView) has loaded, for its sub-pages */
export interface GroupPageData extends LoadedGroup {
  /** Without those whose achievements are not visible: they count nowhere, the page's head names them */
  countedMembers: ComputedRef<readonly GroupMember[]>
  /** Two players count; some texts then speak of "both" */
  isPair: ComputedRef<boolean>
}

const KEY: InjectionKey<GroupPageData> = Symbol('groupPage')

export function provideGroupPage(loaded: LoadedGroup): GroupPageData {
  const countedMembers = computed(() => (loaded.group.value?.members ?? []).filter((member) => member.left_out === null))
  const data = { ...loaded, countedMembers, isPair: computed(() => countedMembers.value.length === 2) }
  provide(KEY, data)
  return data
}

/** In a sub-page of /groups/:id or /groups/compare. They are only reachable below the page that provides it. */
export function useGroupPage(): GroupPageData {
  const data = inject(KEY)
  if (data === undefined) {
    throw new Error('useGroupPage() outside of GroupView')
  }
  return data
}
