<script setup lang="ts">
/**
 * Sub-page "Overview" of a profile (variant A of PLAN_frontend/prototyp_T3.html): the second row of key figures
 * (last unlock, perfect games, rarest unlock, Ø rarity; the four most important are in the head, useProfileTiles)
 * and how complete the data is. Lists such as "almost complete" follow later (T10).
 * Uses what PlayerProfileView has loaded, no request of its own.
 */
import { BSpinner } from 'bootstrap-vue-next'
import { computed } from 'vue'

import AchievementIcon from '@/components/AchievementIcon.vue'
import StatCard from '@/components/StatCard.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { usePlayerProfile } from '@/composables/usePlayerProfile'
import { useProfileTiles } from '@/composables/useProfileTiles'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatRelative, formatDateTime } = useDateFormat()
const { account, overview, failed } = usePlayerProfile()
const { more: tiles } = useProfileTiles(account, overview)

interface Part {
  key: 'fetched' | 'pending' | 'hidden' | 'outdated' | 'withoutAchievements'
  icon: string
  count: number
  /** Bootstrap background of its piece of the bar; null: not part of the bar */
  bar: string | null
}

const parts = computed<Part[]>(() => {
  const games = overview.value?.games
  if (!games) return []
  const { fetched, pending, hidden, schema_outdated: outdated } = games.by_status
  return [
    { key: 'fetched', icon: 'bi-check-circle text-success', count: fetched, bar: 'bg-success' },
    { key: 'pending', icon: 'bi-hourglass text-warning', count: pending, bar: 'bg-warning' },
    { key: 'hidden', icon: 'bi-eye-slash text-danger', count: hidden, bar: 'bg-danger' },
    { key: 'outdated', icon: 'bi-arrow-repeat text-info', count: outdated, bar: 'bg-info' },
    { key: 'withoutAchievements', icon: 'bi-dash-circle text-body-secondary', count: games.without_achievements, bar: null },
  ]
})

const withAchievements = computed(() => overview.value?.games?.with_achievements ?? 0)
</script>

<template>
  <p v-if="account && !account.data_shown" class="text-body-secondary">{{ t('player.overview.notShown') }}</p>
  <template v-else-if="!overview?.games">
    <div v-if="!failed" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>
  </template>
  <template v-else>
    <div class="row g-2 mb-3">
      <div v-for="tile in tiles" :key="tile.key" class="col-6 col-lg-3">
        <StatCard :label="t(`player.tiles.${tile.key}.label`)" :value="tile.value" :info="tile.info" :sub="tile.sub" :to="tile.to">
          <template v-if="tile.linked && account" #sub>
            <RouterLink
              :to="{ name: 'game', params: { appId: tile.linked.app_id }, query: { account: String(account.account_id) } }"
              :title="tile.sub ?? undefined"
              class="text-reset"
            >
              <AchievementIcon
                :name="tile.linked.name ?? tile.linked.api_name"
                :url="tile.linked.icon_url"
                :gray-url="tile.linked.icon_url"
                :size="16"
                class="me-1 align-text-bottom"
              />{{ tile.sub }}
            </RouterLink>
          </template>
          <template v-else-if="tile.to" #sub>
            <RouterLink :to="tile.to" class="text-reset">{{ tile.sub }}</RouterLink>
          </template>
        </StatCard>
      </div>
    </div>
    <section class="card">
      <h2 class="card-header h6 mb-0"><i class="bi bi-database me-2" aria-hidden="true"></i>{{ t('player.overview.title') }}</h2>
      <div class="card-body">
        <div class="row g-3 small">
          <div v-for="part in parts" :key="part.key" class="col-6 col-md">
            <i :class="['bi', part.icon, 'me-1']" aria-hidden="true"></i><strong>{{ formatNumber(part.count) }}</strong>
            <div class="text-body-secondary">{{ t(`player.overview.${part.key}`) }}</div>
          </div>
        </div>
        <div
          v-if="withAchievements > 0"
          class="progress-stacked mt-3"
          :title="t('player.overview.bar', { total: formatNumber(withAchievements) })"
          role="img"
          :aria-label="t('player.overview.bar', { total: formatNumber(withAchievements) })"
        >
          <template v-for="part in parts" :key="part.key">
            <div v-if="part.bar && part.count" class="progress" :style="{ width: `${(part.count / withAchievements) * 100}%` }">
              <div class="progress-bar" :class="part.bar"></div>
            </div>
          </template>
        </div>
        <p class="small text-body-secondary mt-2 mb-0">
          {{ t('player.overview.counted', { counted: formatNumber(overview.games.counted), total: formatNumber(withAchievements) }, withAchievements) }}
          <template v-if="account">
            ·
            <span :title="formatDateTime(account.last_fetched_at)">
              {{ t('player.overview.gamesFetched', { when: formatRelative(account.last_fetched_at) }) }}
            </span>
          </template>
        </p>
      </div>
    </section>
  </template>
</template>

<style scoped>
.progress-stacked {
  height: 8px;
}
</style>
