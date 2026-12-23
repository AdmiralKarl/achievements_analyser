<script setup lang="ts">
/**
 * Sub-page "Progress" of a group: how the completion of the members and of the group developed (GroupCompletionHistory).
 * Without a single unlock with a time there is no history, only a hint.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed } from 'vue'

import type { CompletionHistory } from '@/api/types'
import GroupCompletionHistory from '@/components/GroupCompletionHistory.vue'
import NoCompletionHistory from '@/components/NoCompletionHistory.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useGroupPage } from '@/composables/useGroupPage'
import { groupApiPath } from '@/groupChoice'
import { languageOf, useI18n } from '@/i18n'

const { t, locale } = useI18n()
const { choice, countedMembers } = useGroupPage()

const { data: history, error } = useAnswer<CompletionHistory>(() =>
  groupApiPath(choice.value, 'stats/completion/history', { lang: languageOf(locale.value) }),
)
/** Without games there is no member with a line either */
const groupLine = computed(() => history.value?.lines.find((line) => line.account_id === null))
</script>

<template>
  <div>
    <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
    <div v-if="history === null && error === null" class="text-center py-4">
      <BSpinner :label="t('common.loading')" />
    </div>
    <template v-else-if="history">
      <GroupCompletionHistory v-if="groupLine?.games.length" :history="history" :members="countedMembers" />
      <NoCompletionHistory
        v-else
        :title="t('progress.noneGroup')"
        :reason="groupLine?.unlocks ? t('progress.noneGroupDated') : t('progress.noneGroupUnlocked')"
      />
    </template>
  </div>
</template>
