<script setup lang="ts">
/** Sub-page "Overview" of a group (T12): its topics as on the start page, each with a figure of the group and a link. */
import { BAlert } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { AccountProgress } from '@/api/types'
import TopicCard from '@/components/TopicCard.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useGroupPage } from '@/composables/useGroupPage'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { filteredApiPath, groupRoute } from '@/groupChoice'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()
const { choice, group, figures, countedMembers, isPair } = useGroupPage()

const { data: progress, error } = useAnswer<AccountProgress[]>(() => filteredApiPath('/api/stats/accounts/progress', choice.value))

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
  const count = isPair.value ? data.complemented : data.owned_by_all
  return { figure: formatNumber(count), text: t(isPair.value ? 'group.topics.games.textPair' : 'group.topics.games.text', {}, count) }
})
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div class="row g-3">
    <div class="col-md-6 col-xl-4">
      <TopicCard
        icon="bi-person-badge"
        :title="t('group.topics.players.title')"
        :figure="group ? formatNumber(group.members.length) : null"
        :text="leader ? t('group.topics.players.text', { name: leader.name, share: formatShare(leader.average / 100) }) : t('group.topics.players.textLoading')"
        :to="groupRoute(choice, 'players')"
      />
    </div>
    <div v-if="games" class="col-md-6 col-xl-4">
      <TopicCard icon="bi-controller" :title="t('group.topics.games.title')" :figure="games.figure" :text="games.text" :to="groupRoute(choice, 'games')" />
    </div>
  </div>
</template>
