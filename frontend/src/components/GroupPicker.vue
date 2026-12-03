<script setup lang="ts">
/** Limits a page over all players to one of the groups (useChosenGroup, T12). A comparison is only offered while it is chosen. */
import { computed, useId } from 'vue'

import type { GroupListEntry } from '@/api/types'
import { useAnswer } from '@/composables/useAnswer'
import { useChosenGroup } from '@/composables/useChosenGroup'
import { useGroupTitle } from '@/composables/useGroupTitle'
import { choiceOfGroup } from '@/groupChoice'
import { useI18n } from '@/i18n'

const ALL = ''
const COMPARISON = 'comparison'

const { t } = useI18n()
const { choice, group, choose } = useChosenGroup()
const { groupTitle } = useGroupTitle()
const id = useId()

/** Without them only the choice is missing; the page itself works, so an error is not worth a message */
const { data: groups } = useAnswer<GroupListEntry[]>('/api/groups')

const selected = computed(() => {
  if (choice.value === null) return ALL
  return 'group' in choice.value ? choice.value.group : COMPARISON
})

const options = computed(() => {
  const stored = (groups.value ?? []).map((entry) => ({ value: String(entry.group_id), text: entry.name }))
  const all = [{ value: ALL, text: t('groupBar.allPlayers') }, ...stored]
  // The comparison, or a group while the list is loading
  if (!all.some((option) => option.value === selected.value)) {
    const name = group.value === null ? '…' : groupTitle(group.value)
    all.push({ value: selected.value, text: selected.value === COMPARISON ? t('groupBar.comparison', { name }) : name })
  }
  return all
})

function pick(value: string): void {
  const entry = groups.value?.find((candidate) => String(candidate.group_id) === value)
  if (entry) choose(choiceOfGroup(entry.group_id), entry.members)
  else if (value === ALL) choose(null)
}
</script>

<template>
  <div class="d-flex align-items-center gap-2">
    <label :for="id" class="text-body-secondary">
      <i class="bi bi-people" aria-hidden="true"></i><span class="visually-hidden">{{ t('groupBar.pick') }}</span>
    </label>
    <select :id="id" class="form-select form-select-sm picker" :value="selected" :title="t('groupBar.pick')" @change="pick(($event.target as HTMLSelectElement).value)">
      <option v-for="option in options" :key="option.value" :value="option.value">{{ option.text }}</option>
    </select>
  </div>
</template>

<style scoped>
/* Names of groups can be long */
.picker {
  width: auto;
  max-width: 16rem;
}
</style>
