<script setup lang="ts">
/**
 * One key figure in a tile, e.g. on /games or in the head of a profile.
 * `info` explains how the figure is computed (tooltip on an info icon); `sub` is a short line below, cut off with
 * an ellipsis if too long (the whole text is its tooltip). The `sub` slot replaces it, e.g. with an icon in front.
 */
import { vBTooltip } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'

const {
  label,
  value,
  info = null,
  sub = null,
} = defineProps<{
  label: string
  /** Already formatted, e.g. "1.234" or "72,4 %" */
  value: string
  info?: string | null
  sub?: string | null
}>()

const { t } = useI18n()
</script>

<template>
  <section class="h-100 p-3 rounded border bg-body-secondary">
    <p class="value fs-3 fw-semibold mb-0">{{ value }}</p>
    <h2 class="h6 small text-body-secondary mb-0">
      {{ label }}
      <i
        v-if="info"
        v-b-tooltip="info"
        class="bi bi-info-circle info"
        role="img"
        tabindex="0"
        :aria-label="`${t('statCard.info')}: ${info}`"
      ></i>
    </h2>
    <div v-if="sub || $slots.sub" class="sub small text-body-secondary" :title="sub ?? undefined">
      <slot name="sub">{{ sub }}</slot>
    </div>
  </section>
</template>

<style scoped>
.value {
  color: var(--app-figure-color);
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
