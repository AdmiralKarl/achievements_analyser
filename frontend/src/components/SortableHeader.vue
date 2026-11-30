<script setup lang="ts" generic="K extends string">
/**
 * A column head that sorts its table: a click sorts by this column or turns the direction round. The arrow shows the
 * direction, aria-sort tells screen readers. The state lives in useSorting; classes (e.g. text-end) go to the <th>.
 */
import { useI18n } from 'vue-i18n'

import type { Sorting } from '@/composables/useSorting'

defineProps<{
  sorting: Sorting<K>
  column: K
  label: string
}>()

const { t } = useI18n()
</script>

<template>
  <th scope="col" :aria-sort="sorting.ariaSort(column)">
    <button type="button" class="sort-button" :title="t('common.sortBy', { column: label })" @click="sorting.sortBy(column)">
      {{ label }}
      <i
        class="bi"
        :class="
          column === sorting.key.value ? (sorting.direction.value === 1 ? 'bi-caret-up-fill' : 'bi-caret-down-fill') : 'bi-caret-down invisible'
        "
        aria-hidden="true"
      ></i>
    </button>
  </th>
</template>

<style scoped>
.sort-button {
  all: unset;
  cursor: pointer;
  white-space: nowrap;
}

.sort-button:hover,
.sort-button:focus-visible {
  color: var(--bs-link-color);
}

.sort-button:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}
</style>
