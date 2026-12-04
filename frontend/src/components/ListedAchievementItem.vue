<script setup lang="ts">
/**
 * One row of a list of single achievements ("easily missed", open achievements; T6) with the panel "who of us has
 * it", as on the game page (T7, variant A): AchievementRow with the game, the counter "k of n" (WhoCounter) and the
 * panel (AchievementOwners). Only our public players who started the game count.
 *
 * - The lists mix achievements of many games, so the panel loads its data only when opened
 *   (GET /api/games/<app_id>/achievements/<api_name>/accounts). On a page limited to a group only its members are in it.
 * - The page decides which row is open (only one at a time): `expanded` in, `toggle` out.
 * - A name in the panel opens the game page in that player's view (?account=).
 * - The slots `sub`, `below-name` and `extra` are passed on to AchievementRow; `extra` comes after the counter.
 */
import { BSpinner } from 'bootstrap-vue-next'
import { computed, watch } from 'vue'

import type { AchievementAccount, ListedAchievement } from '@/api/types'
import AchievementOwners, { type Unlocker } from '@/components/AchievementOwners.vue'
import AchievementRow from '@/components/AchievementRow.vue'
import WhoCounter from '@/components/WhoCounter.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useChosenGroup } from '@/composables/useChosenGroup'
import { useGameLink } from '@/composables/useGameLink'
import { filteredApiPath } from '@/groupChoice'
import { useI18n } from '@/i18n'

const {
  achievement,
  have,
  owners,
  rank = null,
  forAccount = null,
  unlocked = false,
  showBar = true,
  marked = '',
  markDescription = false,
  expanded = false,
} = defineProps<{
  achievement: ListedAchievement
  /** How many of `owners` have it */
  have: number
  /** Our public players who started the game: the "n" of "k of n" */
  owners: number
  rank?: number | null
  /** The game page opens in this player's view (?account=) */
  forAccount?: number | null
  /** As in AchievementRow: null colors the icon without marking the row */
  unlocked?: boolean | null
  showBar?: boolean
  /** As in AchievementRow: the text of a search, and whether it is marked in the description too */
  marked?: string
  markDescription?: boolean
  expanded?: boolean
}>()

const emit = defineEmits<{ toggle: [] }>()

const { t } = useI18n()
const { choice } = useChosenGroup()
const linkTo = useGameLink()

const path = computed(() =>
  filteredApiPath(`/api/games/${achievement.app_id}/achievements/${encodeURIComponent(achievement.api_name)}/accounts`, choice.value),
)
const { data: accounts, error } = useAnswer<AchievementAccount[]>(() => (expanded ? path.value : null))
// What was loaded is about other players
watch(path, () => (accounts.value = null))

const haveList = computed<Unlocker[]>(() =>
  (accounts.value ?? []).filter((account) => account.unlocked).map((account) => ({ owner: account, at: account.unlocked_at })),
)
const missingList = computed(() => (accounts.value ?? []).filter((account) => !account.unlocked))
const panelId = computed(() => `who-${achievement.app_id}-${encodeURIComponent(achievement.api_name)}`)

const accountLink = (accountId: number) => linkTo(achievement.app_id, accountId)
</script>

<template>
  <AchievementRow
    :achievement="achievement"
    :rank="rank"
    :for-account="forAccount"
    :unlocked="unlocked"
    :show-bar="showBar"
    :marked="marked"
    :mark-description="markDescription"
    :expandable="owners > 0"
    :expanded="expanded"
    :details-id="panelId"
    @toggle="emit('toggle')"
  >
    <template #sub><slot name="sub" /></template>
    <template #below-name><slot name="below-name" /></template>
    <template #extra>
      <WhoCounter v-if="owners > 0" :have="have" :of="owners" :expanded="expanded" />
      <slot name="extra" />
    </template>
    <template #details>
      <p v-if="error" class="small text-danger mb-0">{{ error }}</p>
      <div v-else-if="accounts === null" class="text-center py-2">
        <BSpinner small :label="t('whoHasIt.loading')" />
      </div>
      <AchievementOwners v-else :have="haveList" :missing="missingList" :account-link="accountLink" />
    </template>
  </AchievementRow>
</template>
