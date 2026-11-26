<script setup lang="ts">
/** One key figure in a tile, e.g. on /games or (later) in the head of a profile. */
const { label, value } = defineProps<{
  label: string
  /** Already formatted, e.g. "1.234" or "72,4 %" */
  value: string
}>()
</script>

<template>
  <section class="h-100 p-3 rounded border bg-body-secondary">
    <p class="value fs-3 fw-semibold mb-0">{{ value }}</p>
    <h2 class="h6 small text-body-secondary mb-0">{{ label }}</h2>
  </section>
</template>

<style scoped>
.value {
  color: var(--app-figure-color);
}
</style>
