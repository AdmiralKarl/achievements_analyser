<script setup lang="ts">
/**
 * One account's achievements by Steam's percentage (T9, PLAN_frontend/prototyp_T9_V2.html): PercentageHistogram with
 * two more choices, which achievements (unlocked, open or both stacked) and, for the open ones, in which games
 * (started or all). The browser remembers them like the others. The filters of the list below do not apply here.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, useId } from 'vue'

import type { AccountPercentageHistogram, PercentageHistogram as PercentageHistogramData } from '@/api/types'
import PercentageHistogram from '@/components/PercentageHistogram.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useStoredChoice } from '@/composables/useStoredChoice'
import { useI18n } from '@/i18n'

const { accountId } = defineProps<{ accountId: number }>()

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const id = useId()

const KINDS = ['unlocked', 'open', 'both'] as const
const SCOPES = ['started', 'all'] as const
const STORAGE_KEY = 'profile-histogram'
const kind = useStoredChoice(`${STORAGE_KEY}-kind`, KINDS, 'unlocked')
const scope = useStoredChoice(`${STORAGE_KEY}-games`, SCOPES, 'started')

// Both kinds of games come in one answer: switching needs no new request
const { data, loading, error } = useAnswer<AccountPercentageHistogram>(
  () => `/api/accounts/${accountId}/stats/achievements/global-percentage-distribution`,
)

const open = computed(() => (data.value === null ? null : scope.value === 'started' ? data.value.open_started : data.value.open_all))
const distribution = computed<PercentageHistogramData | null>(() => {
  if (data.value === null || open.value === null) return null
  return { bin_width: data.value.bin_width, counts: kind.value === 'open' ? open.value : data.value.unlocked }
})
const stacked = computed(() => (kind.value === 'both' ? open.value : null))

const summary = computed(() => {
  const total = [...(distribution.value?.counts ?? []), ...(stacked.value ?? [])].reduce((sum, count) => sum + count, 0)
  const key = kind.value === 'unlocked' ? 'unlocked' : (`${kind.value}${scope.value === 'started' ? 'Started' : 'All'}` as const)
  return t(`rarest.distribution.summary.${key}`, { count: formatNumber(total) }, total)
})
</script>

<template>
  <section class="card">
    <h2 class="card-header h6 mb-0"><i class="bi bi-bar-chart me-2" aria-hidden="true"></i>{{ t('rarest.distribution.title') }}</h2>
    <div class="card-body">
      <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
      <PercentageHistogram
        v-if="distribution"
        :distribution="distribution"
        :open="stacked"
        :gray="kind === 'open'"
        :summary="summary"
        :storage-key="STORAGE_KEY"
        default-width="1"
        :class="{ 'opacity-50': loading }"
      >
        <template #controls>
          <div class="btn-group btn-group-sm" role="group" :aria-label="t('rarest.distribution.kind')">
            <template v-for="option in KINDS" :key="option">
              <input :id="`${id}-k${option}`" v-model="kind" type="radio" class="btn-check" :value="option" :name="`${id}-kind`" />
              <label class="btn btn-outline-secondary" :for="`${id}-k${option}`">{{ t(`rarest.distribution.${option}`) }}</label>
            </template>
          </div>
          <div v-if="kind !== 'unlocked'" class="btn-group btn-group-sm" role="group" :aria-label="t('openList.scope.label')">
            <template v-for="option in SCOPES" :key="option">
              <input :id="`${id}-s${option}`" v-model="scope" type="radio" class="btn-check" :value="option" :name="`${id}-scope`" />
              <label class="btn btn-outline-secondary" :for="`${id}-s${option}`">{{ t(`openList.scope.${option}`) }}</label>
            </template>
          </div>
        </template>
      </PercentageHistogram>
      <div v-else-if="error === null" class="text-center py-4">
        <BSpinner :label="t('common.loading')" />
      </div>
    </div>
  </section>
</template>
