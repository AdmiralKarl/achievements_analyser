<script setup lang="ts">
/**
 * The achievements page over all players (navbar "Achievements", T6): a sidebar of analyses, the first one
 * "Easily missed". The head shows the current sub-page's title (route meta title, subtitle) and, on pages with a
 * "me" part, the AccountPicker.
 * The lists over all players can be limited to a group or comparison (T12, useChosenGroup), which stays when going from
 * one list to another. "What am I missing?" is about one player alone and has no group.
 */
import { BAlert } from 'bootstrap-vue-next'
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import AccountPicker from '@/components/AccountPicker.vue'
import GroupBar from '@/components/GroupBar.vue'
import GroupPicker from '@/components/GroupPicker.vue'
import PageHeader from '@/components/PageHeader.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'
import { provideChosenGroup } from '@/composables/useChosenGroup'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const route = useRoute()
const { choice, error: groupError, choose } = provideChosenGroup()

/** The list, with the same group */
const listRoute = (name: string) => ({ name, query: { ...choice.value } })
const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'missed', label: t('achievements.nav.missed'), icon: 'bi-emoji-laughing', to: listRoute('achievements-missed') },
  { key: 'mine', label: t('achievements.nav.mine'), icon: 'bi-person-check', to: { name: 'achievements-mine' } },
  { key: 'rarest', label: t('achievements.nav.rarest'), icon: 'bi-gem', to: listRoute('achievements-rarest') },
  { key: 'recent', label: t('achievements.nav.recent'), icon: 'bi-stars', to: listRoute('achievements-recent') },
])

const title = computed(() => (route.meta.title ? t(route.meta.title) : t('nav.achievements')))
const subtitle = computed(() => {
  const key = (choice.value && route.meta.groupSubtitle) ?? route.meta.subtitle
  return key ? t(key) : null
})
/** Without its members nothing on the page would be right */
const unknownGroup = computed(() => (route.meta.groupSubtitle ? groupError.value : null))
</script>

<template>
  <PageHeader :title="title" :subtitle="subtitle">
    <template #actions>
      <AccountPicker v-if="route.name === 'achievements-mine'" />
      <GroupPicker v-else-if="route.meta.groupSubtitle" />
    </template>
  </PageHeader>
  <GroupBar v-if="route.meta.groupSubtitle" />
  <SidebarLayout :items="sidebarItems" :label="t('achievements.nav.label')">
    <BAlert v-if="unknownGroup !== null" :model-value="true" variant="danger">
      {{ unknownGroup }}
      <button type="button" class="btn btn-sm btn-outline-danger ms-2" @click="choose(null)">{{ t('groupBar.allPlayers') }}</button>
    </BAlert>
    <RouterView v-else />
  </SidebarLayout>
</template>
