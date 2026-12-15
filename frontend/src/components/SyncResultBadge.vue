<script setup lang="ts">
/** How an ended sync went (syncResult). */
import { BBadge } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { QueueSync } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { syncResult } from '@/queueSync'

const { sync } = defineProps<{ sync: QueueSync }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const result = computed(() => syncResult(sync))
const VARIANTS = { failed: 'danger', aborted: 'danger', cancelled: 'secondary', gamesFailed: 'warning' } as const
</script>

<template>
  <span v-if="result === 'finished'" class="text-success-emphasis"><i class="bi bi-check-lg me-1" aria-hidden="true"></i>{{ t('queue.syncs.results.finished') }}</span>
  <BBadge v-else :variant="VARIANTS[result]">
    {{ t(`queue.syncs.results.${result}`, { count: formatNumber(sync.failed) }, sync.failed) }}
  </BBadge>
</template>
