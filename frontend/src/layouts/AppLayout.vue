<script setup lang="ts">
/**
 * Frame of every page after the login: navbar at the top, footer at the bottom (PLAN_frontend/PLAN.md).
 * Pages with many analyses get their own sidebar inside the content; the navbar itself has no nested menus.
 * Below the lg breakpoint the navbar collapses behind a toggle button.
 */
import {
  BCollapse,
  BContainer,
  BFormInput,
  BNavbar,
  BNavbarBrand,
  BNavbarNav,
  BNavbarToggle,
  BNavForm,
  BNavItem,
} from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import UserMenu from '@/components/UserMenu.vue'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const route = useRoute()

const NAV_ID = 'main-nav'

/** Main areas; each one stays highlighted on its sub-pages too (e.g. a game below /games) */
const MAIN_ITEMS = [
  { path: '/games', label: 'nav.games' },
  { path: '/players', label: 'nav.players' },
  { path: '/groups', label: 'nav.groups' },
  { path: '/achievements', label: 'nav.achievements' },
] as const

function isActive(path: string): boolean {
  return route.path === path || route.path.startsWith(`${path}/`)
}
</script>

<template>
  <div class="d-flex flex-column min-vh-100">
    <!-- BNavbar wraps its content in a container itself (same width as the page); a BContainer inside would break the flex layout -->
    <BNavbar toggleable="lg" sticky="top" container class="bg-body-tertiary border-bottom">
      <BNavbarBrand :to="{ name: 'home' }" class="fw-semibold">
        <i class="bi bi-trophy-fill text-warning me-2" aria-hidden="true"></i>{{ t('app.title') }}
      </BNavbarBrand>
      <BNavbarToggle :target="NAV_ID" :label="t('nav.toggle')" />
      <BCollapse :id="NAV_ID" is-nav>
        <BNavbarNav>
          <BNavItem v-for="item in MAIN_ITEMS" :key="item.path" :to="item.path" :active="isActive(item.path)">
            {{ t(item.label) }}
          </BNavItem>
        </BNavbarNav>
        <!-- The search comes with T13; the field shows its place already -->
        <BNavForm class="ms-lg-auto me-lg-2 my-2 my-lg-0" @submit.prevent>
          <BFormInput type="search" size="sm" disabled :placeholder="t('nav.searchSoon')" :aria-label="t('nav.search')" />
        </BNavForm>
        <BNavbarNav>
          <BNavItem v-if="auth.isAdmin" to="/admin" :active="isActive('/admin')">
            <i class="bi bi-gear me-1" aria-hidden="true"></i>{{ t('nav.admin') }}
          </BNavItem>
          <UserMenu />
        </BNavbarNav>
      </BCollapse>
    </BNavbar>

    <main class="flex-grow-1 py-4">
      <BContainer>
        <slot />
      </BContainer>
    </main>

    <footer class="border-top py-4 mt-4 small text-body-secondary">
      <BContainer>{{ t('footer.source') }}</BContainer>
    </footer>
  </div>
</template>
