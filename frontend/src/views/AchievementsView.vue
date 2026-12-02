<script setup lang="ts">
/**
 * The achievements page over all players (navbar "Achievements", T6): a sidebar of analyses, the first one
 * "Easily missed". The head shows the current sub-page's title (route meta title, subtitle) and, on pages with a
 * "me" part, the AccountPicker.
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import AccountPicker from '@/components/AccountPicker.vue'
import PageHeader from '@/components/PageHeader.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'

const { t } = useI18n()
const route = useRoute()

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'missed', label: t('achievements.nav.missed'), icon: 'bi-emoji-laughing', to: { name: 'achievements-missed' } },
  { key: 'mine', label: t('achievements.nav.mine'), icon: 'bi-person-check', to: { name: 'achievements-mine' } },
  { key: 'rarest', label: t('achievements.nav.rarest'), icon: 'bi-gem', to: { name: 'achievements-rarest' } },
  { key: 'recent', label: t('achievements.nav.recent'), icon: 'bi-stars', to: { name: 'achievements-recent' } },
])

const title = computed(() => (route.meta.title ? t(route.meta.title) : t('nav.achievements')))
const subtitle = computed(() => (route.meta.subtitle ? t(route.meta.subtitle) : null))
</script>

<template>
  <PageHeader :title="title" :subtitle="subtitle">
    <template v-if="route.name === 'achievements-mine'" #actions>
      <AccountPicker />
    </template>
  </PageHeader>
  <SidebarLayout :items="sidebarItems" :label="t('achievements.nav.label')">
    <RouterView />
  </SidebarLayout>
</template>
