<script setup lang="ts">
/**
 * Frame of every page after the login: navbar at the top, footer at the bottom.
 * Pages with many analyses get their own sidebar inside the content; the navbar itself has no nested menus.
 * Below the lg breakpoint the navbar collapses behind a toggle button.
 */
import { BCollapse, BContainer, BNavbar, BNavbarBrand, BNavbarNav, BNavbarToggle, BNavItem } from 'bootstrap-vue-next'
import { useRoute } from 'vue-router'

import ReauthDialog from '@/components/ReauthDialog.vue'
import SourceCodeLink from '@/components/SourceCodeLink.vue'
import UserMenu from '@/components/UserMenu.vue'
import { useI18n } from '@/i18n'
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
        <BNavbarNav class="ms-lg-auto">
          <BNavItem v-if="auth.managesQueue" to="/queue" :active="isActive('/queue')">
            <i class="bi bi-arrow-repeat me-1" aria-hidden="true"></i>{{ t('nav.queue') }}
          </BNavItem>
          <BNavItem v-if="auth.managesUsers" to="/admin" :active="isActive('/admin')">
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
      <BContainer>
        <p class="mb-1">{{ t('footer.source') }}</p>
        <SourceCodeLink />
      </BContainer>
    </footer>

    <!-- Asked for by sensitive changes on any page (stores/reauth.ts) -->
    <ReauthDialog />
  </div>
</template>
