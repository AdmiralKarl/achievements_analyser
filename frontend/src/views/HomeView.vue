<script setup lang="ts">
/**
 * Start page in the style of Bootstrap's blog example: a featured post at the top (for now a welcome text),
 * below it fixed topics, each with a current figure as teaser and a link to its page (PLAN_frontend/PLAN.md).
 * Topics without a page yet show a "soon" badge.
 */
import { BAlert } from 'bootstrap-vue-next'
import { computed, onMounted, ref } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { StatsOverview, UnlocksSummary } from '@/api/types'
import TopicCard from '@/components/TopicCard.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const { formatNumber, formatSteamPercent } = useNumberFormat()
const { formatRelative } = useDateFormat()

const overview = ref<StatsOverview | null>(null)
const unlocksSummary = ref<UnlocksSummary | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    ;[overview.value, unlocksSummary.value] = await Promise.all([
      getJson<StatsOverview>('/api/stats/overview'),
      getJson<UnlocksSummary>('/api/stats/unlocks/summary'),
    ])
  } catch (caught) {
    error.value = errorMessage(caught)
  }
})

interface Topic {
  key: 'games' | 'players' | 'open' | 'rarity' | 'groups' | 'activity'
  icon: string
  figure: string | null
  text: string
  to: RouteLocationRaw
}

/** The figures appear once they have loaded; the cards are there from the start */
const topics = computed<Topic[]>(() => {
  const data = overview.value
  const unlocks = unlocksSummary.value
  return [
    {
      key: 'games',
      icon: 'bi-controller',
      figure: data ? formatNumber(data.games.total) : null,
      text: data
        ? t('home.topics.games.text', {
            achievements: formatNumber(data.achievements.total),
            games: formatNumber(data.games.with_achievements),
          })
        : t('home.topics.games.textLoading'),
      to: { name: 'games' },
    },
    {
      key: 'players',
      icon: 'bi-person-badge',
      figure: data ? formatNumber(data.accounts.total) : null,
      text: t('home.topics.players.text'),
      to: { name: 'players' },
    },
    { key: 'open', icon: 'bi-list-check', figure: null, text: t('home.topics.open.text'), to: { name: 'achievements-missed' } },
    {
      key: 'rarity',
      icon: 'bi-gem',
      figure: unlocks ? formatNumber(unlocks.rare.achievements) : null,
      text: unlocks ? t('home.topics.rarity.text', { limit: formatSteamPercent(unlocks.rare.below) }) : t('home.topics.rarity.textLoading'),
      to: { name: 'achievements-rarest' },
    },
    {
      key: 'groups',
      icon: 'bi-people',
      figure: data?.groups.total ? formatNumber(data.groups.total) : null,
      text: t(data?.groups.total === 0 ? 'home.topics.groups.textNone' : 'home.topics.groups.text'),
      to: { name: 'groups' },
    },
    {
      key: 'activity',
      icon: 'bi-calendar3',
      // Without a sync there is no state to speak of
      figure: unlocks?.last_fetched_at ? formatNumber(unlocks.recent.unlocks) : null,
      text: unlocks?.last_fetched_at
        ? t(
            'home.topics.activity.text',
            { days: formatNumber(unlocks.recent.days), when: formatRelative(unlocks.last_fetched_at) },
            unlocks.recent.unlocks,
          )
        : t('home.topics.activity.textLoading'),
      to: { name: 'achievements-recent' },
    },
  ]
})
</script>

<template>
  <section class="featured p-4 p-md-5 mb-4 rounded text-body-emphasis bg-body-secondary">
    <div class="col-lg-8 px-0">
      <h1 class="display-5 fw-semibold">{{ t('home.welcome.title') }}</h1>
      <p class="lead my-3">{{ t('home.welcome.text') }}</p>
      <p class="mb-0 text-body-secondary">{{ t('home.welcome.hint') }}</p>
    </div>
  </section>

  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>

  <div class="row g-3">
    <div v-for="topic in topics" :key="topic.key" class="col-md-6 col-lg-4">
      <TopicCard
        :icon="topic.icon"
        :title="t(`home.topics.${topic.key}.title`)"
        :figure="topic.figure"
        :text="topic.text"
        :to="topic.to"
      />
    </div>
  </div>
</template>

<style scoped>
/* A hint of Steam's blue in the featured post, over the theme's surface color */
.featured {
  background-image: linear-gradient(135deg, rgba(26, 159, 255, 0.18), rgba(123, 63, 191, 0.12));
}
</style>
