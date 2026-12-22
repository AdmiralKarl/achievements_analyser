<script setup lang="ts">
/** Asks before every stored game is imported again, and says how many there are and how long that takes at least. */
import { BAlert, BModal, BSpinner } from 'bootstrap-vue-next'
import { computed } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import { importAllGames } from '@/api/queue'
import type { AllGamesEffort } from '@/api/types'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'

const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const { formatNumber, formatPlaytime } = useNumberFormat()
const effort = useAnswer<AllGamesEffort>(() => (open.value ? '/api/admin/queue/games/import' : null))
const { busy, error, send } = useUserChange(open, (message) => emit('done', message))
const generalError = computed(() => (error.value === null ? null : errorMessage(error.value)))

async function confirm(): Promise<void> {
  let sent = true
  await send(
    async () => (sent = (await importAllGames()).sent),
    () => t(sent ? 'queue.syncs.queued' : 'queue.syncs.queuedLater', { name: t('queue.allGames.name') }),
  )
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('queue.allGames.title')"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('queue.allGames.confirm')"
    :ok-disabled="effort.data.value === null || effort.data.value.games === 0"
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
    <BAlert :model-value="effort.error.value !== null" variant="danger" class="py-2 small">{{ effort.error.value }}</BAlert>
    <div v-if="effort.data.value === null && effort.error.value === null" class="text-center py-2">
      <BSpinner small :label="t('common.loading')" />
    </div>
    <template v-else-if="effort.data.value">
      <p class="small">
        {{ t('queue.allGames.text', { count: formatNumber(effort.data.value.games) }, effort.data.value.games) }}
        <strong>{{ t('queue.allGames.duration', { duration: formatPlaytime(Math.ceil(effort.data.value.seconds / 60)) }) }}</strong>
      </p>
      <p class="small mb-0">{{ t('queue.allGames.waits') }}</p>
    </template>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
