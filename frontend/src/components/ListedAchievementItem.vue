<script setup lang="ts">
/**
 * One row of a list of single achievements ("easily missed", open achievements; T6) with the panel "who of us has
 * it", as on the game page (T7, variant A): AchievementRow with the game, the counter "k of n" (WhoCounter) and the
 * panel (AchievementOwners). Only our public players who started the game count.
 *
 * - The lists mix achievements of many games, so the panel loads its data only when first opened
 *   (GET /api/games/<app_id>/achievements/<api_name>/accounts) and keeps it while the row stays.
 * - The page decides which row is open (only one at a time): `expanded` in, `toggle` out.
 * - A name in the panel opens the game page in that player's view (?account=).
 * - The slots `sub` and `extra` are passed on to AchievementRow; `extra` comes after the counter.
 */
import { BSpinner } from 'bootstrap-vue-next'
import { computed, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { RouteLocationRaw } from 'vue-router'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AchievementAccount, ListedAchievement } from '@/api/types'
import AchievementOwners, { type Unlocker } from '@/components/AchievementOwners.vue'
import AchievementRow from '@/components/AchievementRow.vue'
import WhoCounter from '@/components/WhoCounter.vue'

const {
  achievement,
  have,
  owners,
  rank = null,
  forAccount = null,
  unlocked = false,
  showBar = true,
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
  expanded?: boolean
}>()

const emit = defineEmits<{ toggle: [] }>()

const { t } = useI18n()

const accounts = shallowRef<AchievementAccount[] | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const path = `/api/games/${achievement.app_id}/achievements/${encodeURIComponent(achievement.api_name)}/accounts`
    accounts.value = await getJson<AchievementAccount[]>(path)
  } catch (caught) {
    error.value = errorMessage(caught)
  } finally {
    loading.value = false
  }
}

// Loaded once; after an error the next opening tries again
watch(
  () => expanded,
  (open) => {
    if (open && accounts.value === null && !loading.value) void load()
  },
  { immediate: true },
)

const haveList = computed<Unlocker[]>(() =>
  (accounts.value ?? []).filter((account) => account.unlocked).map((account) => ({ owner: account, at: account.unlocked_at })),
)
const missingList = computed(() => (accounts.value ?? []).filter((account) => !account.unlocked))
const panelId = computed(() => `who-${achievement.app_id}-${encodeURIComponent(achievement.api_name)}`)

function accountLink(accountId: number): RouteLocationRaw {
  return { name: 'game', params: { appId: achievement.app_id }, query: { account: String(accountId) } }
}
</script>

<template>
  <AchievementRow
    :achievement="achievement"
    :rank="rank"
    :for-account="forAccount"
    :unlocked="unlocked"
    :show-bar="showBar"
    :expandable="owners > 0"
    :expanded="expanded"
    :details-id="panelId"
    @toggle="emit('toggle')"
  >
    <template #sub><slot name="sub" /></template>
    <template #extra>
      <WhoCounter v-if="owners > 0" :have="have" :of="owners" :expanded="expanded" :panel-id="panelId" @toggle="emit('toggle')" />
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
