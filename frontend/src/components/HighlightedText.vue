<script setup lang="ts">
/** A text with the parts a search matched marked (<mark>), e.g. from useFuzzySearch. Without ranges: plain text. */
import { computed } from 'vue'

import type { MatchRange } from '@/composables/useFuzzySearch'

const { text, ranges = [] } = defineProps<{
  text: string
  /** Start and end, both inclusive */
  ranges?: readonly MatchRange[]
}>()

interface Piece {
  text: string
  marked: boolean
}

const pieces = computed<Piece[]>(() => {
  const result: Piece[] = []
  let position = 0
  for (const [start, end] of [...ranges].sort((a, b) => a[0] - b[0])) {
    // Overlapping ranges: only the part not marked yet
    const from = Math.max(start, position)
    if (end < from) continue
    if (from > position) result.push({ text: text.slice(position, from), marked: false })
    result.push({ text: text.slice(from, end + 1), marked: true })
    position = end + 1
  }
  if (position < text.length) result.push({ text: text.slice(position), marked: false })
  return result
})
</script>

<template>
  <span><template v-for="(piece, index) in pieces" :key="index"><mark v-if="piece.marked" class="match">{{ piece.text }}</mark><template v-else>{{ piece.text }}</template></template></span>
</template>

<style scoped>
.match {
  background-color: rgba(var(--bs-link-color-rgb), 0.3);
  color: inherit;
  padding: 0;
  border-radius: 2px;
}
</style>
