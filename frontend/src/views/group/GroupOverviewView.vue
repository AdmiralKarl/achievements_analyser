<script setup lang="ts">
/**
 * Sub-page "Overview" of a group: the second row of key figures (the four most important are in the head, useGroupTiles)
 * and the topics as on the start page, each with a figure of the group and a link.
 * Players and games are sub-pages of the group; the others are the lists of the achievements page, limited to it.
 */
import { BAlert } from 'bootstrap-vue-next'
import { computed } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

import type { AccountFigures, UnlocksSummary } from '@/api/types'
import FigureTile from '@/components/FigureTile.vue'
import TopicCard from '@/components/TopicCard.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useDateFormat } from '@/composables/useDateFormat'
import { useGroupPage } from '@/composables/useGroupPage'
import { useGroupTiles } from '@/composables/useGroupTiles'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { filteredApiPath, groupRoute } from '@/groupChoice'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const { formatNumber, formatShare, formatSteamPercent } = useNumberFormat()
const { formatRelative } = useDateFormat()
const page = useGroupPage()
const { choice, group, figures, countedMembers, isPair } = page
const { more: tiles } = useGroupTiles(page)

const { data: progress, error: progressError } = useAnswer<AccountFigures[]>(() => filteredApiPath('/api/stats/accounts/progress', choice.value))
const { data: unlocks, error: unlocksError } = useAnswer<UnlocksSummary>(() => filteredApiPath('/api/stats/unlocks/summary', choice.value))
const error = computed(() => progressError.value ?? unlocksError.value)

/** The member with the highest average completion, the first by name if several have it; null while loading or without any unlock */
const leader = computed(() => {
  const averages = new Map(progress.value?.map((figure) => [figure.account_id, figure.average_completion]))
  let best: { name: string; average: number } | null = null
  for (const { account_id: accountId, name } of countedMembers.value) {
    const average = averages.get(accountId) ?? null
    if (average !== null && (best === null || average > best.average)) best = { name, average }
  }
  return best
})

/** Two players own every game of theirs both; more telling is in how many of them each has something the other lacks */
const games = computed(() => {
  const data = figures.value?.games
  if (!data) return null
  return isPair.value
    ? { count: data.complemented, text: t('group.topics.games.textPair', {}, data.complemented) }
    : { count: data.owned_by_all, text: t('group.topics.games.text', {}, data.owned_by_all) }
})

interface Topic {
  key: 'players' | 'games' | 'open' | 'rarity' | 'activity'
  icon: string
  figure: string | null
  text: string
  to: RouteLocationRaw
}

const listRoute = (name: string): RouteLocationRaw => ({ name, query: { ...choice.value } })

/** The figures appear once they have loaded; the cards are there from the start */
const topics = computed<Topic[]>(() => {
  const summary = unlocks.value
  return [
    {
      key: 'players',
      icon: 'bi-person-badge',
      figure: group.value ? formatNumber(group.value.members.length) : null,
      text: leader.value
        ? t('group.topics.players.text', { name: leader.value.name, share: formatShare(leader.value.average / 100) })
        : t('group.topics.players.textLoading'),
      to: groupRoute(choice.value, 'players'),
    },
    {
      key: 'games',
      icon: 'bi-controller',
      figure: games.value ? formatNumber(games.value.count) : null,
      text: games.value?.text ?? '',
      to: groupRoute(choice.value, 'games'),
    },
    { key: 'open', icon: 'bi-list-check', figure: null, text: t('group.topics.open.text'), to: listRoute('achievements-missed') },
    {
      key: 'rarity',
      icon: 'bi-gem',
      figure: summary ? formatNumber(summary.rare.achievements) : null,
      text: summary
        ? t('group.topics.rarity.text', { limit: formatSteamPercent(summary.rare.below) }, summary.rare.achievements)
        : t('group.topics.rarity.textLoading'),
      to: listRoute('achievements-rarest'),
    },
    {
      key: 'activity',
      icon: 'bi-calendar3',
      figure: summary?.last_fetched_at ? formatNumber(summary.recent.unlocks) : null,
      text: summary?.last_fetched_at
        ? t(
            'home.topics.activity.text',
            { days: formatNumber(summary.recent.days), when: formatRelative(summary.last_fetched_at) },
            summary.recent.unlocks,
          )
        : t('group.topics.activity.textLoading'),
      to: listRoute('achievements-recent'),
    },
  ]
})
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div class="row g-2 mb-3">
    <div v-for="tile in tiles" :key="tile.key" class="col-6 col-lg-3">
      <FigureTile :label="tile.label" :value="tile.value" :info="tile.info" :sub="tile.sub" :achievement="tile.achievement" :game-query="{ ...choice }" />
    </div>
  </div>
  <div class="row g-3">
    <div v-for="topic in topics" :key="topic.key" class="col-md-6 col-xl-4">
      <TopicCard :icon="topic.icon" :title="t(`group.topics.${topic.key}.title`)" :figure="topic.figure" :text="topic.text" :to="topic.to" />
    </div>
  </div>
  <p class="small text-body-secondary mt-3">{{ t('group.topicsHint') }}</p>
</template>
