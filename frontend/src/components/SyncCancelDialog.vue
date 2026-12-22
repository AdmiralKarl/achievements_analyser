<script setup lang="ts">
/** Asks before a sync is cancelled; games stored by then stay. */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'

import { cancelSync } from '@/api/queue'
import { errorMessage } from '@/api/errorMessage'
import type { QueueSync } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useSyncName } from '@/composables/useSyncName'
import { useI18n } from '@/i18n'
import { untargetedTexts } from '@/queueSync'

const { sync } = defineProps<{ sync: QueueSync }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const busy = ref(false)
const error = ref<string | null>(null)
const nameOf = useSyncName()
const texts = computed(() => untargetedTexts(sync))
const title = computed(() => (texts.value ? t(`queue.${texts.value}.cancel.title`) : t('queue.cancelDialog.title', { name: nameOf(sync) })))
const text = computed(() => {
  const what =
    sync.status === 'running'
      ? t(texts.value ? `queue.${texts.value}.cancel.running` : 'queue.cancelDialog.running', { done: formatNumber(sync.done), planned: formatNumber(sync.planned) })
      : t('queue.cancelDialog.waiting')
  if (sync.trigger !== 'schedule') return what
  return `${what} ${t(sync.kind === 'percentages' ? 'queue.percentages.cancel.schedule' : 'queue.cancelDialog.schedule')}`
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
    emit('done', texts.value ? t(`queue.${texts.value}.cancel.done`) : t('queue.cancelDialog.done', { name: nameOf(sync) }))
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
    :title="title"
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
