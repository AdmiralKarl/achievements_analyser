<script setup lang="ts">
/** What a sync did with its games; failed ones stand out. */
import { computed } from 'vue'

import type { QueueSync } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'
import { untargetedTexts } from '@/queueSync'

const { sync } = defineProps<{ sync: QueueSync }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
/** Without a target every game is known already, and nothing is linked */
const counters = computed(() =>
  untargetedTexts(sync)
    ? ([['reimported', 'imported'], ['updated', 'updated'], ['skipped', 'skipped']] as const)
    : ([['imported', 'imported'], ['updated', 'updated'], ['linked', 'linked'], ['skipped', 'skipped'], ['hidden', 'hidden']] as const),
)
</script>

<template>
  <span class="small text-body-secondary">
    <template v-for="([label, counter], index) in counters" :key="counter">
      <template v-if="index > 0"> · </template>{{ t(`queue.syncs.counters.${label}`) }} <span class="num">{{ formatNumber(sync[counter]) }}</span>
    </template>
    <template v-if="sync.failed > 0">
      · <span class="text-warning-emphasis fw-semibold">{{ t('queue.syncs.counters.failed') }} <span class="num">{{ formatNumber(sync.failed) }}</span></span>
    </template>
  </span>
</template>
