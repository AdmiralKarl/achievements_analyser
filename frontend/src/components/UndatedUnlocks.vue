<script setup lang="ts">
/**
 * The unlocks of an account Steam gives no time for (T10), at the very end of its activity, as on Steam. Closed at
 * first; the list loads when opened and follows the filters of the list above it (app_id and rare=1 in the URL).
 * Why there is no time is unknown, so the text only says that Steam gives none.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, useId, watch } from 'vue'

import type { AccountRarestPage } from '@/api/types'
import AchievementRow from '@/components/AchievementRow.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { achievementKey } from '@/composables/useOpenRow'
import { pageCountOf } from '@/composables/usePagedList'
import { useQueryParams } from '@/composables/useQueryParams'
import { languageOf, useI18n } from '@/i18n'

const { accountId, count } = defineProps<{
  accountId: number
  /** With the same filters, from the feed */
  count: number
}>()

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const params = useQueryParams()
const id = useId()

const PAGE_SIZE = 50

const open = ref(false)
const page = ref(1)
const filters = computed(() => ({ appId: params.getPositive('app_id') ?? null, rare: params.get('rare') === '1' }))
watch(
  () => JSON.stringify(filters.value),
  () => (page.value = 1),
)

/** null: nothing to ask for yet */
const request = computed(() => {
  if (!open.value) return null
  const query = new URLSearchParams({ lang: languageOf(locale.value), page: String(page.value), page_size: String(PAGE_SIZE) })
  if (filters.value.appId !== null) query.set('app_id', String(filters.value.appId))
  if (filters.value.rare) query.set('rare', '1')
  return `/api/accounts/${accountId}/stats/unlocks/undated?${query}`
})
const { data: result, loading, error } = useAnswer<AccountRarestPage>(request)
const pageCount = computed(() => pageCountOf(result.value))
</script>

<template>
  <section class="mt-4">
    <h2 class="undated-head">
      <button type="button" class="d-flex justify-content-between align-items-baseline gap-3" :aria-expanded="open" :aria-controls="open ? id : undefined" @click="open = !open">
        <span><i class="bi me-1" :class="open ? 'bi-chevron-down' : 'bi-chevron-right'" aria-hidden="true"></i>{{ t('activity.undated.title', { count: formatNumber(count) }) }}</span>
        <span class="small text-body-secondary fw-normal">{{ t('activity.undated.hint') }}</span>
      </button>
    </h2>
    <div v-if="open" :id="id">
      <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
      <div v-if="result === null && error === null" class="text-center py-2">
        <BSpinner small :label="t('common.loading')" />
      </div>
      <template v-else-if="result">
        <div class="d-flex flex-column gap-1 mb-3" :class="{ 'opacity-50': loading }">
          <AchievementRow
            v-for="item in result.items"
            :key="achievementKey(item)"
            :achievement="item"
            :for-account="accountId"
            :unlocked="null"
            :show-bar="false"
          >
            <template #sub>
              <div class="small mt-1">{{ t('whoHasIt.unknownDate') }}</div>
            </template>
          </AchievementRow>
        </div>
        <PaginationBar v-model="page" :page-count="pageCount" />
      </template>
    </div>
  </section>
</template>

<style scoped>
.undated-head {
  font-size: 0.95rem;
  font-weight: 600;
  margin-bottom: 0.5rem;
  padding-bottom: 0.25rem;
  border-bottom: 1px solid var(--bs-border-color);
}

.undated-head button {
  all: unset;
  cursor: pointer;
  width: 100%;
}

.undated-head button:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 2px;
}
</style>
