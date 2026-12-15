<script setup lang="ts">
/**
 * Sub-page "Players" of a group (T12): the table of the player list with its members only. The figures are about all
 * games of a player, not only those of the group. Members that count nowhere are listed too, without figures.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { AccountInfo, AccountFigures } from '@/api/types'
import PlayersTable from '@/components/PlayersTable.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useGroupPage } from '@/composables/useGroupPage'
import { filteredApiPath } from '@/groupChoice'
import { useI18n } from '@/i18n'

const { t } = useI18n()
const { choice, group } = useGroupPage()

const { data: accounts, error: accountsError } = useAnswer<AccountInfo[]>('/api/accounts')
const { data: progress, error: progressError } = useAnswer<AccountFigures[]>(() => filteredApiPath('/api/stats/accounts/progress', choice.value))
const error = computed(() => accountsError.value ?? progressError.value)

const members = computed(() => {
  const ids = new Set(group.value?.members.map((member) => member.account_id))
  return (accounts.value ?? []).filter((account) => ids.has(account.account_id))
})
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <template v-if="accounts && progress">
    <PlayersTable :accounts="members" :progress="progress" />
    <p class="small text-body-secondary">{{ t('group.playersHint') }}</p>
  </template>
  <div v-else-if="error === null" class="text-center py-4">
    <BSpinner :label="t('common.loading')" />
  </div>
</template>
