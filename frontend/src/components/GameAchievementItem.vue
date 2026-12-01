<script setup lang="ts">
/**
 * One achievement on the game page (T7): AchievementRow without the game, with the chosen player's state, the counter
 * "k of n" (WhoCounter) and the panel with who of us has it (AchievementOwners). The lists of single achievements use
 * ListedAchievementItem instead, which loads the panel's data when opened; here the page has it all already.
 *
 * A component of its own on purpose: the page draws up to every achievement of a game (5000 with "show all"), and
 * the row's slots depend on conditions, which makes Vue update every row whenever the page renders. With plain props
 * here, opening a panel updates only the two rows whose `expanded` changed.
 * On a phone the counter is left out to give the text room; a tap on the row opens the panel with the numbers.
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { RouteLocationRaw } from 'vue-router'

import type { GameOwner, ListedAchievement } from '@/api/types'
import AchievementOwners, { type Unlocker } from '@/components/AchievementOwners.vue'
import AchievementRow from '@/components/AchievementRow.vue'
import WhoCounter from '@/components/WhoCounter.vue'
import { useDateFormat } from '@/composables/useDateFormat'

const {
  achievement,
  have,
  started,
  player = null,
  expanded = false,
  accountLink,
} = defineProps<{
  achievement: ListedAchievement
  /** Who of us has it */
  have: Unlocker[]
  /** Our owners with at least one unlock: the "n" of "k of n" */
  started: GameOwner[]
  /** The chosen player with known unlocks; null without one */
  player?: GameOwner | null
  expanded?: boolean
  accountLink: (accountId: number) => RouteLocationRaw
}>()

const emit = defineEmits<{ toggle: [] }>()

const { t } = useI18n()
const { formatDate, formatDateTime } = useDateFormat()

const unlocks = computed(() => player?.unlocks ?? null)
/** null: nobody chosen (colored); else whether the chosen player has it */
const unlocked = computed(() => (unlocks.value === null ? null : achievement.api_name in unlocks.value))
const unlockedAt = computed(() => unlocks.value?.[achievement.api_name] ?? null)
const missing = computed(() => started.filter((owner) => !(achievement.api_name in (owner.unlocks ?? {}))))
const panelId = computed(() => `who-${encodeURIComponent(achievement.api_name)}`)
</script>

<template>
  <AchievementRow
    :achievement="achievement"
    :show-game="false"
    :unlocked="unlocked"
    :expandable="started.length > 0"
    :expanded="expanded"
    :details-id="panelId"
    @toggle="emit('toggle')"
  >
    <template #sub>
      <div v-if="player && unlocked" class="small unlocked-line">
        <i class="bi bi-check2 me-1" aria-hidden="true"></i>
        <span v-if="unlockedAt" :title="formatDateTime(unlockedAt)">
          {{ t('gamePage.achievements.unlockedOn', { name: player.name, date: formatDate(unlockedAt) }) }}
        </span>
        <template v-else>{{ t('gamePage.achievements.unlocked', { name: player.name }) }}</template>
      </div>
    </template>
    <template #extra>
      <WhoCounter
        v-if="started.length > 0"
        :have="have.length"
        :of="started.length"
        :expanded="expanded"
        :panel-id="panelId"
        @toggle="emit('toggle')"
      />
    </template>
    <template #details>
      <AchievementOwners :have="have" :missing="missing" :account-link="accountLink" />
    </template>
  </AchievementRow>
</template>

<style scoped>
.unlocked-line {
  color: var(--bs-success-text-emphasis);
}
</style>
