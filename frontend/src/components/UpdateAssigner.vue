<script setup lang="ts">
/** Assigns the chosen achievements to a new or an entered update, or takes them out of theirs. */
import { computed, ref, useId, useTemplateRef } from 'vue'

import { datedAfter, datedBefore, isOpen, knownDate, type DatedList, type PlacedAchievement } from '@/achievementDates'
import type { UpdateValues } from '@/api/availableSince'
import type { GameUpdate } from '@/api/types'
import UpdateFields from '@/components/UpdateFields.vue'
import UpdateHints from '@/components/UpdateHints.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useDlcName } from '@/composables/useDlcName'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { doubtsAbout, draftOf, similarUpdate, suggestedChoice, targetsOf, valuesOf, type Selection, type UpdateChoice, type UpdateDraft } from '@/updateSelection'

/** Names listed for single picks */
const NAMES_SHOWN = 3

const { selection, selected, updates, list, busy } = defineProps<{
  selection: Selection
  /** Never empty */
  selected: readonly PlacedAchievement[]
  updates: readonly GameUpdate[]
  list: DatedList
  busy: boolean
}>()
const emit = defineEmits<{
  save: [values: UpdateValues, targets: readonly PlacedAchievement[]]
  remove: []
  edit: [updateId: number]
  cancel: []
}>()

const { t } = useI18n()
const { formatDay } = useDateFormat()
const { formatNumber } = useNumberFormat()
const dlcName = useDlcName()
const id = useId()

const replace = ref(false)
const picked = ref<UpdateChoice | null>(null)
const typed = ref<Partial<UpdateDraft>>({})

const suggested = computed(() => suggestedChoice(selected))
const updateOf = (choice: UpdateChoice) => updates.find((update) => update.update_id === choice) ?? null
const choice = computed<UpdateChoice>({
  get: () => (typeof picked.value === 'number' && updateOf(picked.value) === null ? null : picked.value) ?? suggested.value,
  set: (value) => (picked.value = value),
})
const existing = computed(() => updateOf(choice.value))
/** What the chosen ones already have, as long as nothing else is typed */
const draft = computed<UpdateDraft>(() => ({ ...draftOf(updateOf(suggested.value)), ...typed.value }))

const assigned = computed(() => selected.filter((achievement) => achievement.update !== null).length)
const targets = computed(() => targetsOf(selected, replace.value))
const alreadyThere = computed(() => existing.value !== null && targets.value.every((achievement) => achievement.update?.update_id === existing.value?.update_id))

const values = computed(() => existing.value ?? valuesOf(draft.value))
const doubts = computed(() => doubtsAbout(alreadyThere.value || choice.value === 'undecided' ? '' : values.value.available_since, selected, targets.value, list))
const similar = computed(() => (choice.value === 'new' ? similarUpdate(draft.value, updates) : null))

const nameOf = (achievement: PlacedAchievement) => achievement.name ?? achievement.api_name
const summary = computed(() => {
  const [first, last] = [selected[0], selected.at(-1)]
  if (first === undefined || last === undefined) return ''
  if (selection.kind === 'range' && first !== last) return t('availableSince.assign.fromTo', { first: nameOf(first), last: nameOf(last) })
  const names = selected.slice(0, NAMES_SHOWN).map((achievement) => t('availableSince.assign.name', { name: nameOf(achievement) })).join(', ')
  const more = selected.length - NAMES_SHOWN
  return more > 0 ? t('availableSince.assign.andMore', { names, count: formatNumber(more) }, more) : names
})
const help = computed(() => {
  if (selection.kind === 'picks') return t('availableSince.assign.help.picks')
  return t(selection.pending ? 'availableSince.assign.help.pending' : 'availableSince.assign.help.range')
})

const before = computed(() => (selected[0] === undefined ? null : datedBefore(selected[0], list)))
/** Where the chosen ones stand in Steam's list, between dates we know */
const clue = computed(() => {
  const last = selected.at(-1)
  if (selection.kind === 'picks' || alreadyThere.value || last === undefined) return null
  const describe = (achievement: PlacedAchievement | null) => {
    const known = achievement === null ? null : knownDate(achievement)
    if (achievement === null || known === null) return null
    return { date: known.date, name: achievement.update?.name ?? (achievement.dlc ? dlcName(achievement.dlc) : nameOf(achievement)) }
  }
  const [from, to] = [describe(before.value), describe(datedAfter(last, list))]
  if (from !== null && to !== null && from.date <= to.date) {
    return t('availableSince.assign.clue.between', { before: from.name, beforeDate: formatDay(from.date), after: to.name, afterDate: formatDay(to.date) })
  }
  if (from !== null) return t('availableSince.assign.clue.behind', { name: from.name, date: formatDay(from.date) })
  return to === null ? null : t('availableSince.assign.clue.before', { name: to.name, date: formatDay(to.date) })
})
/** Nothing dated stands before them: they may have come with the game */
const releaseOffered = computed(() => choice.value === 'new' && selected.some(isOpen) && before.value === null && list.gameRelease !== null)

const saveText = computed(() => {
  const count = targets.value.length
  const which = count === selected.length ? 'chosen' : 'open'
  return t(`availableSince.assign.${updates.length > 0 ? 'assign' : 'save'}.${which}`, { count: formatNumber(count) }, count)
})

function save(): void {
  if (choice.value !== 'undecided' && !alreadyThere.value) emit('save', values.value, targets.value)
}

const fields = useTemplateRef('fields')
defineExpose({ focusDate: () => fields.value?.focusDate() })
</script>

<template>
  <div class="d-flex flex-wrap gap-2 align-items-start">
    <div class="intro me-auto" aria-live="polite">
      <strong>{{ t('availableSince.assign.chosen', { count: formatNumber(selected.length) }, selected.length) }}</strong>
      <span class="text-break">{{ ' ' }}{{ summary }}</span>
      <div class="small text-body-secondary" :class="{ 'd-none d-sm-block': selection.kind === 'picks' || !selection.pending }">{{ help }}</div>
      <div v-if="clue" class="small text-body-secondary d-none d-sm-block"><i class="bi bi-lightbulb me-1" aria-hidden="true"></i>{{ clue }}</div>
      <div v-if="selection.kind === 'range' && selection.restarted" class="small text-warning-emphasis">
        <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ t('availableSince.assign.restarted') }}
      </div>
      <div v-if="alreadyThere && existing" class="small">
        <i class="bi bi-check-lg me-1" aria-hidden="true"></i>{{ t('availableSince.assign.alreadyThere', {}, targets.length) }}
        <button type="button" class="btn btn-sm btn-link p-0 align-baseline" @click="emit('edit', existing.update_id)">{{ t('availableSince.assign.editWhole') }}</button>
      </div>
    </div>
    <button type="button" class="btn btn-sm btn-outline-secondary" @click="emit('cancel')">{{ t('availableSince.assign.cancel') }}</button>
  </div>
  <div v-if="assigned > 0 && assigned < selected.length" class="form-check small mt-1 mb-0">
    <input :id="`${id}-replace`" v-model="replace" class="form-check-input" type="checkbox" />
    <label class="form-check-label" :for="`${id}-replace`">{{ t('availableSince.assign.replace', { count: formatNumber(assigned) }, assigned) }}</label>
  </div>
  <form class="d-flex flex-wrap align-items-end gap-2 mt-2" @submit.prevent="save">
    <div v-if="updates.length > 0" class="update">
      <label class="form-label small mb-1" :for="`${id}-update`">{{ t('availableSince.assign.update') }}</label>
      <select :id="`${id}-update`" v-model="choice" class="form-select form-select-sm">
        <option v-if="choice === 'undecided'" value="undecided">{{ t('availableSince.assign.undecided') }}</option>
        <option value="new">{{ t('availableSince.assign.newUpdate') }}</option>
        <option v-for="update in updates" :key="update.update_id" :value="update.update_id">
          {{ update.name ?? t('availableSince.assign.unnamed') }} · {{ formatDay(update.available_since) }}
        </option>
      </select>
    </div>
    <UpdateFields v-if="choice === 'new'" ref="fields" :draft="draft" @change="(field, value) => (typed = { ...typed, [field]: value })" />
    <button type="submit" class="btn btn-sm btn-primary" :disabled="busy || alreadyThere || choice === 'undecided'">{{ saveText }}</button>
    <button v-if="assigned > 0" type="button" class="btn btn-sm btn-outline-danger" :disabled="busy" @click="emit('remove')">
      {{ t('availableSince.assign.remove') }}
    </button>
    <button v-if="releaseOffered && list.gameRelease" type="button" class="btn btn-sm btn-link p-0" @click="typed = { ...typed, date: list.gameRelease }">
      {{ t('availableSince.assign.takeRelease', { date: formatDay(list.gameRelease) }) }}
    </button>
  </form>
  <UpdateHints :doubts="doubts" :similar="similar" @take="choice = $event" />
</template>

<style scoped>
.intro {
  flex: 1 1 14rem;
}

.update {
  flex: 0 1 13rem;
}

@media (max-width: 575.98px) {
  .update {
    flex: 1 1 8rem;
  }
}
</style>
