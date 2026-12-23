<script setup lang="ts">
/** In place of a completion history that cannot be shown, and why */
const { title, reason } = defineProps<{ title: string; reason: string }>()
</script>

<template>
  <div class="card">
    <div class="card-body text-center py-5">
      <i class="bi bi-graph-up fs-3 text-body-secondary" aria-hidden="true"></i>
      <p class="mt-2 mb-1">{{ title }}</p>
      <p class="small text-body-secondary mb-0">{{ reason }}</p>
    </div>
  </div>
</template>
