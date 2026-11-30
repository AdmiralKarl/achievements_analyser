<script setup lang="ts">
/**
 * Dashboard layout of a page with many analyses (PLAN_frontend/PLAN.md): a sidebar of sub-pages, the content next
 * to it (default slot, usually a RouterView). Below the lg breakpoint the sidebar becomes a horizontal bar above the
 * content that scrolls sideways.
 * An item without `to` is not built yet: shown disabled, with its sub-plan as badge (e.g. "T5").
 * `count` adds a small number behind the label, e.g. how many accounts are linked.
 * Only the exact route counts as current: the overview of a profile (/players/1) is a prefix of its other sub-pages.
 */
import { BBadge } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'
import type { RouteLocationRaw } from 'vue-router'

export interface SidebarItem {
  key: string
  label: string
  /** Bootstrap Icons class, e.g. 'bi-grid' */
  icon: string
  to?: RouteLocationRaw | null
  /** Sub-plan that builds a disabled item */
  plan?: string | null
  /** Shown as a badge behind the label; null or 0 shows none */
  count?: number | null
}

const { items, label } = defineProps<{
  items: SidebarItem[]
  /** Accessible name of the navigation */
  label: string
}>()

const { t } = useI18n()
</script>

<template>
  <div class="row g-4">
    <div class="col-lg-3 col-xl-2">
      <nav class="side-nav nav flex-lg-column flex-row flex-nowrap overflow-auto gap-1 pb-2" :aria-label="label">
        <template v-for="item in items" :key="item.key">
          <RouterLink v-if="item.to" :to="item.to" class="nav-link" active-class="" exact-active-class="active">
            <i :class="['bi', item.icon, 'me-1']" aria-hidden="true"></i>{{ item.label }}
            <BBadge v-if="item.count" variant="secondary" class="ms-1">{{ item.count }}</BBadge>
          </RouterLink>
          <span
            v-else
            class="nav-link disabled"
            aria-disabled="true"
            :title="item.plan ? t('sidebar.comingWith', { plan: item.plan }) : t('comingSoon.text')"
          >
            <i :class="['bi', item.icon, 'me-1']" aria-hidden="true"></i>{{ item.label }}
            <BBadge v-if="item.plan" variant="secondary" class="plan ms-1">{{ item.plan }}</BBadge>
          </span>
        </template>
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

.side-nav .nav-link:not(.disabled):hover {
  background-color: var(--bs-tertiary-bg);
}

.side-nav .nav-link.active {
  background-color: var(--app-sidebar-active-bg);
  color: var(--app-sidebar-active-color);
}

.side-nav .nav-link.disabled {
  color: var(--bs-secondary-color);
  opacity: 0.65;
}

.plan {
  font-size: 0.65rem;
}

/* As a column the sidebar is narrow (col-xl-2): long items wrap instead of scrolling sideways */
@media (min-width: 992px) {
  .side-nav .nav-link {
    white-space: normal;
  }
}
</style>
