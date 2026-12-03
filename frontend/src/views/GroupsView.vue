<script setup lang="ts">
/**
 * Every group of players as a card (T12, PLAN_frontend/prototyp_T12.html). Everybody sees, changes and deletes all of them.
 * "Compare players" opens the same page as a group, only without a name and without storing anything.
 */
import { BAlert, BButton, BSpinner } from 'bootstrap-vue-next'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import type { Group, GroupListEntry } from '@/api/types'
import GroupCard from '@/components/GroupCard.vue'
import GroupDialog, { type GroupDialogMode } from '@/components/GroupDialog.vue'
import PageHeader from '@/components/PageHeader.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { choiceOfGroup, choiceOfMembers, groupRoute } from '@/groupChoice'
import { useI18n } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const router = useRouter()

const { data, error } = useAnswer<GroupListEntry[]>('/api/groups')
// By name in the chosen language; the API sorts without one
const groups = computed(() => data.value && [...data.value].sort((a, b) => a.name.localeCompare(b.name, locale.value)))
const subtitle = computed(() => groups.value && t('groups.subtitle', { count: formatNumber(groups.value.length) }, groups.value.length))

const dialogOpen = ref(false)
const dialogMode = ref<GroupDialogMode>('new')

function openDialog(mode: GroupDialogMode): void {
  dialogMode.value = mode
  dialogOpen.value = true
}

function showGroup(group: Group): void {
  if (group.group_id !== null) void router.push(groupRoute(choiceOfGroup(group.group_id)))
}
function showComparison(accountIds: number[]): void {
  void router.push(groupRoute(choiceOfMembers(accountIds)))
}
</script>

<template>
  <PageHeader :title="t('groups.title')" :subtitle="subtitle">
    <template #actions>
      <BButton size="sm" variant="outline-info" @click="openDialog('compare')">
        <i class="bi bi-arrow-left-right me-1" aria-hidden="true"></i>{{ t('groups.compare') }}
      </BButton>
      <BButton size="sm" variant="primary" @click="openDialog('new')">
        <i class="bi bi-plus-lg me-1" aria-hidden="true"></i>{{ t('groups.new') }}
      </BButton>
    </template>
  </PageHeader>

  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="groups === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>
  <div v-if="groups?.length === 0" class="card">
    <div class="card-body text-center text-body-secondary py-5">{{ t('groups.empty') }}</div>
  </div>
  <div v-else-if="groups" class="row g-3">
    <div v-for="group in groups" :key="group.group_id" class="col-md-6 col-xl-4">
      <GroupCard :group="group" />
    </div>
  </div>

  <GroupDialog v-model="dialogOpen" :mode="dialogMode" @saved="showGroup" @compared="showComparison" />
</template>
