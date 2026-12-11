<script setup lang="ts">
/**
 * "What am I missing?" on the achievements page (T6): the open achievements of the active linked account (store
 * activeAccount, chosen with the AccountPicker in the page head). Without a linked account: LinkAccountHint.
 */
import { BSpinner } from 'bootstrap-vue-next'
import { ref, watch } from 'vue'

import { getJson } from '@/api/client'
import type { Account } from '@/api/types'
import LinkAccountHint from '@/components/LinkAccountHint.vue'
import OpenAchievementList from '@/components/OpenAchievementList.vue'
import { useI18n } from '@/i18n'
import { useActiveAccountStore } from '@/stores/activeAccount'

const { t } = useI18n()
const active = useActiveAccountStore()

/** null while loading; an account whose data is not shown has nothing to list, which the list alone would call "nothing open" */
const dataShown = ref<boolean | null>(null)

watch(
  () => active.account?.account_id,
  async (id) => {
    dataShown.value = null
    if (id === undefined) return
    try {
      const detail = await getJson<Account>(`/api/accounts/${id}`)
      if (id === active.account?.account_id) dataShown.value = detail.data_shown
    } catch {
      // The list shows the error itself
      if (id === active.account?.account_id) dataShown.value = true
    }
  },
  { immediate: true },
)
</script>

<template>
  <LinkAccountHint v-if="!active.account" />
  <div v-else-if="dataShown === null" class="text-center py-4"><BSpinner :label="t('common.loading')" /></div>
  <p v-else-if="!dataShown" class="text-body-secondary">{{ t('openList.notShown') }}</p>
  <OpenAchievementList v-else :account-id="active.account.account_id" />
</template>
