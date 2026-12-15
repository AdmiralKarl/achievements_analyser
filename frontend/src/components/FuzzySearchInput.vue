<script setup lang="ts">
/**
 * Search field for lists searched in the browser with useFuzzySearch (Fuse.js, typos allowed), and for the search for
 * achievements on the server. Only the input: the page searches and shows the hits itself. A button empties the field; so does Escape.
 */
import { useI18n } from '@/i18n'

const { placeholder } = defineProps<{
  /** Also its accessible name */
  placeholder: string
}>()

const query = defineModel<string>({ required: true })
const { t } = useI18n()
</script>

<template>
  <div class="input-group input-group-sm fuzzy-search" role="search">
    <span class="input-group-text"><i class="bi bi-search" aria-hidden="true"></i></span>
    <input
      v-model="query"
      type="text"
      class="form-control"
      :placeholder="placeholder"
      :aria-label="placeholder"
      autocomplete="off"
      spellcheck="false"
      @keydown.escape="query = ''"
    />
    <button v-if="query" type="button" class="btn btn-outline-secondary" :title="t('search.clear')" :aria-label="t('search.clear')" @click="query = ''">
      <i class="bi bi-x-lg" aria-hidden="true"></i>
    </button>
  </div>
</template>

<style scoped>
.fuzzy-search {
  /* In a page head's actions the field would otherwise shrink until the placeholder is cut off */
  min-width: 16rem;
  max-width: 24rem;
}
</style>
