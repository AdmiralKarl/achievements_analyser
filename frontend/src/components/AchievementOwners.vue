<script setup lang="ts">
/**
 * Who of us has an achievement (T7, PLAN_frontend/prototyp_T7_V2.html, variant A), shown in the panel below its row:
 * on the left those who have it with the date, earliest first and the first one marked; on the right those who lack
 * it with their playtime. Only owners who started the game count, as in the counter "k of n".
 * A name opens the game page in that player's view (?account=).
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { RouteLocationRaw } from 'vue-router'

import type { GameOwner } from '@/api/types'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'

export interface Unlocker {
  owner: GameOwner
  /** ISO 8601; null if Steam gave no time */
  at: string | null
}

const { have, missing, accountLink } = defineProps<{
  /** Earliest first, unknown times last */
  have: Unlocker[]
  /** Most playtime first */
  missing: GameOwner[]
  accountLink: (accountId: number) => RouteLocationRaw
}>()

const { t } = useI18n()
const { formatDate, formatDateTime } = useDateFormat()
const { formatNumber, formatPlaytime } = useNumberFormat()

// Only a known time can be the first
const first = computed(() => (have[0]?.at ? have[0] : null))
</script>

<template>
  <div class="row g-3">
    <section class="col-md-6">
      <h3 class="h6 small fw-semibold mb-1">
        <i class="bi bi-check2-circle text-success me-1" aria-hidden="true"></i>{{ t('gamePage.owners.have', { count: formatNumber(have.length) }) }}
      </h3>
      <ul v-if="have.length" class="list-unstyled mb-0 who-list">
        <li v-for="entry in have" :key="entry.owner.account_id" class="d-flex align-items-center gap-2 py-1">
          <PlayerAvatar :name="entry.owner.name" :url="entry.owner.avatar_url" :size="22" />
          <RouterLink :to="accountLink(entry.owner.account_id)" class="text-decoration-none">{{ entry.owner.name }}</RouterLink>
          <span class="ms-auto small text-body-secondary num">
            <span v-if="entry.at" :title="formatDateTime(entry.at)">{{ formatDate(entry.at) }}</span>
            <span v-else>{{ t('gamePage.owners.unknownDate') }}</span>
            <template v-if="entry === first"> · {{ t('gamePage.owners.first') }}</template>
          </span>
        </li>
      </ul>
      <p v-else class="small text-body-secondary mb-0">{{ t('gamePage.owners.nobody') }}</p>
    </section>
    <section class="col-md-6">
      <h3 class="h6 small fw-semibold mb-1">
        <i class="bi bi-circle me-1" aria-hidden="true"></i>{{ t('gamePage.owners.missing', { count: formatNumber(missing.length) }) }}
      </h3>
      <ul v-if="missing.length" class="list-unstyled mb-0 who-list">
        <li v-for="owner in missing" :key="owner.account_id" class="d-flex align-items-center gap-2 py-1">
          <PlayerAvatar :name="owner.name" :url="owner.avatar_url" :size="22" missing />
          <RouterLink :to="accountLink(owner.account_id)" class="text-decoration-none">{{ owner.name }}</RouterLink>
          <span class="ms-auto small text-body-secondary num">{{ t('playerGames.played', { time: formatPlaytime(owner.playtime_minutes) }) }}</span>
        </li>
      </ul>
      <p v-else class="small text-body-secondary mb-0">{{ t('gamePage.owners.everyone') }}</p>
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
