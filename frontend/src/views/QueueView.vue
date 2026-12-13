<script setup lang="ts">
/** The task queue (T15, PLAN_frontend/prototyp_T15.html): a sidebar of pages for queue managers and admins. */
import { computed } from 'vue'

import PageHeader from '@/components/PageHeader.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'
import { useI18n } from '@/i18n'

const { t } = useI18n()

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'overview', label: t('queue.nav.overview'), icon: 'bi-speedometer2', to: { name: 'queue-overview' } },
  { key: 'syncs', label: t('queue.nav.syncs'), icon: 'bi-arrow-repeat', to: { name: 'queue-syncs' } },
  { key: 'players', label: t('queue.nav.players'), icon: 'bi-people', to: { name: 'queue-players' } },
  { key: 'games', label: t('queue.nav.games'), icon: 'bi-controller', to: { name: 'queue-games' } },
  { key: 'hidden', label: t('queue.nav.hidden'), icon: 'bi-eye-slash', to: { name: 'queue-hidden-data' } },
])
</script>

<template>
  <PageHeader :title="t('queue.title')" :subtitle="t('queue.subtitle')" />
  <SidebarLayout :items="sidebarItems" :label="t('queue.nav.label')">
    <RouterView />
  </SidebarLayout>
</template>
