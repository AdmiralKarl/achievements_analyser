<script setup lang="ts">
/** What an account sync did with its games; failed ones stand out. */
import type { QueueSync } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { sync } = defineProps<{ sync: QueueSync }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const COUNTERS = ['imported', 'updated', 'linked', 'skipped', 'hidden'] as const
</script>

<template>
  <span class="small text-body-secondary">
    <template v-for="(counter, index) in COUNTERS" :key="counter">
      <template v-if="index > 0"> · </template>{{ t(`queue.syncs.counters.${counter}`) }} <span class="num">{{ formatNumber(sync[counter]) }}</span>
    </template>
    <template v-if="sync.failed > 0">
      · <span class="text-warning-emphasis fw-semibold">{{ t('queue.syncs.counters.failed') }} <span class="num">{{ formatNumber(sync.failed) }}</span></span>
    </template>
  </span>
</template>
