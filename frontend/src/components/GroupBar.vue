<script setup lang="ts">
/**
 * Below the head of a page that is limited to a group or comparison (useChosenGroup, T12): whom it is about, the way to
 * the page of the group, and back to all players. Members that count nowhere are named below it. If there is no such
 * group, it says so.
 */
import { BAlert } from 'bootstrap-vue-next'
import { computed } from 'vue'

import GroupAvatars from '@/components/GroupAvatars.vue'
import LeftOutHint from '@/components/LeftOutHint.vue'
import { useChosenGroup } from '@/composables/useChosenGroup'
import { useGroupTitle } from '@/composables/useGroupTitle'
import { groupRoute } from '@/groupChoice'
import { useI18n, type MessageKey } from '@/i18n'

const { t } = useI18n()
const { choice, group, error, choose } = useChosenGroup()
const { groupTitle } = useGroupTitle()

const isStored = computed(() => group.value?.group_id !== null)
</script>

<template>
  <template v-if="choice && group">
    <div class="group-bar d-flex flex-wrap align-items-center column-gap-3 row-gap-2 px-3 py-2 mb-3">
      <span class="text-break">
        <i class="bi me-2" :class="isStored ? 'bi-people-fill' : 'bi-arrow-left-right'" aria-hidden="true"></i>
        <i18n-t :keypath="'groupBar.only' satisfies MessageKey" scope="global">
          <template #name><strong>{{ groupTitle(group) }}</strong></template>
        </i18n-t>
      </span>
      <GroupAvatars :members="group.members" :size="24" />
      <span class="d-flex flex-wrap gap-2 ms-sm-auto">
        <RouterLink :to="groupRoute(choice)" class="btn btn-sm bar-button">
          {{ t(isStored ? 'groupBar.toGroup' : 'groupBar.toComparison') }}
        </RouterLink>
        <button type="button" class="btn btn-sm bar-button" @click="choose(null)">
          <i class="bi bi-x-lg me-1" aria-hidden="true"></i>{{ t('groupBar.allPlayers') }}
        </button>
      </span>
    </div>
    <LeftOutHint :members="group.members" />
  </template>
  <BAlert v-else-if="choice && error !== null" :model-value="true" variant="danger">
    {{ t('groupBar.error', { error }) }}
    <button type="button" class="btn btn-sm btn-outline-danger ms-2" @click="choose(null)">{{ t('groupBar.allPlayers') }}</button>
  </BAlert>
</template>

<style scoped>
.group-bar {
  background-color: var(--app-sidebar-active-bg);
  border-radius: var(--bs-border-radius);
}

/* Bootstrap's outlined buttons are hard to read on this background */
.bar-button {
  --bs-btn-color: var(--app-sidebar-active-color);
  --bs-btn-border-color: currentcolor;
  --bs-btn-hover-color: var(--app-sidebar-active-bg);
  --bs-btn-hover-bg: var(--app-sidebar-active-color);
  --bs-btn-active-color: var(--app-sidebar-active-bg);
  --bs-btn-active-bg: var(--app-sidebar-active-color);
}
</style>
