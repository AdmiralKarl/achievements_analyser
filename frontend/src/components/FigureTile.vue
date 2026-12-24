<script setup lang="ts">
/** A StatCard whose line below may be a link: to the game of the achievement it names, else where the value leads (`to`) */
import type { LocationQueryRaw, RouteLocationRaw } from 'vue-router'

import type { UnlockedAchievementName } from '@/api/types'
import AchievementIcon from '@/components/AchievementIcon.vue'
import StatCard from '@/components/StatCard.vue'

const {
  label,
  value,
  info,
  sub,
  achievement = null,
  gameQuery = {},
  to = undefined,
} = defineProps<{
  label: string
  /** Already formatted */
  value: string
  info: string
  sub: string | null
  achievement?: UnlockedAchievementName | null
  /** For the page of the achievement's game, e.g. whose progress it shows */
  gameQuery?: LocationQueryRaw
  to?: RouteLocationRaw
}>()
</script>

<template>
  <StatCard :label="label" :value="value" :info="info" :sub="sub" :to="to">
    <template v-if="achievement" #sub>
      <RouterLink :to="{ name: 'game', params: { appId: achievement.app_id }, query: gameQuery }" :title="sub ?? undefined" class="text-reset">
        <AchievementIcon
          :name="achievement.name ?? achievement.api_name"
          :url="achievement.icon_url"
          :gray-url="achievement.icon_url"
          :size="16"
          class="me-1 align-text-bottom"
        />{{ sub }}
      </RouterLink>
    </template>
    <template v-else-if="to" #sub>
      <RouterLink :to="to" class="text-reset">{{ sub }}</RouterLink>
    </template>
  </StatCard>
</template>
