<script setup lang="ts">
/** A failed request: the message and, if it can be asked again, a button for that. Nothing without a message. */
import { BAlert, BButton } from 'bootstrap-vue-next'

import { useI18n } from '@/i18n'

const { message, retry = undefined, busy = false } = defineProps<{
  message: string | null
  /** e.g. reload() of useAnswer; without it there is no button */
  retry?: () => void
  /** The request runs again: the button waits */
  busy?: boolean
}>()

const { t } = useI18n()
</script>

<template>
  <!-- The flex box inside: d-flex on the alert itself would beat the display: none of a hidden one (!important) -->
  <BAlert :model-value="message !== null" variant="danger" class="py-2">
    <div class="d-flex flex-wrap align-items-center gap-2">
      <span class="me-auto">{{ message }}</span>
      <BButton v-if="retry" size="sm" variant="outline-danger" :disabled="busy" @click="retry()">
        <i class="bi bi-arrow-clockwise me-1" aria-hidden="true"></i>{{ t('common.retry') }}
      </BButton>
    </div>
  </BAlert>
</template>
