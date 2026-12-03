<script setup lang="ts">
/**
 * Page of a group (/groups/3) or of a comparison (/groups/compare?members=7,8): a comparison is a group that is not
 * stored (T12, PLAN_frontend/prototyp_T12.html). The head names the members and what they reached together.
 * Members whose achievements are not visible count nowhere; a hint names them. If fewer than two are left, there is
 * nothing to show together, and no sub-pages (useGroupPage).
 */
import { BAlert, BButton, BModal, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { deleteJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { Group, GroupFigures, LeftOut } from '@/api/types'
import GroupAvatars from '@/components/GroupAvatars.vue'
import GroupDialog, { type GroupDialogMode } from '@/components/GroupDialog.vue'
import PageHeader from '@/components/PageHeader.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'
import StatCard from '@/components/StatCard.vue'
import { useAnswer } from '@/composables/useAnswer'
import { provideGroupPage } from '@/composables/useGroupPage'
import { useGroupTitle } from '@/composables/useGroupTitle'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { choiceOfGroup, choiceOfMembers, GROUP_PAGES, groupApiPath, groupRoute, type GroupChoice, type GroupPage } from '@/groupChoice'
import { useI18n } from '@/i18n'

const { groupId = null, members = '' } = defineProps<{
  /** null for a comparison */
  groupId?: string | null
  /** The account ids of a comparison, as in the address: "7,8" */
  members?: string
}>()

const { t, locale } = useI18n()
const { formatNumber, formatShare } = useNumberFormat()
const { groupTitle } = useGroupTitle()
const route = useRoute()
const router = useRouter()

const choice = computed<GroupChoice>(() => (groupId === null ? { members } : { group: groupId }))
const isStored = computed(() => groupId !== null)
const { data: group, error: groupError } = useAnswer<Group>(() => groupApiPath(choice.value))
const { data: figures, error: figuresError, reload: reloadFigures } = useAnswer<GroupFigures>(() => groupApiPath(choice.value, 'stats/overview'))
// An unknown group makes both fail, but one message is enough
const error = computed(() => groupError.value ?? figuresError.value)

// The same view is reused when going from one group to another
watch(
  () => groupApiPath(choice.value),
  () => {
    group.value = null
    figures.value = null
  },
)

const playersText = computed(() => {
  const count = group.value?.members.length ?? 0
  const players = t('group.players', { count: formatNumber(count) }, count)
  return isStored.value ? players : `${players} · ${t('group.notStored')}`
})

const leftOutHints = computed(() => {
  const list = new Intl.ListFormat(locale.value, { type: 'conjunction' })
  return (['private', 'hidden'] satisfies LeftOut[]).flatMap((reason) => {
    const names = (group.value?.members ?? []).filter((member) => member.left_out === reason).map((member) => member.name)
    return names.length ? [t(`group.leftOut.${reason}`, { names: list.format(names) }, names.length)] : []
  })
})
const { isPair } = provideGroupPage({ choice, group, figures })

const PAGE_ICONS: Record<GroupPage, string> = { overview: 'bi-grid', players: 'bi-person-badge', games: 'bi-controller' }
const sidebarItems = computed<SidebarItem[]>(() =>
  GROUP_PAGES.map((page) => ({ key: page, label: t(`group.nav.${page}`), icon: PAGE_ICONS[page], to: groupRoute(choice.value, page) })),
)
/** A comparison with other players, or stored as a group, opens on the same sub-page */
const comparisonPage = computed(() => GROUP_PAGES.find((page) => route.name === `comparison-${page}`))
/** Counts the changes of the group: its sub-pages then start anew, as they do for another group */
const revision = ref(0)

interface Tile {
  key: 'games' | 'sharedGames' | 'unlocked' | 'share' | 'perfect'
  value: string
  sub: string
}

/** null while loading, or if fewer than two members count */
const tiles = computed<Tile[] | null>(() => {
  const data = figures.value
  if (!data?.games) return null
  const { games, achievements, perfect_games: perfect } = data
  const gamesKey = isPair.value ? 'sharedGames' : 'games'
  return [
    { key: gamesKey, value: formatNumber(games.total), sub: t(`group.tiles.${gamesKey}.sub`) },
    {
      key: 'unlocked',
      value: formatNumber(achievements.unlocked),
      sub: t('group.tiles.unlocked.sub', { count: formatNumber(achievements.total) }, achievements.total),
    },
    {
      key: 'share',
      value: achievements.total ? formatShare(achievements.unlocked / achievements.total) : '–',
      sub: t('group.tiles.share.sub'),
    },
    {
      key: 'perfect',
      value: formatNumber(perfect.total),
      sub: perfect.only_together
        ? t('group.tiles.perfect.onlyTogether', { count: formatNumber(perfect.only_together) }, perfect.only_together)
        : t('group.tiles.perfect.sub'),
    },
  ]
})

// ---------- Changing it ----------
const dialogOpen = ref(false)
const dialogMode = ref<GroupDialogMode>('edit')
const memberIds = computed(() => group.value?.members.map((member) => member.account_id) ?? [])

function openDialog(mode: GroupDialogMode): void {
  dialogMode.value = mode
  dialogOpen.value = true
}

function onSaved(saved: Group): void {
  if (saved.group_id === null) return
  if (dialogMode.value === 'edit') {
    group.value = saved
    revision.value += 1
    reloadFigures()
  } else {
    void router.push(groupRoute(choiceOfGroup(saved.group_id), comparisonPage.value))
  }
}
function showComparison(accountIds: number[]): void {
  void router.push(groupRoute(choiceOfMembers(accountIds), comparisonPage.value))
}

const deleteOpen = ref(false)
const deleting = ref(false)
const deleteError = ref<string | null>(null)

function askToDelete(): void {
  deleteError.value = null
  deleteOpen.value = true
}

async function remove(): Promise<void> {
  deleting.value = true
  deleteError.value = null
  try {
    await deleteJson(groupApiPath(choice.value))
    deleteOpen.value = false
    // "Back" must not lead to a page that is gone
    await router.replace({ name: 'groups' })
  } catch (caught) {
    deleteError.value = errorMessage(caught)
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <nav :aria-label="t('group.breadcrumb')" class="small mb-2">
    <ol class="breadcrumb mb-0">
      <li class="breadcrumb-item"><RouterLink :to="{ name: 'groups' }">{{ t('groups.title') }}</RouterLink></li>
      <li v-if="group" class="breadcrumb-item active text-break" aria-current="page">{{ group.name ?? t('group.comparison') }}</li>
    </ol>
  </nav>

  <BAlert :model-value="error !== null" variant="danger">
    {{ error }}
    <RouterLink v-if="group === null" :to="{ name: 'groups' }" class="alert-link ms-1">{{ t('group.backToList') }}</RouterLink>
  </BAlert>
  <div v-if="group === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="group">
    <PageHeader :title="groupTitle(group)">
      <template #subtitle>
        <span class="d-flex flex-wrap align-items-center gap-2 mt-1">
          <GroupAvatars :members="group.members" />
          <span><i v-if="!isStored" class="bi bi-arrow-left-right me-1" aria-hidden="true"></i>{{ playersText }}</span>
        </span>
      </template>
      <template #actions>
        <template v-if="isStored">
          <BButton size="sm" variant="outline-info" @click="openDialog('edit')">
            <i class="bi bi-pencil me-1" aria-hidden="true"></i>{{ t('group.edit') }}
          </BButton>
          <BButton size="sm" variant="outline-danger" @click="askToDelete">
            <i class="bi bi-trash me-1" aria-hidden="true"></i>{{ t('group.delete.button') }}
          </BButton>
        </template>
        <template v-else>
          <BButton size="sm" variant="outline-info" @click="openDialog('compare')">
            <i class="bi bi-person-plus me-1" aria-hidden="true"></i>{{ t('group.changePlayers') }}
          </BButton>
          <BButton size="sm" variant="primary" @click="openDialog('new')">
            <i class="bi bi-bookmark-plus me-1" aria-hidden="true"></i>{{ t('group.store') }}
          </BButton>
        </template>
      </template>
    </PageHeader>

    <BAlert v-if="leftOutHints.length" :model-value="true" variant="warning" class="py-2 small">
      <i class="bi bi-exclamation-triangle me-1" aria-hidden="true"></i>{{ leftOutHints.join(' ') }}
    </BAlert>

    <div v-if="tiles" class="row g-2 mb-4">
      <div v-for="tile in tiles" :key="tile.key" class="col-6 col-lg-3">
        <StatCard :label="t(`group.tiles.${tile.key}.label`)" :value="tile.value" :info="t(`group.tiles.${tile.key}.info`)" :sub="tile.sub" />
      </div>
    </div>
    <div v-else-if="figures" class="card">
      <div class="card-body text-center text-body-secondary py-5">{{ t('group.tooFew') }}</div>
    </div>
    <p v-if="figures?.not_counted_games" class="small text-body-secondary">
      <i class="bi bi-info-circle me-1" aria-hidden="true"></i>
      {{ t('group.notCounted', { count: formatNumber(figures.not_counted_games) }, figures.not_counted_games) }}
    </p>

    <SidebarLayout v-if="tiles" :items="sidebarItems" :label="t('group.nav.label')">
      <RouterView :key="`${groupApiPath(choice)} ${revision}`" />
    </SidebarLayout>

    <GroupDialog v-model="dialogOpen" :mode="dialogMode" :group="group" :members="memberIds" @saved="onSaved" @compared="showComparison" />
    <BModal
      v-model="deleteOpen"
      :title="t('group.delete.title')"
      title-tag="h2"
      title-class="h5"
      :ok-title="t('group.delete.button')"
      ok-variant="danger"
      :cancel-title="t('common.cancel')"
      cancel-variant="outline-secondary"
      :header-close-label="t('common.close')"
      button-size="sm"
      :busy="deleting"
      focus="cancel"
      lazy
      @ok.prevent="remove"
    >
      {{ t('group.delete.text', { name: group.name }) }}
      <BAlert :model-value="deleteError !== null" variant="danger" class="py-2 small mt-3 mb-0">{{ deleteError }}</BAlert>
    </BModal>
  </template>
</template>
