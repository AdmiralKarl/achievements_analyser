<script setup lang="ts">
/**
 * One key figure in a tile, e.g. on /games or in the head of a profile.
 * `info` explains how the figure is computed (tooltip on an info icon); `sub` is a short line below, cut off with
 * an ellipsis if too long (the whole text is its tooltip). The `sub` slot replaces it, e.g. with an icon in front.
 * The value stays on one line: in a narrow tile its font gets smaller (container query on the tile's width). Tiles of
 * one row have the same width, so their values keep the same size. With `to` the value is a link.
 */
import { vBTooltip } from 'bootstrap-vue-next'
import type { RouteLocationRaw } from 'vue-router'

import { useI18n } from '@/i18n'

const {
  label,
  value,
  info = null,
  sub = null,
  to = undefined,
} = defineProps<{
  label: string
  /** Already formatted, e.g. "1.234" or "72,4 %" */
  value: string
  info?: string | null
  sub?: string | null
  /** The page that shows more about the value */
  to?: RouteLocationRaw
}>()

const { t } = useI18n()
</script>

<template>
  <section class="tile h-100 p-3 rounded border bg-body-secondary">
    <p class="value fw-semibold mb-0" :title="value">
      <RouterLink v-if="to" :to="to" :aria-label="`${label}: ${value}`" class="value-link">{{ value }}</RouterLink>
      <template v-else>{{ value }}</template>
    </p>
    <h2 class="h6 small text-body-secondary mb-0">
      <!-- The icon never stands alone on a second line -->
      {{ label }}<span v-if="info" class="text-nowrap"
        >&nbsp;<i
          v-b-tooltip="info"
          class="bi bi-info-circle info"
          role="img"
          tabindex="0"
          :aria-label="`${t('statCard.info')}: ${info}`"
        ></i
      ></span>
    </h2>
    <div v-if="sub || $slots.sub" class="sub small text-body-secondary" :title="sub ?? undefined">
      <slot name="sub">{{ sub }}</slot>
    </div>
  </section>
</template>

<style scoped>
.tile {
  container-type: inline-size;
}

/* fs-3 (1.75rem) where there is room; in a phone's half-width tile still about 12 characters ("vor 16 Tagen") */
.value {
  color: var(--app-figure-color);
  font-size: clamp(1.25rem, 16cqi, 1.75rem);
  line-height: 1.2;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.value-link {
  color: inherit;
  text-decoration: none;
}

.value-link:hover,
.value-link:focus-visible {
  text-decoration: underline;
}

.info {
  cursor: help;
}

.sub {
  font-size: 0.75rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
