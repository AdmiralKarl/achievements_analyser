<script setup lang="ts" generic="T extends string">
/** A few choices next to each other, one of them chosen at most. Radio buttons: the arrow keys move between them. */
import { useId } from 'vue'

const { options, label } = defineProps<{
  options: readonly { value: T; text: string; icon?: string; disabled?: boolean }[]
  /** What is chosen here, for screen readers */
  label: string
}>()

/** null: none of them */
const choice = defineModel<T | null>({ required: true })
const id = useId()
</script>

<template>
  <div class="btn-group btn-group-sm" role="group" :aria-label="label">
    <template v-for="option in options" :key="option.value">
      <input :id="`${id}-${option.value}`" v-model="choice" type="radio" class="btn-check" :value="option.value" :name="id" :disabled="option.disabled" />
      <label class="btn btn-outline-secondary" :for="`${id}-${option.value}`">
        <i v-if="option.icon" class="bi me-1" :class="option.icon" aria-hidden="true"></i>{{ option.text }}
      </label>
    </template>
  </div>
</template>
