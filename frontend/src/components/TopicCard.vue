<script setup lang="ts">
/** A topic on the start page: a current figure as teaser and a link to its page (the whole card is clickable). */
import type { RouteLocationRaw } from 'vue-router'

const {
  icon,
  title,
  text,
  figure = null,
  to,
} = defineProps<{
  /** Bootstrap Icons class, e.g. 'bi-controller' */
  icon: string
  title: string
  text: string
  /** Already formatted, e.g. "1.234" */
  figure?: string | null
  to: RouteLocationRaw
}>()
</script>

<template>
  <section class="topic-card position-relative h-100 p-3 rounded border bg-body-secondary">
    <h2 class="h6 text-uppercase small fw-semibold text-body-secondary d-flex align-items-center mb-2">
      <i :class="['bi', icon, 'me-2']" aria-hidden="true"></i>
      <RouterLink :to="to" class="stretched-link text-reset text-decoration-none">{{ title }}</RouterLink>
    </h2>
    <p v-if="figure !== null" class="figure fs-3 fw-semibold mb-1">{{ figure }}</p>
    <p class="small text-body-secondary mb-0">{{ text }}</p>
  </section>
</template>

<style scoped>
.figure {
  color: var(--app-figure-color);
}

.topic-card {
  transition: border-color 0.15s ease-in-out;
}

.topic-card:hover,
.topic-card:focus-within {
  border-color: var(--bs-link-color) !important;
}
</style>
