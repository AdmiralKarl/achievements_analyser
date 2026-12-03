<script setup lang="ts">
/**
 * The games page over all players (navbar "Games", T13): a sidebar of analyses, the first one the list of all games.
 * The head shows the current sub-page's title (route meta title, subtitle).
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import PageHeader from '@/components/PageHeader.vue'
import SidebarLayout, { type SidebarItem } from '@/components/SidebarLayout.vue'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const route = useRoute()

const sidebarItems = computed<SidebarItem[]>(() => [
  { key: 'all', label: t('games.nav.all'), icon: 'bi-controller', to: { name: 'games' } },
  { key: 'rates', label: t('games.nav.rates'), icon: 'bi-record-circle', to: { name: 'games-rates' } },
  { key: 'distribution', label: t('games.nav.distribution'), icon: 'bi-bar-chart', to: { name: 'games-distribution' } },
])

const title = computed(() => t(route.meta.title ?? 'nav.games'))
const subtitle = computed(() => (route.meta.subtitle ? t(route.meta.subtitle) : null))
</script>

<template>
  <PageHeader :title="title" :subtitle="subtitle" />
  <SidebarLayout :items="sidebarItems" :label="t('games.nav.label')">
    <RouterView />
  </SidebarLayout>
</template>
