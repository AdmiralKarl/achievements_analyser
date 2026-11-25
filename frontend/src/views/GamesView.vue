<script setup lang="ts">
/**
 * Games page: key figures, games by app type, the distribution of the achievements by global unlock rate and the
 * games themselves by global unlock rate.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AppType, GamePercentageSummary, PercentageDistribution, StatsOverview } from '@/api/types'
import GamePercentageSwarm from '@/components/GamePercentageSwarm.vue'
import PercentageHistogram from '@/components/PercentageHistogram.vue'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { languageOf } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()

const overview = ref<StatsOverview | null>(null)
const distribution = ref<PercentageDistribution | null>(null)
const error = ref<string | null>(null)

// Game and achievement names come in the chosen language, so a language switch loads them again
const summary = ref<GamePercentageSummary[] | null>(null)
const summaryError = ref<string | null>(null)

async function loadSummary(): Promise<void> {
  const language = languageOf(locale.value)
  summaryError.value = null
  try {
    const answer = await getJson<GamePercentageSummary[]>(`/api/stats/games/global-percentage-summary?lang=${encodeURIComponent(language)}`)
    // An older answer arriving after a quick second switch must not replace the newer one
    if (languageOf(locale.value) === language) summary.value = answer
  } catch (caught) {
    summaryError.value = errorMessage(caught)
  }
}
watch(locale, loadSummary)

onMounted(async () => {
  void loadSummary()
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

    <section class="mb-4">
      <h2 class="h5">{{ t('games.distribution.title') }}</h2>
      <p class="small text-body-secondary">{{ t('games.distribution.description') }}</p>
      <PercentageHistogram :distribution="distribution" />
    </section>

    <section>
      <h2 class="h5">{{ t('games.swarm.title') }}</h2>
      <p class="small text-body-secondary">{{ t('games.swarm.description') }}</p>
      <BAlert :model-value="summaryError !== null" variant="danger">{{ summaryError }}</BAlert>
      <GamePercentageSwarm v-if="summary" :games="summary" />
      <div v-else-if="summaryError === null" class="text-center py-4">
        <BSpinner :label="t('common.loading')" />
      </div>
    </section>
  </template>
</template>
