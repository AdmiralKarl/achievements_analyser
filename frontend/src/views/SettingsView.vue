<script setup lang="ts">
/**
 * Settings of the logged-in user (PLAN_frontend/PLAN.md, T4), reached through "Settings" in the user menu.
 * Sub-pages in a sidebar: account (username, password), linked accounts, display (language, color mode).
 */
import { computed } from 'vue'

import PageHeader from '@/components/PageHeader.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'
import { useI18n, type MessageKey } from '@/i18n'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'account', label: t('settings.nav.account'), icon: 'bi-person', to: { name: 'settings-account' } },
  {
    key: 'linked-accounts',
    label: t('settings.nav.linkedAccounts'),
    icon: 'bi-link-45deg',
    to: { name: 'settings-linked-accounts' },
    count: auth.linkedAccounts.length,
  },
  { key: 'display', label: t('settings.nav.display'), icon: 'bi-palette', to: { name: 'settings-display' } },
])
</script>

<template>
  <PageHeader :title="t('settings.title')">
    <template #subtitle>
      <i18n-t :keypath="'settings.loggedInAs' satisfies MessageKey" scope="global">
        <template #name>
          <strong>{{ auth.user?.username }}</strong>
        </template>
      </i18n-t>
    </template>
  </PageHeader>
  <SidebarLayout :items="sidebarItems" :label="t('settings.nav.label')">
    <RouterView />
  </SidebarLayout>
</template>
