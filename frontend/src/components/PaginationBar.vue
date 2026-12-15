<script setup lang="ts">
/**
 * Pages of a list the server pages (docs/conventions.md §12): back, the first and last page, two pages around the
 * current one, forward. v-model is the page (from 1). Nothing is shown for a single page.
 */
import { computed } from 'vue'

import { useI18n } from '@/i18n'

const { pageCount } = defineProps<{
  pageCount: number
}>()

const page = defineModel<number>({ required: true })
const { t } = useI18n()

/** Page numbers to show; null marks a gap ("…") */
const entries = computed(() => {
  const shown = Array.from({ length: pageCount }, (_, index) => index + 1).filter(
    (number) => number === 1 || number === pageCount || Math.abs(number - page.value) <= 2,
  )
  return shown.flatMap((number, index) => {
    const previous = shown[index - 1]
    return previous !== undefined && number - previous > 1 ? [null, number] : [number]
  })
})

function go(number: number): void {
  if (number >= 1 && number <= pageCount && number !== page.value) page.value = number
}
</script>

<template>
  <nav v-if="pageCount > 1" :aria-label="t('pagination.label')">
    <ul class="pagination pagination-sm flex-wrap mb-0">
      <li class="page-item" :class="{ disabled: page <= 1 }">
        <button type="button" class="page-link" :aria-label="t('pagination.previous')" :disabled="page <= 1" @click="go(page - 1)">
          <i class="bi bi-chevron-left" aria-hidden="true"></i>
        </button>
      </li>
      <template v-for="(entry, index) in entries" :key="entry ?? `gap-${index}`">
        <li v-if="entry === null" class="page-item disabled"><span class="page-link">…</span></li>
        <li v-else class="page-item" :class="{ active: entry === page }">
          <button
            type="button"
            class="page-link"
            :aria-current="entry === page ? 'page' : undefined"
            :aria-label="t('pagination.page', { page: entry })"
            @click="go(entry)"
          >
            {{ entry }}
          </button>
        </li>
      </template>
      <li class="page-item" :class="{ disabled: page >= pageCount }">
        <button type="button" class="page-link" :aria-label="t('pagination.next')" :disabled="page >= pageCount" @click="go(page + 1)">
          <i class="bi bi-chevron-right" aria-hidden="true"></i>
        </button>
      </li>
    </ul>
  </nav>
</template>
