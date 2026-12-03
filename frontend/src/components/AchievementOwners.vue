<script setup lang="ts">
/**
 * Who of us has an achievement (T7, PLAN_frontend/prototyp_T7_V2.html, variant A), shown in the panel below its row:
 * on the left those who have it with the date, earliest first and the first one marked; on the right those who lack
 * it with their playtime, most first. Only owners who started the game count, as in the counter "k of n" (WhoCounter).
 * Used on the game page and, since the Nachbesserungen vor T9, below the rows of the lists of single achievements.
 * Where a name leads, the page decides (accountLink): on the game page and in the lists the game in that player's
 * view (?account=).
 */
import { computed } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useChosenGroup } from '@/composables/useChosenGroup'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

/** What the panel shows of an account; GameOwner and AchievementAccount (api/types.ts) both fit */
export interface OwnerEntry {
  account_id: number
  name: string
  avatar_url: string | null
  playtime_minutes: number
}

export interface Unlocker {
  owner: OwnerEntry
  /** ISO 8601; null if Steam gave no time */
  at: string | null
}

const { have, missing, accountLink } = defineProps<{
  /** In any order */
  have: Unlocker[]
  /** In any order */
  missing: OwnerEntry[]
  accountLink: (accountId: number) => RouteLocationRaw
}>()

const { t, locale } = useI18n()
const { choice } = useChosenGroup()
const { formatDate, formatDateTime } = useDateFormat()
const { formatNumber, formatPlaytime } = useNumberFormat()

const byName = (a: OwnerEntry, b: OwnerEntry) => a.name.localeCompare(b.name, locale.value)
/** Earliest first, unknown times last; ISO 8601 in UTC sorts as text */
const sortedHave = computed(() =>
  [...have].sort((a, b) => (a.at === b.at ? byName(a.owner, b.owner) : a.at === null ? 1 : b.at === null ? -1 : a.at < b.at ? -1 : 1)),
)
const sortedMissing = computed(() => [...missing].sort((a, b) => b.playtime_minutes - a.playtime_minutes || byName(a, b)))
// Only a known time can be the first
const first = computed(() => (sortedHave.value[0]?.at ? sortedHave.value[0] : null))
</script>

<template>
  <div class="row g-3">
    <section class="col-md-6">
      <h3 class="h6 small fw-semibold mb-1">
        <i class="bi bi-check2-circle text-success me-1" aria-hidden="true"></i>{{ t('whoHasIt.have', { count: formatNumber(have.length) }) }}
      </h3>
      <ul v-if="have.length" class="list-unstyled mb-0 who-list">
        <li v-for="entry in sortedHave" :key="entry.owner.account_id" class="d-flex align-items-center gap-2 py-1">
          <PlayerAvatar :name="entry.owner.name" :url="entry.owner.avatar_url" :size="22" />
          <RouterLink :to="accountLink(entry.owner.account_id)" class="text-decoration-none">{{ entry.owner.name }}</RouterLink>
          <span class="ms-auto small text-body-secondary num">
            <span v-if="entry.at" :title="formatDateTime(entry.at)">{{ formatDate(entry.at) }}</span>
            <span v-else>{{ t('whoHasIt.unknownDate') }}</span>
            <template v-if="entry === first"> · {{ t('whoHasIt.first') }}</template>
          </span>
        </li>
      </ul>
      <p v-else class="small text-body-secondary mb-0">{{ t(choice ? 'whoHasIt.nobodyOfGroup' : 'whoHasIt.nobody') }}</p>
    </section>
    <section class="col-md-6">
      <h3 class="h6 small fw-semibold mb-1">
        <i class="bi bi-circle me-1" aria-hidden="true"></i>{{ t('whoHasIt.missing', { count: formatNumber(missing.length) }) }}
      </h3>
      <ul v-if="missing.length" class="list-unstyled mb-0 who-list">
        <li v-for="owner in sortedMissing" :key="owner.account_id" class="d-flex align-items-center gap-2 py-1">
          <PlayerAvatar :name="owner.name" :url="owner.avatar_url" :size="22" missing />
          <RouterLink :to="accountLink(owner.account_id)" class="text-decoration-none">{{ owner.name }}</RouterLink>
          <span class="ms-auto small text-body-secondary num">{{ t('playerGames.played', { time: formatPlaytime(owner.playtime_minutes) }) }}</span>
        </li>
      </ul>
      <p v-else class="small text-body-secondary mb-0">{{ t(choice ? 'whoHasIt.everyoneOfGroup' : 'whoHasIt.everyone') }}</p>
    </section>
  </div>
</template>

<style scoped>
.who-list {
  max-height: 16rem;
  overflow-y: auto;
}

.num {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
</style>
