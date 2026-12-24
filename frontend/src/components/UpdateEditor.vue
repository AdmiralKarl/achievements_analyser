<script setup lang="ts">
/** Changes or deletes an entered update, for all its achievements. */
import { computed, onMounted, ref, useTemplateRef } from 'vue'

import type { DatedList, PlacedAchievement } from '@/achievementDates'
import type { UpdateValues } from '@/api/availableSince'
import type { GameUpdate } from '@/api/types'
import UpdateFields from '@/components/UpdateFields.vue'
import UpdateHints from '@/components/UpdateHints.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { doubtsAbout, draftOf, similarUpdate, valuesOf, type UpdateDraft } from '@/updateSelection'

const { update, members, cards, updates, list, busy } = defineProps<{
  update: GameUpdate
  members: readonly PlacedAchievement[]
  /** How many cards its achievements are in */
  cards: number
  updates: readonly GameUpdate[]
  list: DatedList
  busy: boolean
}>()
const emit = defineEmits<{ save: [values: UpdateValues]; remove: []; cancel: [] }>()

const { t } = useI18n()
const { formatDay } = useDateFormat()
const { formatNumber } = useNumberFormat()

const draft = ref<UpdateDraft>(draftOf(update))
const doubts = computed(() => doubtsAbout(draft.value.date, members, members, list))
const similar = computed(() => similarUpdate(draft.value, updates, update.update_id))

const fields = useTemplateRef('fields')
onMounted(() => fields.value?.focusName())
</script>

<template>
  <div class="d-flex flex-wrap gap-2 align-items-start">
    <div class="intro me-auto">
      <strong class="text-break">
        {{ update.name === null ? t('availableSince.edit.titleUnnamed', { date: formatDay(update.available_since) }) : t('availableSince.edit.title', { name: update.name }) }}
      </strong>
      <div class="small text-body-secondary">
        {{ t('availableSince.edit.scope', { count: formatNumber(members.length) }, members.length) }}
        {{ cards > 1 ? t('availableSince.edit.otherCards', { count: formatNumber(cards - 1) }, cards - 1) : '' }}
      </div>
    </div>
    <button type="button" class="btn btn-sm btn-outline-secondary" @click="emit('cancel')">{{ t('common.cancel') }}</button>
  </div>
  <form class="d-flex flex-wrap align-items-end gap-2 mt-2" @submit.prevent="emit('save', valuesOf(draft))">
    <UpdateFields ref="fields" :draft="draft" @change="(field, value) => (draft = { ...draft, [field]: value })" />
    <button type="submit" class="btn btn-sm btn-primary" :disabled="busy">{{ t('availableSince.edit.save') }}</button>
    <button type="button" class="btn btn-sm btn-outline-danger" :disabled="busy" @click="emit('remove')">{{ t('availableSince.edit.delete') }}</button>
  </form>
  <UpdateHints :doubts="doubts" :similar="similar" editing />
</template>

<style scoped>
.intro {
  flex: 1 1 14rem;
}
</style>
