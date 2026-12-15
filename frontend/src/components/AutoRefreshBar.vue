<script setup lang="ts">
/** Says whether a page refreshes itself (useAutoRefresh) and since when its data is, with a button to stop it. */
import { BButton } from 'bootstrap-vue-next'

import { AUTO_REFRESH_MS } from '@/composables/useAutoRefresh'
import { useDateFormat } from '@/composables/useDateFormat'
import { useI18n } from '@/i18n'

const { on, loadedAt } = defineProps<{
  on: boolean
  /** When the data shown was loaded (ISO 8601); null before the first answer */
  loadedAt: string | null
}>()
const emit = defineEmits<{ toggle: [] }>()

const { t } = useI18n()
const { formatClock } = useDateFormat()
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-2 small text-body-secondary mb-3">
    <span :class="{ 'text-success-emphasis': on }">
      <i :class="['bi', on ? 'bi-broadcast' : 'bi-pause-circle', 'me-1']" aria-hidden="true"></i>
      {{ on ? t('queue.live.on', { seconds: AUTO_REFRESH_MS / 1000 }) : t('queue.live.off') }}
    </span>
    <span v-if="loadedAt">· {{ t('queue.live.loadedAt', { time: formatClock(loadedAt) }) }}</span>
    <BButton variant="link" size="sm" class="p-0" @click="emit('toggle')">
      {{ on ? t('queue.live.stop') : t('queue.live.go') }}
    </BButton>
  </div>
</template>
