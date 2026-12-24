<script setup lang="ts">
/** How much space the database and its largest tables take. Asked for once: the size changes slowly. */
import { computed } from 'vue'

import type { DatabaseSize } from '@/api/types'
import ErrorAlert from '@/components/ErrorAlert.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { sizeParts } from '@/databaseSize'
import { useI18n } from '@/i18n'

const SHOWN_TABLES = 8
/** Tables with a color of their own in the bar (part-1 to part-3); the rest is grey */
const COLORED_TABLES = 3

const { t } = useI18n()
const { formatNumber, formatBytes, formatRoundedShare } = useNumberFormat()

const { data: size, loading, error, reload } = useAnswer<DatabaseSize>('/api/admin/queue/database-size')
const parts = computed(() => (size.value ? sizeParts(size.value, SHOWN_TABLES) : null))
const colorOf = (index: number) => (index < COLORED_TABLES ? `part-${index + 1}` : 'part-rest')

const segments = computed(() => {
  if (!size.value || !parts.value) return []
  const total = size.value.total_bytes
  const colored = parts.value.largest.slice(0, COLORED_TABLES).map((table) => ({ name: table.name, bytes: table.total_bytes }))
  const rest = total - colored.reduce((sum, table) => sum + table.bytes, 0)
  return [...colored, { name: t('queue.overview.database.rest'), bytes: rest }].map(({ name, bytes }, index) => ({
    name,
    color: colorOf(index),
    width: `${(bytes / total) * 100}%`,
    label: `${name}: ${formatBytes(bytes)} (${formatRoundedShare(bytes / total)})`,
  }))
})
</script>

<template>
  <section class="card h-100">
    <div class="card-body">
      <h2 class="h6">{{ t('queue.overview.database.title') }}</h2>
      <ErrorAlert :message="error" :retry="reload" :busy="loading" />
      <template v-if="size && parts">
        <div class="bar mb-3" role="img" :aria-label="segments.map((segment) => segment.label).join(', ')">
          <span v-for="segment in segments" :key="segment.name" :class="segment.color" :style="{ width: segment.width }" :title="segment.label"></span>
        </div>
        <table class="table table-sm align-middle small mb-0">
          <thead>
            <tr>
              <th scope="col" class="w-100">{{ t('queue.overview.database.table') }}</th>
              <th scope="col" class="text-end">{{ t('queue.overview.database.size') }}</th>
              <th scope="col" class="text-end">{{ t('queue.overview.database.rows') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(table, index) in parts.largest" :key="table.name">
              <td>
                <div class="d-flex align-items-baseline">
                  <span :class="['dot', colorOf(index)]" aria-hidden="true"></span><code>{{ table.name }}</code>
                </div>
              </td>
              <td class="num">{{ formatBytes(table.total_bytes) }}</td>
              <td class="num">
                {{ table.estimated_rows === null ? t('queue.overview.unknown') : formatNumber(table.estimated_rows) }}
              </td>
            </tr>
          </tbody>
          <tfoot>
            <tr v-if="parts.others.count > 0">
              <td class="text-body-secondary">
                <span class="dot part-rest" aria-hidden="true"></span>{{ t('queue.overview.database.others', { count: formatNumber(parts.others.count) }) }}
              </td>
              <td class="num text-body-secondary">{{ formatBytes(parts.others.bytes) }}</td>
              <td></td>
            </tr>
            <tr class="above-total">
              <td class="text-body-secondary">
                <span class="dot part-rest" aria-hidden="true"></span>{{ t('queue.overview.database.system') }}
              </td>
              <td class="num text-body-secondary">{{ formatBytes(parts.systemBytes) }}</td>
              <td></td>
            </tr>
            <tr class="total fs-6 fw-semibold">
              <th scope="row">{{ t('queue.overview.database.total') }}</th>
              <td class="num figure">{{ formatBytes(size.total_bytes) }}</td>
              <td></td>
            </tr>
          </tfoot>
        </table>
      </template>
      <p v-else-if="loading" class="small text-body-secondary mb-0">{{ t('common.loading') }}</p>
    </div>
  </section>
</template>

<style scoped>
/* Three colors that stay apart for color-blind eyes too, in steps of their own for each theme */
.part-1 {
  background: #2a78d6;
}
.part-2 {
  background: #eb6834;
}
.part-3 {
  background: #1baf7a;
}
[data-bs-theme='dark'] .part-1 {
  background: #3987e5;
}
[data-bs-theme='dark'] .part-2 {
  background: #d95926;
}
[data-bs-theme='dark'] .part-3 {
  background: #199e70;
}
.part-rest {
  background: var(--app-open-color);
}

.bar {
  display: flex;
  gap: 2px;
  height: 14px;
  border-radius: 4px;
  overflow: hidden;
}

.bar > span {
  min-width: 3px;
}

.dot {
  display: inline-block;
  flex-shrink: 0;
  width: 0.65rem;
  height: 0.65rem;
  margin-right: 0.4rem;
  border-radius: 2px;
}

/* The longest name would push the table out of the card on a phone */
code {
  overflow-wrap: anywhere;
}

.num {
  text-align: right;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

/* Collapsed borders are rounded cell by cell, which breaks the line above the total at some positions on the page */
.table {
  border-collapse: separate;
  border-spacing: 0;
}

.above-total > * {
  border-bottom: 2px solid var(--bs-secondary-color);
}

.total > * {
  border-bottom: 0;
}

.total > .figure {
  color: var(--app-figure-color);
}
</style>
