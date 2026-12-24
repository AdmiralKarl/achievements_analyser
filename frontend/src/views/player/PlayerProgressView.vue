<script setup lang="ts">
/**
 * Sub-page "Progress" of a profile: how the account's average completion developed (CompletionHistoryPanel).
 * Without a single unlock with a time there is no history, only a hint.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'

import type { CompletionHistory } from '@/api/types'
import { historyLine } from '@/completionHistory'
import CompletionHistoryPanel from '@/components/CompletionHistoryPanel.vue'
import NoCompletionHistory from '@/components/NoCompletionHistory.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { usePlayerProfile } from '@/composables/usePlayerProfile'
import { languageOf, useI18n } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const route = useRoute()
const { account } = usePlayerProfile()

const accountId = computed(() => Number(route.params.id))
const { data: history, error } = useAnswer<CompletionHistory>(() =>
  account.value?.data_shown
    ? `/api/accounts/${accountId.value}/stats/completion/history?lang=${encodeURIComponent(languageOf(locale.value))}`
    : null,
)
watch(accountId, () => (history.value = null))

const lines = computed(() =>
  (history.value?.lines ?? [])
    .filter(({ games }) => games.length > 0)
    .map((line) => ({ ...historyLine(line), name: account.value?.name ?? '', color: 'var(--app-line-1)' })),
)
const noneText = computed(() => {
  const unlocks = history.value?.lines[0]?.unlocks ?? 0
  return unlocks ? t('progress.noneDated', { count: formatNumber(unlocks) }, unlocks) : t('progress.noneUnlocked')
})
</script>

<template>
  <p v-if="account && !account.data_shown" class="text-body-secondary">{{ t('rarest.notShown') }}</p>
  <div v-else>
    <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
    <div v-if="history === null && error === null" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>
    <template v-else-if="history">
      <CompletionHistoryPanel v-if="lines.length" :history="history" :lines="lines" />
      <NoCompletionHistory v-else :title="t('progress.none')" :reason="noneText" />
    </template>
  </div>
</template>
