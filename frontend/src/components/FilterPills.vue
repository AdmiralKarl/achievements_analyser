<script setup lang="ts" generic="K extends string">
/** Buttons that filter a list by one property, each with the number of entries it would show. One is always chosen. */
import { useNumberFormat } from '@/composables/useNumberFormat'

const { options, label } = defineProps<{
  options: readonly { key: K; label: string; count: number }[]
  /** Accessible name of the group */
  label: string
}>()

const chosen = defineModel<K>({ required: true })
const { formatNumber } = useNumberFormat()
</script>

<template>
  <div class="d-flex flex-wrap gap-1" role="group" :aria-label="label">
    <button
      v-for="option in options"
      :key="option.key"
      type="button"
      class="btn btn-sm rounded-pill"
      :class="chosen === option.key ? 'btn-primary' : 'btn-outline-secondary'"
      :aria-pressed="chosen === option.key"
      @click="chosen = option.key"
    >
      {{ option.label }}
      <span class="badge text-bg-secondary fw-normal ms-1">{{ formatNumber(option.count) }}</span>
    </button>
  </div>
</template>
