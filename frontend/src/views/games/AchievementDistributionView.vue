<script setup lang="ts">
/** "Distribution of achievements" (T13): how many achievements have which global unlock rate. */
import { BAlert, BSpinner } from 'bootstrap-vue-next'

import type { PercentageHistogram as PercentageHistogramData } from '@/api/types'
import PercentageHistogram from '@/components/PercentageHistogram.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useI18n } from '@/i18n'

const { t } = useI18n()

const { data: distribution, error } = useAnswer<PercentageHistogramData>('/api/stats/achievements/global-percentage-distribution')
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="distribution === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>
  <PercentageHistogram v-if="distribution" :distribution="distribution" mark-rare />
</template>
