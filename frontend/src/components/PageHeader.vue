<script setup lang="ts">
/**
 * Head of a page: title and an optional subtitle, with room for a picture in front (slot `image`), something next
 * to the title (slot `title-extra`, e.g. a second name) and buttons or inputs on the right (slot `actions`).
 * On narrow screens the actions wrap below the title.
 */
const { title, subtitle = null } = defineProps<{
  title: string
  subtitle?: string | null
}>()
</script>

<template>
  <header class="d-flex flex-wrap align-items-center gap-3 mb-3">
    <slot name="image" />
    <div class="me-auto">
      <h1 class="h3 mb-0">
        {{ title }}
        <small v-if="$slots['title-extra']" class="fs-6 text-body-secondary"><slot name="title-extra" /></small>
      </h1>
      <div v-if="subtitle || $slots.subtitle" class="small text-body-secondary">
        <slot name="subtitle">{{ subtitle }}</slot>
      </div>
    </div>
    <div v-if="$slots.actions" class="d-flex flex-wrap align-items-center gap-2">
      <slot name="actions" />
    </div>
  </header>
</template>
