<script setup lang="ts">
/** Start page: key figures of the whole database, styled like the "featured post" of Bootstrap's blog example. */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { StatsOverview } from '@/api/types'
import { useNumberFormat } from '@/composables/useNumberFormat'

const { t } = useI18n()
const { formatNumber } = useNumberFormat()

const overview = ref<StatsOverview | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    overview.value = await getJson<StatsOverview>('/api/stats/overview')
  } catch (caught) {
    error.value = errorMessage(caught)
  }
})
</script>

<template>
  <h1 class="visually-hidden">{{ t('home.title') }}</h1>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="overview === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>

  <div v-if="overview" class="row g-4">
    <div class="col-md-6">
      <section class="h-100 p-4 p-md-5 rounded text-body-emphasis bg-body-secondary">
        <h2 class="display-4 fst-italic">{{ formatNumber(overview.games.total) }}</h2>
        <p class="lead my-3">
          {{ t('home.games.label') }}<br />
          <span class="text-body-secondary">
            {{
              t('home.games.split', {
                with: formatNumber(overview.games.with_achievements),
                without: formatNumber(overview.games.without_achievements),
              })
            }}
          </span>
        </p>
        <p class="lead mb-0">
          <RouterLink :to="{ name: 'games' }" class="text-body-emphasis fw-bold">{{ t('home.games.more') }}</RouterLink>
        </p>
      </section>
    </div>
    <div class="col-md-6">
      <section class="h-100 p-4 p-md-5 rounded text-body-emphasis bg-body-secondary">
        <h2 class="display-4 fst-italic">{{ formatNumber(overview.accounts.total) }}</h2>
        <p class="lead my-3 mb-0">{{ t('home.accounts.label') }}</p>
      </section>
    </div>
  </div>
</template>
