<script setup lang="ts">
/**
 * Deleting an account in the queue area with everything stored of it, after naming what goes with it: its groups
 * (also those left with too few players) and the web users who linked it. Its games stay.
 */
import { BAlert, BModal, BSpinner } from 'bootstrap-vue-next'
import { computed } from 'vue'

import { leavesTooFew } from '@/accountDeletion'
import { errorMessage } from '@/api/errorMessage'
import { deleteAccount } from '@/api/queue'
import type { AccountTies } from '@/api/types'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'

const { accountId, name } = defineProps<{ accountId: number; name: string }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const ties = useAnswer<AccountTies>(() => (open.value ? `/api/admin/queue/accounts/${accountId}/ties` : null))
const { busy, error, send } = useUserChange(open, (message) => emit('done', message))
const generalError = computed(() => (error.value === null ? null : errorMessage(error.value)))

async function confirm(): Promise<void> {
  await send(() => deleteAccount(accountId), () => t('queue.players.delete.done', { name }))
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('queue.players.delete.title', { name })"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('queue.players.delete.confirm')"
    ok-variant="danger"
    :ok-disabled="ties.data.value === null"
    :cancel-title="t('common.cancel')"
    cancel-variant="outline-secondary"
    :header-close-label="t('common.close')"
    button-size="sm"
    :busy="busy"
    :no-close-on-backdrop="busy"
    :no-close-on-esc="busy"
    lazy
    unmount-lazy
    @ok.prevent="confirm"
  >
    <BAlert :model-value="ties.error.value !== null" variant="danger" class="py-2 small">{{ ties.error.value }}</BAlert>
    <div v-if="ties.data.value === null && ties.error.value === null" class="text-center py-2">
      <BSpinner small :label="t('common.loading')" />
    </div>
    <template v-else-if="ties.data.value">
      <p class="small">
        {{ t('queue.players.delete.text', { games: formatNumber(ties.data.value.games), unlocks: formatNumber(ties.data.value.unlocks) }) }}
      </p>
      <div v-if="ties.data.value.groups.length" class="alert alert-warning small mb-3">
        <strong>{{ t('queue.players.delete.groups', { count: ties.data.value.groups.length }, ties.data.value.groups.length) }}</strong>
        <ul class="mb-0 mt-1">
          <li v-for="group in ties.data.value.groups" :key="group.group_id">
            {{ group.name }}
            <span v-if="leavesTooFew(group)" class="text-body-secondary">
              ({{ t('queue.players.delete.tooFew', { count: group.members - 1 }, group.members - 1) }})
            </span>
          </li>
        </ul>
      </div>
      <div v-if="ties.data.value.linked_by.length" class="alert alert-warning small mb-3">
        <strong>{{ t('queue.players.delete.linkedBy', { count: ties.data.value.linked_by.length }, ties.data.value.linked_by.length) }}</strong>
        {{ ties.data.value.linked_by.join(', ') }}
      </div>
      <p class="small mb-0">{{ t('queue.players.delete.again') }}</p>
    </template>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
