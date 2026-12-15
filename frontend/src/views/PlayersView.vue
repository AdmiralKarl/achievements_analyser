<script setup lang="ts">
/**
 * List of the tracked players (PlayersTable). The accounts and their figures come in two answers, each with the whole
 * list; sorting and searching happen here (docs/conventions.md §12).
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, ref } from 'vue'

import type { AccountInfo, AccountFigures } from '@/api/types'
import FuzzySearchInput from '@/components/FuzzySearchInput.vue'
import PageHeader from '@/components/PageHeader.vue'
import PlayersTable from '@/components/PlayersTable.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const { formatNumber } = useNumberFormat()

const { data: accounts, error: accountsError } = useAnswer<AccountInfo[]>('/api/accounts')
const { data: progress, error: progressError } = useAnswer<AccountFigures[]>('/api/stats/accounts/progress')
const error = computed(() => accountsError.value ?? progressError.value)
const query = ref('')

const subtitle = computed(() => {
  if (!accounts.value) return null
  const privateCount = accounts.value.filter((account) => account.visibility === 'profile_private').length
  const hiddenCount = accounts.value.filter((account) => !['public', 'profile_private'].includes(account.visibility)).length
  const parts = [
    t('players.subtitle', { count: formatNumber(accounts.value.length), private: formatNumber(privateCount) }, accounts.value.length),
    hiddenCount ? t('players.subtitleHidden', { count: formatNumber(hiddenCount) }, hiddenCount) : null,
  ]
  return parts.filter(Boolean).join(', ')
})
</script>

<template>
  <PageHeader :title="t('players.title')" :subtitle="subtitle">
    <template #actions>
      <FuzzySearchInput v-model="query" :placeholder="t('players.filter')" />
    </template>
  </PageHeader>

  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="(accounts === null || progress === null) && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>

  <template v-if="accounts && progress">
    <p v-if="accounts.length === 0" class="text-body-secondary">{{ t('players.empty') }}</p>
    <template v-else>
      <PlayersTable :accounts="accounts" :progress="progress" :query="query" />
      <p class="small text-body-secondary">{{ t('players.hint') }}</p>
    </template>
  </template>
</template>
