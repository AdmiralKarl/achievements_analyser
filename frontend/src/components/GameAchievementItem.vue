<script setup lang="ts">
/**
 * One achievement on the game page (T7): AchievementRow without the game, with the chosen player's state, the counter
 * "k of n" (WhoCounter) and the panel with who of us has it (AchievementOwners). The lists of single achievements use
 * ListedAchievementItem instead, which loads the panel's data when opened; here the page has it all already.
 *
 * A component of its own on purpose: the page draws up to every achievement of a game (5000 with "show all"), and
 * the row's slots depend on conditions, which makes Vue update every row whenever the page renders. With plain props
 * here, opening a panel updates only the two rows whose `expanded` changed.
 * On a phone the counter is left out to give the text room; the panel has the numbers too.
 * On a page limited to a group its members show instead of the counter (GroupUnlocks), on a phone below the text.
 */
import { computed } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

import type { GameOwner, ListedAchievement } from '@/api/types'
import AchievementOwners, { type Unlocker } from '@/components/AchievementOwners.vue'
import AchievementRow from '@/components/AchievementRow.vue'
import GroupUnlocks from '@/components/GroupUnlocks.vue'
import WhoCounter from '@/components/WhoCounter.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useI18n } from '@/i18n'
import { hasUnlocked } from '@/unlocks'

const {
  achievement,
  have,
  started,
  player = null,
  expanded = false,
  showMembers = false,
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
  /** A picture per player who started the game, instead of "k of n" */
  showMembers?: boolean
  accountLink: (accountId: number) => RouteLocationRaw
}>()

const emit = defineEmits<{ toggle: [] }>()

const { t } = useI18n()
const { formatDate, formatDateTime } = useDateFormat()

const unlocks = computed(() => player?.unlocks ?? null)
/** null: nobody chosen (colored); else whether the chosen player has it */
const unlocked = computed(() => (unlocks.value === null ? null : hasUnlocked(unlocks.value, achievement.api_name)))
const unlockedAt = computed(() => (unlocked.value ? (unlocks.value?.[achievement.api_name] ?? null) : null))
const missing = computed(() => started.filter((owner) => !hasUnlocked(owner.unlocks, achievement.api_name)))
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
      <GroupUnlocks v-if="showMembers" :owners="started" :api-name="achievement.api_name" class="d-sm-none mt-1" />
    </template>
    <template #extra>
      <GroupUnlocks v-if="showMembers" :owners="started" :api-name="achievement.api_name" class="d-none d-sm-flex" />
      <WhoCounter v-else-if="started.length > 0" :have="have.length" :of="started.length" :expanded="expanded" />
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
