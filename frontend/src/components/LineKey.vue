<script setup lang="ts">
/** A short piece of a chart's line, in front of its name */
const { color, thick = false } = defineProps<{
  /** For CSS */
  color: string
  thick?: boolean
}>()
</script>

<template>
  <span class="line-key" :class="{ thick }" :style="{ backgroundColor: color }" aria-hidden="true"></span>
</template>

<style scoped>
.line-key {
  display: inline-block;
  width: 14px;
  height: 3px;
  margin-right: 0.4rem;
  border-radius: 2px;
  vertical-align: middle;
}
.thick {
  height: 5px;
}
</style>
