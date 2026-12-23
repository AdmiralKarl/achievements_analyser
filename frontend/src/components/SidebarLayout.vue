<script setup lang="ts">
/**
 * Dashboard layout of a page with many analyses: a sidebar of sub-pages, the content next
 * to it (default slot, usually a RouterView). Below the lg breakpoint the sidebar becomes a horizontal bar above the
 * content that scrolls sideways.
 * `count` adds a small number behind the label, e.g. how many accounts are linked.
 * Only the exact route counts as current: the overview of a profile (/players/1) is a prefix of its other sub-pages.
 * A page below a sub-page sets `active`.
 */
import { BBadge } from 'bootstrap-vue-next'
import type { RouteLocationRaw } from 'vue-router'

export interface SidebarItem {
  key: string
  label: string
  /** Bootstrap Icons class, e.g. 'bi-grid' */
  icon: string
  to: RouteLocationRaw
  /** Shown as a badge behind the label; null or 0 shows none */
  count?: number | null
  /** Current although its own route is not */
  active?: boolean
}

const { items, label } = defineProps<{
  items: SidebarItem[]
  /** Accessible name of the navigation */
  label: string
}>()
</script>

<template>
  <div class="row g-4">
    <div class="col-lg-3 col-xl-2">
      <nav class="side-nav nav flex-lg-column flex-row flex-nowrap overflow-auto gap-1 pb-2" :aria-label="label">
        <RouterLink v-for="item in items" :key="item.key" :to="item.to" class="nav-link" :class="{ active: item.active }" active-class="" exact-active-class="active">
          <i :class="['bi', item.icon, 'me-1']" aria-hidden="true"></i>{{ item.label }}
          <BBadge v-if="item.count" variant="secondary" class="ms-1">{{ item.count }}</BBadge>
        </RouterLink>
      </nav>
    </div>
    <div class="col-lg-9 col-xl-10">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.side-nav .nav-link {
  color: var(--bs-body-color);
  padding: 0.4rem 0.75rem;
  border-radius: var(--bs-border-radius);
  white-space: nowrap;
}

.side-nav .nav-link:hover {
  background-color: var(--bs-tertiary-bg);
}

.side-nav .nav-link.active {
  background-color: var(--app-sidebar-active-bg);
  color: var(--app-sidebar-active-color);
}

/* As a column the sidebar is narrow (col-xl-2): long items wrap instead of scrolling sideways */
@media (min-width: 992px) {
  .side-nav .nav-link {
    white-space: normal;
  }
}
</style>
