<script setup lang="ts">
/** Administration (T14, PLAN_frontend/prototyp_T14.html): a sidebar of areas, for now only the users. */
import { computed } from 'vue'

import PageHeader from '@/components/PageHeader.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'
import { useI18n } from '@/i18n'

const { t } = useI18n()

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'users', label: t('admin.nav.users'), icon: 'bi-people', to: { name: 'admin-users' } },
])
</script>

<template>
  <PageHeader :title="t('admin.title')" :subtitle="t('admin.subtitle')" />
  <SidebarLayout :items="sidebarItems" :label="t('admin.nav.label')">
    <RouterView />
  </SidebarLayout>
</template>
