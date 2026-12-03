<script setup lang="ts">
/**
 * "What am I missing?" on the achievements page (T6): the open achievements of the active linked account (store
 * activeAccount, chosen with the AccountPicker in the page head). Without a linked account: LinkAccountHint.
 */
import { BSpinner } from 'bootstrap-vue-next'
import { ref, watch } from 'vue'

import { getJson } from '@/api/client'
import type { AccountDetail } from '@/api/types'
import LinkAccountHint from '@/components/LinkAccountHint.vue'
import OpenAchievementList from '@/components/OpenAchievementList.vue'
import { useI18n } from '@/i18n'
import { useActiveAccountStore } from '@/stores/activeAccount'

const { t } = useI18n()
const active = useActiveAccountStore()

/** null while loading; a private profile has nothing to list, which the list alone would call "nothing open" */
const isPublic = ref<boolean | null>(null)

watch(
  () => active.account?.account_id,
  async (id) => {
    isPublic.value = null
    if (id === undefined) return
    try {
      const detail = await getJson<AccountDetail>(`/api/accounts/${id}`)
      if (id === active.account?.account_id) isPublic.value = detail.is_public
    } catch {
      // The list shows the error itself
      if (id === active.account?.account_id) isPublic.value = true
    }
  },
  { immediate: true },
)
</script>

<template>
  <LinkAccountHint v-if="!active.account" />
  <div v-else-if="isPublic === null" class="text-center py-4"><BSpinner :label="t('common.loading')" /></div>
  <p v-else-if="!isPublic" class="text-body-secondary">{{ t('openList.private') }}</p>
  <OpenAchievementList v-else :account-id="active.account.account_id" />
</template>
