<script setup lang="ts">
/** Games page: key figures, games by app type and the distribution of the achievements by global unlock rate. */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AppType, PercentageDistribution, StatsOverview } from '@/api/types'
import PercentageHistogram from '@/components/PercentageHistogram.vue'
import { useNumberFormat } from '@/composables/useNumberFormat'

const { t } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()

const overview = ref<StatsOverview | null>(null)
const distribution = ref<PercentageDistribution | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    // Both at once: neither waits for the other
    ;[overview.value, distribution.value] = await Promise.all([
      getJson<StatsOverview>('/api/stats/overview'),
      getJson<PercentageDistribution>('/api/stats/achievements/global-percentage-distribution'),
    ])
  } catch (caught) {
    error.value = errorMessage(caught)
  }
})

const figures = computed(() => {
  if (!overview.value) return []
  const { games, achievements } = overview.value
  return [
    { label: t('games.figures.total'), value: games.total },
    { label: t('games.figures.withAchievements'), value: games.with_achievements },
    { label: t('games.figures.withoutAchievements'), value: games.without_achievements },
    { label: t('games.figures.achievements'), value: achievements.total },
  ]
})

/** Most frequent type first */
const byAppType = computed(() => {
  if (!overview.value) return []
  const { total, by_app_type } = overview.value.games
  return (Object.entries(by_app_type) as [AppType, number][])
    .sort(([, a], [, b]) => b - a)
    .map(([type, count]) => ({ type, count, share: total ? count / total : 0 }))
})
</script>

<template>
  <h1 class="h3 mb-4">{{ t('games.title') }}</h1>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="(overview === null || distribution === null) && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="overview && distribution">
    <div class="row g-3 mb-4">
      <div v-for="figure in figures" :key="figure.label" class="col-6 col-lg-3">
        <section class="h-100 p-3 rounded bg-body-secondary">
          <h2 class="h6 text-body-secondary mb-1">{{ figure.label }}</h2>
          <p class="fs-3 fw-semibold text-body-emphasis mb-0">{{ formatNumber(figure.value) }}</p>
        </section>
      </div>
    </div>

    <section class="mb-4">
      <h2 class="h5">{{ t('games.byAppType.title') }}</h2>
      <div class="table-responsive">
        <table class="table table-sm w-auto">
          <thead>
            <tr>
              <th scope="col">{{ t('games.byAppType.type') }}</th>
              <th scope="col" class="text-end">{{ t('games.byAppType.count') }}</th>
              <th scope="col" class="text-end">{{ t('games.byAppType.share') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in byAppType" :key="row.type">
              <td>{{ t(`appType.${row.type}`) }}</td>
              <td class="text-end">{{ formatNumber(row.count) }}</td>
              <td class="text-end">{{ formatShare(row.share) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section>
      <h2 class="h5">{{ t('games.distribution.title') }}</h2>
      <p class="small text-body-secondary">{{ t('games.distribution.description') }}</p>
      <PercentageHistogram :distribution="distribution" />
    </section>
  </template>
</template>
