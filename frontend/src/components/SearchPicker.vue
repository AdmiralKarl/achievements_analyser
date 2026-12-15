<script setup lang="ts" generic="T">
/**
 * Picks one of `items` with a fault-tolerant search (useFuzzySearch): the best hits show below the field while it has
 * the focus, a click or Enter emits `pick` and empties it (keyboard: useCombobox). What was picked is up to the parent.
 * The slot draws a hit, e.g. with HighlightedText.
 */
import { computed, ref, useId, useTemplateRef } from 'vue'

import { useCombobox } from '@/composables/useCombobox'
import { useFuzzySearch, type FuzzyHit } from '@/composables/useFuzzySearch'

const { items, keys, placeholder, noMatch, icon } = defineProps<{
  items: readonly T[]
  /** The fields that are searched */
  keys: readonly Extract<keyof T, string>[]
  /** Also the accessible name of field and list */
  placeholder: string
  /** Shown if nothing was found */
  noMatch: string
  /** Bootstrap icon before the field, e.g. 'bi-controller' */
  icon: string
}>()
const emit = defineEmits<{ pick: [item: T] }>()
defineSlots<{ default: (props: { hit: FuzzyHit<T> }) => unknown }>()

const MAX_HITS = 8

const id = useId()
const query = ref('')
const { hits } = useFuzzySearch<T>(() => items, keys, query)
const shown = computed(() => (hits.value ?? []).slice(0, MAX_HITS))
const { open, active, focused, pick, onKeydown } = useCombobox<FuzzyHit<T>>(query, shown, (hit) => { emit('pick', hit.item) })
const listOpen = computed(() => open.value && shown.value.length > 0)
const nothingFound = computed(() => open.value && shown.value.length === 0)

const input = useTemplateRef<HTMLInputElement>('input')
defineExpose({ focus: () => input.value?.focus() })
</script>

<template>
  <div class="position-relative">
    <div class="input-group input-group-sm">
      <span class="input-group-text"><i class="bi" :class="icon" aria-hidden="true"></i></span>
      <input
        ref="input"
        v-model="query"
        type="text"
        class="form-control"
        role="combobox"
        aria-autocomplete="list"
        :placeholder="placeholder"
        :aria-label="placeholder"
        :aria-expanded="listOpen"
        :aria-controls="listOpen ? `${id}-hits` : undefined"
        :aria-activedescendant="listOpen ? `${id}-hit-${active}` : undefined"
        autocomplete="off"
        spellcheck="false"
        @focus="focused = true"
        @blur="focused = false"
        @keydown="onKeydown"
      />
    </div>
    <!-- mousedown.prevent: the focus stays in the field, else the list would be gone before the click -->
    <ul v-if="listOpen" :id="`${id}-hits`" class="dropdown-menu show w-100 hits" role="listbox" :aria-label="placeholder" @mousedown.prevent>
      <li
        v-for="(hit, index) in shown"
        :id="`${id}-hit-${index}`"
        :key="index"
        role="option"
        class="dropdown-item text-truncate"
        :class="{ active: index === active }"
        :aria-selected="index === active"
        @click="pick(hit)"
      >
        <slot :hit="hit" />
      </li>
    </ul>
    <!-- Always there, so screen readers notice when its text changes -->
    <div role="status" :class="nothingFound ? 'dropdown-menu show w-100 px-3 small text-body-secondary' : 'visually-hidden'">
      {{ nothingFound ? noMatch : '' }}
    </div>
  </div>
</template>

<style scoped>
.hits {
  max-height: 20rem;
  overflow-y: auto;
}

.hits .dropdown-item {
  cursor: pointer;
}
</style>
