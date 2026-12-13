<script setup lang="ts">
/** Deleting the orphans no account owns, after asking once more (decided 2026-12-13: fresh login, all at once). */
import { BAlert, BModal } from 'bootstrap-vue-next'
import { computed } from 'vue'

import { errorMessage } from '@/api/errorMessage'
import { deleteOrphans } from '@/api/queue'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useUserChange } from '@/composables/useUserChange'
import { useI18n } from '@/i18n'

/** As the page shows them; the server deletes what has no owner when it is asked */
const { count } = defineProps<{ count: number }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ done: [message: string] }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { busy, error, send } = useUserChange(open, (message) => emit('done', message))
const generalError = computed(() => (error.value === null ? null : errorMessage(error.value)))

async function confirm(): Promise<void> {
  let deleted = 0
  await send(
    async () => (deleted = (await deleteOrphans()).deleted),
    () => t('queue.hidden.orphans.delete.done', { count: formatNumber(deleted) }, deleted),
  )
}
</script>

<template>
  <BModal
    v-model="open"
    :title="t('queue.hidden.orphans.delete.title', { count: formatNumber(count) }, count)"
    title-tag="h2"
    title-class="h5"
    :ok-title="t('queue.hidden.orphans.delete.confirm')"
    ok-variant="danger"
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
    <p class="small mb-0">{{ t('queue.hidden.orphans.delete.text') }}</p>
    <BAlert :model-value="generalError !== null" variant="danger" class="py-2 small mt-3 mb-0" role="alert">{{ generalError }}</BAlert>
  </BModal>
</template>
