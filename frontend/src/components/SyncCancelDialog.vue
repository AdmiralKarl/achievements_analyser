<script setup lang="ts">
/** Asks before a sync is cancelled; games stored by then stay. */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'

import { cancelSync } from '@/api/queue'
import { errorMessage } from '@/api/errorMessage'
import type { QueueSync } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { syncName } from '@/queueSync'

const { sync } = defineProps<{ sync: QueueSync }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const busy = ref(false)
const error = ref<string | null>(null)
const name = computed(() => syncName(sync) ?? t('queue.app', { appId: sync.app_id ?? '?' }))
const text = computed(() => {
  const what =
    sync.status === 'running'
      ? t('queue.cancelDialog.running', { done: formatNumber(sync.done), planned: formatNumber(sync.planned) })
      : t('queue.cancelDialog.waiting')
  return sync.trigger === 'schedule' ? `${what} ${t('queue.cancelDialog.schedule')}` : what
})

watch(open, (isOpen) => {
  if (isOpen) error.value = null
}, { immediate: true })

async function confirm(): Promise<void> {
  if (busy.value) return
  busy.value = true
  error.value = null
  try {
    await cancelSync(sync.sync_id)
    open.value = false
    emit('done', t('queue.cancelDialog.done', { name: name.value }))
  } catch (caught) {
    error.value = errorMessage(caught)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('queue.cancelDialog.title', { name })"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('queue.syncs.cancel')"
    ok-variant="danger"
    :cancel-title="t('queue.cancelDialog.keep')"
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
    <p class="small mb-0">{{ text }}</p>
    <BAlert :model-value="error !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ error }}</BAlert>
  </BModal>
</template>
