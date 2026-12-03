<script setup lang="ts">
/**
 * Sub-page "Groups" of a profile (T12): the groups the player is in, also with a private profile. A new group starts
 * with the player, unless they show no achievements: nobody can add them to a group then (useMemberChoice).
 */
import { BAlert, BButton, BSpinner } from 'bootstrap-vue-next'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { showsAchievements } from '@/accountVisibility'
import type { Group, GroupListEntry } from '@/api/types'
import GroupCard from '@/components/GroupCard.vue'
import GroupDialog from '@/components/GroupDialog.vue'
import { useAnswer } from '@/composables/useAnswer'
import { usePlayerProfile } from '@/composables/usePlayerProfile'
import { choiceOfGroup, groupRoute } from '@/groupChoice'
import { useI18n } from '@/i18n'

const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const { account } = usePlayerProfile()

const accountId = computed(() => Number(route.params.id))

const { data, error } = useAnswer<GroupListEntry[]>('/api/groups')
const groups = computed(
  () =>
    data.value
      ?.filter((group) => group.members.some((member) => member.account_id === accountId.value))
      // By name in the chosen language; the API sorts without one
      .sort((a, b) => a.name.localeCompare(b.name, locale.value)) ?? null,
)

const dialogOpen = ref(false)

function showGroup(group: Group): void {
  if (group.group_id !== null) void router.push(groupRoute(choiceOfGroup(group.group_id)))
}
</script>

<template>
  <template v-if="account">
    <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
      <h2 class="h5 mb-0 me-auto text-break">{{ t('player.groups.title', { name: account.name }) }}</h2>
      <!-- A disabled button gets no tooltip, so the wrapper carries the title -->
      <span :title="showsAchievements(account) ? undefined : t('player.groups.unavailable', { name: account.name })">
        <BButton size="sm" variant="primary" :disabled="!showsAchievements(account)" @click="dialogOpen = true">
          <i class="bi bi-plus-lg me-1" aria-hidden="true"></i>{{ t('groups.new') }}
        </BButton>
      </span>
    </div>

    <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
    <div v-if="groups === null && error === null" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>
    <p v-if="groups?.length === 0" class="text-body-secondary">{{ t('player.groups.none') }}</p>
    <div v-else-if="groups" class="row g-3">
      <div v-for="group in groups" :key="group.group_id" class="col-md-6 col-xxl-4">
        <GroupCard :group="group" />
      </div>
    </div>

    <GroupDialog v-model="dialogOpen" mode="new" :members="[accountId]" @saved="showGroup" />
  </template>
</template>
