<script setup lang="ts">
/** First page of "Games" (T13): key figures and the games by app type. */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { AppType, StatsOverview } from '@/api/types'
import StatCard from '@/components/StatCard.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()

const { data: overview, error } = useAnswer<StatsOverview>('/api/stats/overview')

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
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="overview === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>
  <template v-if="overview">
    <div class="row g-3 mb-4">
      <div v-for="figure in figures" :key="figure.label" class="col-6 col-xl-3">
        <StatCard :label="figure.label" :value="formatNumber(figure.value)" />
      </div>
    </div>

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
  </template>
</template>
