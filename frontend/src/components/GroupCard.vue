<script setup lang="ts">
/** A group in a list of groups: its members and what they reached together. The whole card leads to its page. */
import { computed } from 'vue'

import type { GroupListEntry } from '@/api/types'
import GroupAvatars from '@/components/GroupAvatars.vue'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { choiceOfGroup, groupRoute } from '@/groupChoice'
import { useI18n } from '@/i18n'

const { group } = defineProps<{ group: GroupListEntry }>()

const { t } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()

/** null without a game whose achievements are known */
const share = computed(() => (group.achievements?.total ? group.achievements.unlocked / group.achievements.total : null))
</script>

<template>
  <section class="group-card position-relative h-100 p-3 rounded border bg-body-secondary">
    <div class="d-flex align-items-baseline gap-2 mb-2">
      <h2 class="h5 mb-0 me-auto text-break">
        <RouterLink :to="groupRoute(choiceOfGroup(group.group_id))" class="stretched-link text-reset text-decoration-none">{{ group.name }}</RouterLink>
      </h2>
      <span class="small text-body-secondary text-nowrap">{{ t('group.players', { count: formatNumber(group.members.length) }, group.members.length) }}</span>
    </div>
    <GroupAvatars :members="group.members" class="mb-3" />
    <p v-if="group.games === null" class="small text-body-secondary mb-0">{{ t('groups.card.tooFew') }}</p>
    <template v-else>
      <div class="d-flex small text-body-secondary mb-1">
        <span class="me-auto">{{ t('groups.card.games', { count: formatNumber(group.games.total) }, group.games.total) }}</span>
        <span>
          {{ t('player.tiles.share.label') }} <span class="num fw-semibold">{{ share === null ? '–' : formatShare(share) }}</span>
        </span>
      </div>
      <div class="progress" role="presentation">
        <div class="progress-bar" :style="{ width: `${(share ?? 0) * 100}%` }"></div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.group-card {
  transition: border-color 0.15s ease-in-out;
}

.group-card:hover,
.group-card:focus-within {
  border-color: var(--bs-link-color) !important;
}

.num {
  font-variant-numeric: tabular-nums;
}

/* Bootstrap's track has the color of the card */
.progress {
  height: 8px;
  background-color: var(--bs-tertiary-bg);
  border: 1px solid var(--bs-border-color);
}

.progress-bar {
  background-color: var(--app-progress-color);
}
</style>
