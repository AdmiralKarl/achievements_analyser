<script setup lang="ts">
/** Where an entered date comes from. Entered by users: only a web address becomes a link. */
const { source } = defineProps<{ source: string }>()
</script>

<template>
  <a v-if="/^https?:\/\//i.test(source)" :href="source" target="_blank" rel="noopener noreferrer" class="text-break">{{ source }}</a>
  <span v-else class="text-break">{{ source }}</span>
</template>
