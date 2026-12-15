<script setup lang="ts" generic="K extends string">
/** What a list is sorted by, as a select, and a button that turns the direction round. The state lives in useSorting. */
import { computed, useId } from 'vue'

import type { Sorting } from '@/composables/useSorting'
import { useI18n } from '@/i18n'

const { sorting, options } = defineProps<{
  sorting: Sorting<K>
  options: readonly { key: K; label: string }[]
}>()

const { t } = useI18n()
const id = useId()

const directionLabel = computed(() => t(sorting.direction.value === 1 ? 'playerGames.sort.ascending' : 'playerGames.sort.descending'))
</script>

<template>
  <div class="d-flex align-items-center gap-1">
    <label :for="id" class="small text-body-secondary text-nowrap">{{ t('playerGames.sort.label') }}</label>
    <select
      :id="id"
      class="form-select form-select-sm w-auto"
      :value="sorting.key.value"
      @change="sorting.sortBy(($event.target as HTMLSelectElement).value as K)"
    >
      <option v-for="option in options" :key="option.key" :value="option.key">{{ option.label }}</option>
    </select>
    <button type="button" class="btn btn-sm btn-outline-secondary" :title="directionLabel" :aria-label="directionLabel" @click="sorting.toggleDirection()">
      <i class="bi" :class="sorting.direction.value === 1 ? 'bi-sort-up' : 'bi-sort-down'" aria-hidden="true"></i>
    </button>
  </div>
</template>
